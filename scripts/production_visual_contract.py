#!/usr/bin/env python3
"""Audit the visual contract that production actually renders.

The Jazz Soul Beat agent renders **one approved base plate** for the whole
video, with a locked camera and localized, mask-bound motion. The reusable
category library of 48 independent scenes is a *library completeness* target
for the scene factory; production never reads that manifest.

Auditing the 48 scene target as if it were a production readiness check made
the autonomous watchdog fail on every single cycle, which silenced the whole
supervision loop over an artifact that no render consumes.

This audit therefore verifies the contract production really consumes, and it
binds itself to the code the runner executes, so a change of render profile is
caught instead of silently accepted.

Every check is fail-closed. The legacy category library is reported as a
finding, never as a production gate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
COVER_MARKERS = ("cover", "banner", "thumbnail", "thumb")
LEGACY_SCENE_TARGET = 48
AGENT_RENDER_TOKENS = (
    "approved_single_image",
    "SINGLE_APPROVED_IMAGE",
    '"scene_count": 1',
    '"camera": "locked"',
    '"publication": "DISABLED"',
)
SHA_RECORD = re.compile(r"SHA-256:[\s`\"']*([a-f0-9]{64})", re.IGNORECASE)
ASSET_HEADING = re.compile(r"^[-*#]*\s*Asset:\s*`?([^\s`]+)`?", re.IGNORECASE | re.MULTILINE)


class VisualContractAuditError(RuntimeError):
    """Raised when the audit itself cannot be performed."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VisualContractAuditError(f"visual_contract_config_unreadable:{path}") from exc
    if not isinstance(data, dict):
        raise VisualContractAuditError(f"visual_contract_config_malformed:{path}")
    return data


def _image_size(path: Path) -> tuple[int, int] | None:
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        with Image.open(path) as image:
            return int(image.width), int(image.height)
    except Exception:
        return None


def _candidate_plates(agent_root: Path) -> list[Path]:
    root = agent_root / "assets" / "visual-agents" / "approved-style-samples"
    if not root.is_dir():
        return []
    return sorted(
        path for path in root.rglob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
    )


def _is_cover(path: Path) -> bool:
    name = path.name.casefold()
    return any(marker in name for marker in COVER_MARKERS)


def select_base_plate(agent_root: Path, environ: dict[str, str] | None = None) -> Path | None:
    """Select the approved video base plate, never a channel cover.

    The explicit override wins. Otherwise the approved samples are inspected
    and every cover or banner is excluded: a channel banner is not a video
    base plate, and selecting it by filename order silently shipped the wrong
    asset into review renders.
    """
    env = environ if environ is not None else dict(os.environ)
    requested = (env.get("JSB_BACKGROUND_IMAGE") or env.get("JSB_APPROVED_STYLE_IMAGE") or "").strip()
    if requested:
        candidate = Path(requested)
        if not candidate.is_absolute():
            candidate = agent_root / candidate
        return candidate if candidate.is_file() else None
    plates = [path for path in _candidate_plates(agent_root) if not _is_cover(path)]
    return plates[0] if plates else None


def _recorded_digest(agent_root: Path, plate: Path) -> str | None:
    """Read the approval digest recorded next to the plate, when there is one.

    The approval records live in the sample README as one section per asset.
    Only the section that belongs to this plate is read, so a neighbouring
    asset can never certify this one.
    """
    for readme in (plate.parent / "README.md", plate.parent.parent / "README.md"):
        if not readme.is_file():
            continue
        text = readme.read_text(encoding="utf-8", errors="replace")
        headings = list(ASSET_HEADING.finditer(text))
        for position, heading in enumerate(headings):
            if heading.group(1).casefold() != plate.name.casefold():
                continue
            end = headings[position + 1].start() if position + 1 < len(headings) else len(text)
            section = text[heading.end():end]
            match = SHA_RECORD.search(section)
            if match:
                return match.group(1).casefold()
        if not headings and plate.name in text:
            match = SHA_RECORD.search(text.split(plate.name, 1)[1])
            if match:
                return match.group(1).casefold()
    return None


def _legacy_library_finding(agent_root: Path) -> dict[str, Any]:
    """Report the reusable category library without gating production on it."""
    root = agent_root / "assets" / "visual-agents" / "midnight_jazz_soul" / "scenes"
    manifest = root / "SCENE_MANIFEST.json"
    if not manifest.is_file():
        return {
            "status": "NOT_PRESENT",
            "scenes": 0,
            "target": LEGACY_SCENE_TARGET,
            "blocking": False,
            "detail": "Reusable category library is absent; production renders one approved plate.",
        }
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        scenes = data.get("scenes")
        count = len(scenes) if isinstance(scenes, list) else 0
    except (OSError, json.JSONDecodeError):
        return {
            "status": "UNREADABLE",
            "scenes": 0,
            "target": LEGACY_SCENE_TARGET,
            "blocking": False,
            "detail": "Reusable category manifest is unreadable; production does not consume it.",
        }
    return {
        "status": "INCOMPLETE" if count < LEGACY_SCENE_TARGET else "COMPLETE",
        "scenes": count,
        "target": LEGACY_SCENE_TARGET,
        "blocking": False,
        "detail": (
            "The 48 scene target governs the reusable category library, not the "
            "number of images inside one video. Production renders one approved plate."
        ),
    }


def _probe_size(video: Path) -> tuple[int, int] | None:
    """Read the real output resolution with ffprobe, when it is available."""
    import shutil
    import subprocess

    if not shutil.which("ffprobe"):
        return None
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height", "-of", "json", str(video)],
            check=True, capture_output=True, text=True,
        )
        streams = json.loads(result.stdout).get("streams") or []
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None
    if not streams:
        return None
    stream = streams[0]
    try:
        return int(stream["width"]), int(stream["height"])
    except (KeyError, TypeError, ValueError):
        return None


def _render_gate(runner_root: Path, agent_root: Path) -> tuple[bool, Any]:
    """Run the evidence bound render gate when a render is available.

    The render is matched to its provenance by digest, never by file name, so
    a stale provenance can never certify a different master.
    """
    import sys

    root = str(Path(runner_root).resolve())
    if root not in sys.path:
        sys.path.insert(0, root)
    from scripts.visual_quality_gate import inspect

    config = _load_json(runner_root / "config" / "visual_quality_gate.json")
    provenance_files = sorted(agent_root.glob("output/**/VISUAL_SCENE_PROVENANCE.json"))
    if not provenance_files:
        return True, {"status": "NO_RENDER_YET", "detail": "No rendered master to inspect yet."}
    videos = {path: _sha256(path) for path in sorted(agent_root.glob("output/**/video.mp4"))}
    for provenance_path in reversed(provenance_files):
        try:
            provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False, {"status": "FAIL", "failures": ["provenance_unreadable"]}
        declared = provenance.get("video_sha256")
        matched = [path for path, digest in videos.items() if declared and digest == declared]
        if not matched:
            continue
        video = matched[0]
        size = _probe_size(video)
        if size is None:
            size = (int(provenance["width"]), int(provenance["height"])) if (
                provenance.get("width") and provenance.get("height")
            ) else None
        if size is None:
            return False, {"status": "FAIL", "failures": ["render_dimension_probe_unavailable"]}
        result = inspect(video, provenance, width=size[0], height=size[1], config=config)
        result["video"] = str(video)
        result["provenance"] = str(provenance_path)
        return result["status"] == "PASS", result
    return False, {"status": "FAIL", "failures": ["rendered_master_missing_or_digest_mismatch"]}


def audit(
    agent_root: Path,
    runner_root: Path,
    *,
    run_id: str = "",
    environ: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Audit the production visual contract and return an evidence report."""
    agent_root = Path(agent_root).resolve()
    runner_root = Path(runner_root).resolve()
    checks: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []

    def check(name: str, passed: bool, detail: Any) -> None:
        checks.append({"name": name, "passed": bool(passed), "detail": detail})

    motion = _load_json(runner_root / "config" / "visual_motion_agent.json")
    forbidden = [str(item) for item in motion.get("forbidden", [])]
    human_gates = [str(item) for item in motion.get("human_gates", [])]
    profile_ok = (
        motion.get("allowed_profile") == "single_approved_plate_integrated_motion"
        and (motion.get("motion_contract") or {}).get("camera") == "locked"
        and "camera_pan" in forbidden
        and "camera_zoom" in forbidden
        and "camera_parallax" in forbidden
        and "automatic_publication" in forbidden
        and "publication_approval" in human_gates
    )
    check(
        "production_profile_single_approved_plate",
        profile_ok,
        {
            "allowed_profile": motion.get("allowed_profile"),
            "camera": (motion.get("motion_contract") or {}).get("camera"),
            "forbidden": forbidden,
            "human_gates": human_gates,
        },
    )

    plate = select_base_plate(agent_root, environ)
    check(
        "approved_base_plate_selected",
        plate is not None and plate.is_file() and not _is_cover(plate),
        {
            "plate": str(plate) if plate else None,
            "is_cover_or_banner": _is_cover(plate) if plate else None,
            "candidate_count": len(_candidate_plates(agent_root)),
        },
    )

    if plate is not None and plate.is_file():
        digest = _sha256(plate)
        recorded = _recorded_digest(agent_root, plate)
        check(
            "approved_base_plate_integrity",
            recorded is not None and recorded == digest,
            {
                "sha256": digest,
                "recorded_sha256": recorded,
                "match": recorded is not None and recorded == digest,
            },
        )
        size = _image_size(plate)
        ratio = (size[0] / size[1]) if size and size[1] else 0.0
        check(
            "approved_base_plate_technical_qa",
            bool(size) and plate.stat().st_size > 0 and abs(ratio - 16 / 9) <= 0.02,
            {"size": list(size) if size else None, "aspect_ratio": round(ratio, 4),
             "bytes": plate.stat().st_size},
        )
        minimum = (motion.get("professional_effect_stack") or {}).get("minimum_base_resolution")
        if size and isinstance(minimum, list) and len(minimum) == 2:
            findings.append({
                "name": "base_plate_resolution",
                "blocking": False,
                "detail": {
                    "plate_size": list(size),
                    "minimum_base_resolution": minimum,
                    "meets_minimum": size[0] >= minimum[0] and size[1] >= minimum[1],
                    "note": "The professional effect stack is optional; the render gate checks the output resolution.",
                },
            })
    else:
        check("approved_base_plate_integrity", False, {"sha256": None, "recorded_sha256": None})
        check("approved_base_plate_technical_qa", False, {"size": None})

    agent_main = agent_root / "main.py"
    if agent_main.is_file():
        source = agent_main.read_text(encoding="utf-8", errors="replace")
        missing = [token for token in AGENT_RENDER_TOKENS if token not in source]
        check(
            "agent_render_profile_matches",
            not missing,
            {
                "agent_main": str(agent_main),
                "required_tokens": list(AGENT_RENDER_TOKENS),
                "missing_tokens": missing,
            },
        )
    else:
        check("agent_render_profile_matches", False, {"agent_main": str(agent_main), "missing_tokens": list(AGENT_RENDER_TOKENS)})

    try:
        render_ok, render_detail = _render_gate(runner_root, agent_root)
    except Exception as exc:  # the audit must report, never crash the watchdog
        render_ok, render_detail = False, {"status": "FAIL", "failures": [f"render_gate_error:{type(exc).__name__}"]}
    check("render_quality_gate", render_ok, render_detail)

    findings.append({"name": "legacy_category_library", **_legacy_library_finding(agent_root)})

    status = "PASS" if all(item["passed"] for item in checks) else "FAIL"
    return {
        "audit": "production_visual_contract",
        "run_id": run_id,
        "status": status,
        "checks": checks,
        "findings": findings,
        "publication": "DISABLED",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent-root", type=Path, default=Path("."))
    parser.add_argument("--runner-root", type=Path, default=Path(".."))
    parser.add_argument("--run-id", default="")
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--print-plate",
        action="store_true",
        help="Print the selected approved video base plate and exit.",
    )
    args = parser.parse_args()
    if args.print_plate:
        plate = select_base_plate(args.agent_root)
        if plate is None:
            print("No approved video base plate is available.", file=sys.stderr)
            return 1
        print(plate)
        return 0
    report = audit(args.agent_root, args.runner_root, run_id=args.run_id)
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
