"""Turn YouTube Studio summaries into machine-readable PDCA feedback.

YouTube defines views, average view duration, average percentage viewed and
watch time on different bases. Views may include co-views; average duration and
percentage are based on engaged views and their corresponding watch time. This
module therefore never recomputes or rejects a report by multiplying metrics.
"""
from __future__ import annotations

import json
from pathlib import Path


def _number(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def analyze(report: dict) -> dict:
    duration = _number(report.get("video_duration_seconds"), 3600.0)
    average_seconds = _number(report.get("average_view_duration_seconds"))
    average_percent = _number(report.get("average_percentage_viewed"))
    if not average_percent and duration > 0 and average_seconds > 0:
        average_percent = average_seconds / duration * 100.0

    if average_percent < 10.0:
        retention = "EARLY_ABANDONMENT"
        music_action = "Reject mix continuity; inspect rhythm, energy and transitions before another release."
    elif average_percent >= 50.0:
        retention = "STRONG_RETENTION"
        music_action = "Preserve the musical continuity profile as a positive reference."
    else:
        retention = "MIXED_RETENTION"
        music_action = "Inspect audience-retention dips before changing the production profile."

    impressions = _number(report.get("impressions"))
    ctr = _number(report.get("impressions_ctr"))
    packaging = "INSUFFICIENT_REACH_SAMPLE" if impressions < 100 else (
        "LOW_PACKAGING_APPEAL" if ctr < 2.0 else "PACKAGING_SIGNAL_AVAILABLE"
    )
    return {
        "schema_version": 1,
        "video_id": report.get("video_id", ""),
        "title": report.get("title", ""),
        "observed_at": report.get("observed_at", ""),
        "source": report.get("source", "YouTube Studio user-provided summary"),
        "metrics_as_reported": dict(report),
        "interpretation": {
            "retention_class": retention,
            "packaging_class": packaging,
            "music_diagnosis": music_action,
            "metric_math_policy": "Do not reconcile views, average duration and watch time by multiplication; use YouTube's reported values.",
        },
        "learning_actions": {
            "selection": "Do not reject Jazz/Soul subgenres by label; require verified Jazz/Soul identity, pair continuity evidence and independent automatic audio evaluation.",
            "mixing": "Use equal-power crossfades and reject hard concatenation or abrupt energy changes.",
            "qa": "Review the first 30 seconds and every track boundary; map future retention dips to the boundary nearest the drop.",
            "packaging": "Treat CTR and impressions as packaging/reach signals, separately from musical retention.",
        },
    }


def write_feedback(report: dict, output: Path) -> dict:
    feedback = analyze(report)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(feedback, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return feedback


__all__ = ["analyze", "write_feedback"]
