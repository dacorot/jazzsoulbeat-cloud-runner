#!/usr/bin/env python3
"""Free DiffRhythm2 audition producer.

DiffRhythm2 currently generates lyric-led full songs, so this adapter only
accepts the Christian Jazz & Worship vocal category. It never approves rights,
assembles video or publishes an output.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

OUT = Path("music-production")
AUDIO = OUT / "generated"
SPACE = os.getenv("DIFFRHYTHM_SPACE", "ASLP-lab/DiffRhythm2")
CATEGORY = "christian_jazz_worship"
TITLE = "Grace Will Lead Me"
PROMPT = (
    "Adult Christian jazz and soul worship song, warm acoustic grand piano, "
    "Rhodes, upright bass, brushed drums, tasteful Hammond organ, lyrical tenor "
    "saxophone responses, expressive soulful lead vocal, sophisticated gospel-jazz "
    "harmony, gentle swing, intimate cinematic recording, memorable original chorus, "
    "dynamic verse and bridge, natural human-feeling phrasing, restrained and elegant, "
    "no choir excess, no pop EDM, no imitation of any named artist, no quoted scripture "
    "or existing worship melody."
)
LYRICS = """[start]
[intro]

[verse]
When the morning finds me waiting
And the road is hard to see
There is mercy in the silence
There is still a light in me
I will breathe and I will listen
I will lay my fear aside
Every step becomes a promise
I am never left behind

[chorus]
Grace will lead me through the valley
Hope will rise with every dawn
Love is stronger than my sorrow
I am held and carried on
When the night is long around me
When I cannot find the way
I will rest inside Your kindness
I will trust You through the day

[verse]
In the rooms where I am weary
In the questions without end
You are patient with my weakness
You are faithful as a friend
Let my hands become a blessing
Let my voice become a prayer
Let the peace I have received here
Become peace for others there

[bridge]
You are near to the brokenhearted
You are steady, You are true
Every season has a purpose
And my life belongs to You

[chorus]
Grace will lead me through the valley
Hope will rise with every dawn
Love is stronger than my sorrow
I am held and carried on
When the night is long around me
When I cannot find the way
I will rest inside Your kindness
I will trust You through the day

[outro]
I will rest inside Your kindness
I will trust You through the day"""


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fail(status: str, message: str, details: dict | None = None) -> int:
    write_json(OUT / "production_report.json", {
        "status": status,
        "message": message,
        "details": details or {},
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "engine": SPACE,
        "category": CATEGORY,
        "cost_policy": "free_only",
        "creative_approval": False,
        "rights_verified": False,
        "eligible_for_video_assembly": False,
        "publication_status": "NOT_PUBLISHED",
    })
    return 1


def _find_audio(value):
    if isinstance(value, str):
        path = Path(value)
        if path.suffix.lower() in {".mp3", ".wav", ".flac", ".ogg", ".m4a"} and path.is_file() and not path.is_symlink():
            yield path
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _find_audio(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from _find_audio(item)


def main() -> int:
    requested_category = os.getenv("MUSIC_CATEGORY", CATEGORY)
    if requested_category != CATEGORY:
        return fail(
            "blocked_unsupported_category",
            "DiffRhythm2 is lyric-led in this integration; no instrumental category is silently substituted.",
            {"requested_category": requested_category, "supported_category": CATEGORY},
        )
    try:
        from gradio_client import Client
        client = Client(SPACE, verbose=False)
        result = client.predict(
            LYRICS, None, PROMPT, int(os.getenv("MUSIC_SEED", "20261114")), True,
            16, 1.3, "mp3", "euler", api_name="/infer_music",
        )
    except Exception as exc:
        return fail("blocked_free_service", "DiffRhythm2 generation failed; no paid fallback was used.", {"error": str(exc)[:1200]})

    source = next((path for path in _find_audio(result) if path.stat().st_size > 100_000), None)
    if source is None:
        return fail("blocked_no_audio_file", "DiffRhythm2 returned no verifiable local audio file.", {"result_preview": str(result)[:2000]})

    AUDIO.mkdir(parents=True, exist_ok=True)
    target = AUDIO / "candidate.mp3"
    shutil.copy2(source, target)
    try:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,sample_rate,channels", "-of", "json", str(target)],
            check=True, capture_output=True, text=True, timeout=60,
        )
        info = json.loads(probe.stdout)
        streams = info.get("streams", [])
        audio = [stream for stream in streams if stream.get("codec_type") == "audio"]
        duration = float(info.get("format", {}).get("duration", 0))
        if len(streams) != 1 or len(audio) != 1 or not math.isfinite(duration) or not 175 <= duration <= 370:
            raise ValueError(f"unexpected audio shape or duration: {duration}")
        with target.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
    except (OSError, ValueError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        target.unlink(missing_ok=True)
        return fail("blocked_invalid_audio", "DiffRhythm2 returned invalid audio; it was discarded.", {"error": str(exc)[:800]})

    (AUDIO / "candidate.lyrics.txt").write_text(LYRICS + "\n", encoding="utf-8")
    write_json(OUT / "production_report.json", {
        "status": "generated_audio_pending_agent_evaluation",
        "title": TITLE,
        "category": CATEGORY,
        "file": str(target),
        "bytes": target.stat().st_size,
        "sha256": digest,
        "duration_actual_seconds": round(duration, 3),
        "duration_requested_seconds": 240,
        "prompt": PROMPT,
        "lyrics_source": str(AUDIO / "candidate.lyrics.txt"),
        "engine": SPACE,
        "model": SPACE,
        "model_license": "Apache-2.0",
        "editorial_verdict": "PENDING_AUTOMATIC_QUALITY_EVALUATION",
        "creative_approval": False,
        "eligible_for_video_assembly": False,
        "human_music_approval_required": False,
        "endpoint": "/infer_music",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "rights_note": "Apache-2.0 model license does not prove originality of an individual output; independent automatic quality evaluation, similarity review and rights review remain mandatory.",
        "model_card_url": "https://huggingface.co/ASLP-lab/DiffRhythm2",
        "rights_verified": False,
        "human_review_required": False,
        "publication_status": "NOT_PUBLISHED",
    })
    print(json.dumps({"status": "generated_audio_pending_agent_evaluation", "file": str(target), "sha256": digest, "duration": round(duration, 3)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
