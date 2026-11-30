from pathlib import Path


def main() -> int:
    needle = "python main.py drive-status"
    workflows = sorted(Path(".github/workflows").glob("*.yml"))
    offenders = [
        path.as_posix()
        for path in workflows
        if needle in path.read_text(encoding="utf-8")
    ]
    if offenders:
        raise SystemExit("public_drive_status_command_found:" + ",".join(offenders))
    print(f"PASS: {len(workflows)} public workflow files contain no broad drive-status command.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
