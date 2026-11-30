from pathlib import Path


def main() -> int:
    workflow = Path(".github/workflows/rights-csv-private-drive-forensics.yml").read_text(encoding="utf-8")
    forbidden = (
        "PRIVATE_DRIVE_REPORTS=",
        'print(json.dumps(links',
        'print("PRIVATE_DRIVE_REPORTS',
    )
    for token in forbidden:
        if token in workflow:
            raise SystemExit(f"private_drive_log_leak:{token}")
    if 'print("PRIVATE_DRIVE_UPLOAD_STATUS="' not in workflow:
        raise SystemExit("sanitized_private_drive_upload_status_missing")
    if '"private_links_withheld": True' not in workflow:
        raise SystemExit("private_drive_links_must_be_withheld")

    # The workflow's Python source must append one actual newline character
    # to the JSON receipt. A doubled backslash would serialize literal "\\n".
    if r'+ "\\n"' in workflow:
        raise SystemExit("private_drive_receipt_must_use_json_whitespace_newline")
    if r'+ "\n"' not in workflow:
        raise SystemExit("private_drive_receipt_newline_escape_missing")

    print("PASS: private Drive identifiers and links are not emitted to public logs.")
    print("PASS: private Drive receipt uses a JSON whitespace newline.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
