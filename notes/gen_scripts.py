"""Gemini Developer API client for private Tales drafts. CLI checks access by default."""
import argparse
import hashlib
import json
import os
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

API = 'https://generativelanguage.googleapis.com/v1beta/'


class Hold(RuntimeError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(path, payload=None):
    key = os.environ.get('GEMINI_API_KEY', '').strip()
    if not key:
        raise Hold('missing key')
    try:
        req = Request(API + path, headers={'x-goog-api-key': key,
                      'Content-Type': 'application/json'},
                      data=None if payload is None else json.dumps(payload).encode())
        with build_opener(NoRedirect()).open(req, timeout=60 if payload else 30) as response:
            result = json.load(response)
    except HTTPError as exc:
        raise Hold(f'HTTP {exc.code}') from None
    except TimeoutError:
        raise Hold("response timeout") from None
    except json.JSONDecodeError:
        raise Hold("invalid JSON response") from None
    except (URLError, OSError, ValueError, UnicodeError):
        raise Hold('transport or JSON error') from None
    if not isinstance(result, dict) or 'error' in result:
        raise Hold('invalid response')
    return result


def model_name():
    model = os.environ.get('GEMINI_MODEL', '').strip()
    if not re.fullmatch(r'gemini-[a-z0-9.-]+', model):
        raise Hold('configure a verified free model')
    return model


def select_model():
    if os.environ.get('GEMINI_MODEL', '').strip():
        return model_name()
    rows = request('models?pageSize=100').get('models', [])
    available = {r['name'] for r in rows if 'generateContent' in
                 (r.get('supportedGenerationMethods') or [])}
    for model in ('gemini-3.1-flash-lite', 'gemini-2.5-flash-lite', 'gemini-2.5-flash'):
        if 'models/' + model in available:
            return model
    raise Hold('no supported stable Flash model')


def check():
    """Read metadata only. A successful check says nothing about billing."""
    model = os.environ.get('GEMINI_MODEL', '').strip()
    if model:
        available = [request('models/' + model_name())]
    else:
        available = request('models?pageSize=100').get('models') or []
    if not any(isinstance(m, dict) and m.get('name', '').startswith('models/gemini-')
               and 'generateContent' in (m.get('supportedGenerationMethods') or [])
               for m in available):
        raise Hold('no compatible model')


def generate_script(row):
    """Use only a verified public-domain passage, never a private Drive script."""
    from evergreen import scripture, verify_reading, WEB
    verify_reading(row, scripture())
    if os.environ.get('GEMINI_FREE_ONLY_CONFIRMED') != '1':
        raise Hold('free tier unconfirmed')
    model = select_model()
    title, ref, source = row
    # Preserve the source length instead of padding short passages or summarizing long ones.
    target = min(102, max(74, len(source.split())))
    prompt = (
        f'Copyedit this passage for spoken English. Aim for {target} words, strictly 70 to 105. '
        'Make a close paraphrase, changing only a few words for clarity and breath. '
        'First silently track each clause in order. Keep each subject, negation, action, '
        'comparison, qualifier, cause, image and ending. Keep the original point of view, '
        'including I and you. Never infer who a pronoun refers to. Do not introduce names, '
        'explanations, feelings, details or a moral. Keep key nouns and repeated contrasts. '
        'Break long sentences at natural clause boundaries into 3 to 12 complete sentences. '
        'Keep at least one exact sequence of four source words per sentence. '
        'Silently compare back to the original and remove unsupported words. '
        'Output only the spoken paragraph without quotation marks, headings or reference.\n'
        + ref + '\n' + source)
    result = request('models/' + model + ':generateContent', {
        'contents': [{'role': 'user', 'parts': [{'text': prompt}]}],
        'generationConfig': {'candidateCount': 1, 'temperature': 0.2, 'maxOutputTokens': 2048}})
    try:
        candidate, = result['candidates']
        if candidate['finishReason'] != 'STOP':
            raise Hold('blocked or incomplete')
        parts = candidate['content']['parts']
        script = ' '.join(p['text'] for p in parts if not p.get('thought')).strip()
    except (KeyError, TypeError, ValueError, AttributeError):
        raise Hold('missing narration') from None
    if not 70 <= len(script.split()) <= 105 or not script.endswith(('.', '!', '?')):
        raise Hold('invalid narration')
    return dict(name=title, ref=ref, lines=[script], model=model, source_sha256=WEB,
                script_sha256=hashlib.sha256(script.encode()).hexdigest(),
                editorial='HOLD', policy='PRIVATE_ONLY')


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--check', action='store_true')
    modes.add_argument('--test-draft', action='store_true')
    args = parser.parse_args()
    try:
        if args.test_draft:
            from evergreen import readings
            from editorial import reviewed
            draft = reviewed(next(row for row in readings() if row[1] == 'Mark 4:26–29'))
            print('PASS: automated review and evidence validated', draft['model'], len(draft['lines'][0].split()),
                  'words; editorial HOLD. No storage or publication.')
            return 0
        check()
    except Hold as exc:
        print('HOLD:', exc, file=sys.stderr)
        return 1
    except Exception:
        print('HOLD: invalid response', file=sys.stderr)
        return 1
    print('PASS: Gemini model metadata accessible. No inference requested.')
    return 0


if __name__ == '__main__':
    sys.modules['gen_scripts'] = sys.modules[__name__]
    sys.exit(main())
