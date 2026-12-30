"""Prueba de solo lectura: ¿la llave DRIVE_TOKEN_JSON de este repo puede leer
la música de Jazz Soul Beats? Solo imprime conteos. No escribe nada en Drive,
no imprime nombres, IDs ni la llave. pistas-sha256.json guarda el SHA-256 de
los IDs de archivo de las pistas utilizables, no los IDs."""
import hashlib, json, os, sys, urllib.parse, urllib.request

cfg = json.loads(os.environ['DRIVE_TOKEN_JSON'])
form = {k: cfg[k] for k in ('client_id', 'client_secret', 'refresh_token')}
form['grant_type'] = 'refresh_token'
req = urllib.request.Request(cfg.get('token_uri', 'https://oauth2.googleapis.com/token'),
                             data=urllib.parse.urlencode(form).encode())
tok = json.load(urllib.request.urlopen(req))
print('Alcance de la llave:', tok.get('scope'))
auth = {'Authorization': f"Bearer {tok['access_token']}"}

def get(url, extra=None):
    return urllib.request.urlopen(urllib.request.Request(url, headers={**auth, **(extra or {})}))

seen, audio, page = set(), 0, None
while True:
    q = urllib.parse.urlencode({'q': 'trashed=false', 'pageSize': 1000,
                                'fields': 'nextPageToken,files(id,mimeType)',
                                **({'pageToken': page} if page else {})})
    d = json.load(get('https://www.googleapis.com/drive/v3/files?' + q))
    for f in d['files']:
        seen.add(f['id'])
        audio += f['mimeType'].startswith('audio/') or f['mimeType'] == 'application/zip'
    page = d.get('nextPageToken')
    if not page:
        break
print('Archivos que esta llave ve en Drive:', len(seen), '· de audio o .zip:', audio)

want = json.load(open(os.path.join(os.path.dirname(__file__), 'pistas-sha256.json')))
hashed = {hashlib.sha256(i.encode()).hexdigest(): i for i in seen}
ok_total = 0
for genre, hs in want.items():
    hits = [hashed[h] for h in hs if h in hashed]
    readable = 0
    for fid in hits[:5]:
        try:
            get(f'https://www.googleapis.com/drive/v3/files/{fid}?alt=media', {'Range': 'bytes=0-1023'}).read()
            readable += 1
        except Exception:
            pass
    ok_total += len(hits)
    print(f'{genre}: la llave ve {len(hits)} de {len(hs)} archivos de música utilizables; lectura de prueba {readable}/{min(5, len(hits))}')
sys.exit(0 if ok_total else 2)
