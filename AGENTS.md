# Repository Language Policy

- Write all documentation, comments, annotations, interface copy, commit subjects,
  pull-request descriptions, and other repository-facing explanations in English.
- Do not introduce literal Han characters or CJK punctuation into tracked files
  or filenames. Run `python scripts/check_english_only.py` before uploading.
- Exact external field names, publisher identities, source-language search terms,
  and linguistic regression fixtures may require non-English runtime values.
  Represent that compatibility data with ASCII Unicode escapes supported by its
  language or file format. Explain its purpose in English; do not replace real
  identities with invented translations.
- Keep credentials, actual news snapshots, local product assets, and task receipts
  out of the public repository.
- The continuous news collection and Xiumi layout task was stopped by the user.
  Do not resume it merely because code maintenance or archiving is requested.
