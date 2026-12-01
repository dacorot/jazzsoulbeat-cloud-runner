# Jazz Soul Beat — Free-Only Original Music Producer

The active free producers submit candidates to an independent, automatic music-quality evaluator. `.github/workflows/music-producer-stable-audio3.yml` requests an original instrumental jazz/soul audition from Stability AI's official `stabilityai/stable-audio-3` Space; `.github/workflows/music-producer-diffrhythm2.yml` remains available for Christian Jazz & Worship vocal auditions. The legacy ACE-Step workflow is retained only as a manual diagnostic because its provider currently reports an uninitialized model; it no longer runs by push or schedule. Routine owner listening is not an approval gate. **Three videos per week are not available yet.**

The current real auditions are listed in [`music-production/AUDITION_INDEX.json`](music-production/AUDITION_INDEX.json). They include two independent Stable Audio 3 instrumental candidates of 360 and 330 seconds, each with its own SHA-256 value and approval request ID; neither candidate is an approved track.

## Verified operational history — 2026-11-14

- Run [43642680136](https://github.com/dacorot/jazzsoulbeat-cloud-runner/actions/runs/43642680136): one **real model-generated 180-second jazz/soul audio**, SHA-256 `84169a019eb2e48f171d0c9a99ec1fd4906a8206ac9647712ffb7cce243f2200`, 48 kHz stereo, stored in private Drive.
- [Private waveform QA](https://github.com/dacorot/jazzsoulbeat-cloud-runner/actions/runs/43643173313): passed duration, SHA-256, presence of audio, mean level −14.3 dB, peak 0.0 dB and no extended silence. **This is technical QC only; musical merit is unverified.**
- Run [43643343102](https://github.com/dacorot/jazzsoulbeat-cloud-runner/actions/runs/43643343102): second 240-second attempt failed due **free ZeroGPU quota** (provider said 180 seconds requested, 145 seconds remaining; retry after about 9 hours). No paid fallback. The free service cannot guarantee schedule or throughput.
- Earlier Space/XL runs failed due missing initialized model and provider CPU–GPU tensor mismatch. These are upstream provider errors.
- The procedural 512-bar synthesizer was explicitly **rejected** by the channel owner. It is a test fixture, not a release-quality music generator.
- A real 360-second Stable Audio 3 Medium instrumental audition was generated on 2026-11-14 and passed technical-only QA at 44.1 kHz stereo with no extended silence. Its creative quality remains blocked until the independent evaluator emits a hash-bound improvement receipt against `Moonlit Coffeehouse`.
- A second real 330-second Stable Audio 3 Medium instrumental audition was generated with a distinct seed and passed the same technical-only QA. It remains pending automatic creative evaluation and separate rights review.

## Technical constraints

- No paid infrastructure, credits, subscriptions, local computer, third-party samples, public GitHub music artifacts, or automatic rights approval.
- On a successful external run: require exact media SHA-256, valid MP3 stream and duration, waveform QA, private Google Drive persistence; failed uploads must cause workflow failure.
- Audio remains ineligible until an independent evaluator records `APPROVED_IMPROVED` against the hash-bound baseline and a separate rights decision is verified. Technical tests alone never promote it; the owner is not part of routine creative approval.
- Exact-video SHA-256 release authorization is required before **private YouTube upload**. All public/social publication and public scheduling are explicitly disabled.
- `scripts/approval_gate.py` is the policy core for one-time, hash-bound requests. Audio requests are created as `PENDING_AUTOMATIC_QUALITY_EVALUATION` with `human_approval=false`; the gate rejects routine human audio decisions and never changes rights or YouTube permissions.
- `scripts/telegram_approval.py` remains an adapter for explicitly authorized non-audio/release review flows. The Stable Audio 3, DiffRhythm2 and music-review-package workflows do not invoke it for music, so no routine owner listening gate can be reintroduced by missing secrets or notification wiring.
- Every music audition workflow asserts the automatic-only state directly from `approval_ledger.json`; an independent quality receipt and separate rights evidence are still required before assembly.
- After an audio request is fully approved, `.github/workflows/build-approved-video-review.yml` can be run manually with its request ID to render a separate QHD video review and create a second hash-bound video request. It never uploads or publishes automatically.
- Video review requests expose a separate `Authorize PRIVATE YouTube upload` action only after creative approval and rights verification. [`export_video_approval.py`](scripts/export_video_approval.py) emits the exact MP4 approval manifest consumed by the private-only YouTube gate; it refuses incomplete or public approvals.
- Rights review is a separate manual action (`approval_gate.py rights-review`) requiring an authorized reviewer, an HTTPS evidence URL and written notes. It was not executed for the current auditions.
- After creative approval plus successful rights review, the hash-bound ledger sets `eligible_for_video_assembly=true`; this enables the next video workflow only and does not authorize YouTube. Private upload remains a separate decision.
- Each individual original song must be independently accepted before it can enter the longform library; looping a short song to simulate two hours is prohibited.

## Commands

```bash
python -m unittest discover -s tests -p 'test_music*.py' -v
python -m scripts.music_producer_agent
python -m scripts.music_audio_qc --report music-production/production_report.json
```

Stable Audio 3's official Space currently exposes `/infer` with the Medium variant up to 380 seconds. The adapter fails closed if that endpoint changes, records quota/rate-limit failures, and never falls back to a paid provider or the rejected procedural generator. The QA suite uses mocked external services and never incurs external calls.
