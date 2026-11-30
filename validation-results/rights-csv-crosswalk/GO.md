Explicit trigger for one final metadata-only rights crosswalk after basename/source-prefix normalization fix. No media.
Final trigger: basename, extension and source-prefix normalization corrected; exact-ID permission audit now runs after private upload.
Retry: corrected fake Drive permission API exception fixture; run read-only permissions audit after upload.
Final retry: Drive permission audit and uploader now import credentials from the checked-out private agent root.
Retry after fixing JSON receipt newline serialization and adding a static regression guard. The exact-ID permissions audit remains read-only.
Retry 2026-11-30: corrected static guard to accept exactly one JSON whitespace newline and reject doubled literal backslash-n. Metadata-only; exact historical Drive IDs only; no audio access, no rights approvals, no permission changes.