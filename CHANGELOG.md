# Changelog

## 0.1.0

Initial release.

- `peakrdl asciidoc` exporter subcommand and standalone `AsciiDocExporter`.
- Per-register field tables (bits, field, access, reset, description).
- Enum encoding tables for fields with `encode`.
- Optional access side-effect notes appended to field descriptions
  (clear-on-read, clear/set/toggle-on-write, single-pulse, counter, interrupt,
  sticky), enabled with `--field-props` (off by default).
- `sections` and `flat` layouts.
- Optional per-block / global register summary tables (`--summary` /
  `--no-summary`).
- Array-aware rendering: repeated instances documented once with an
  address-offset formula.
- Custom template override via `--template-dir`.
