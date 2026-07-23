# Changelog

## 0.2.0

- Include support for larger documents:
  - `--heading-offset N` shifts every generated heading (including the title)
    deeper, so the output can be `include::`-ed below an existing section.
    Equivalent to AsciiDoc's `leveloffset`. A TOC is only emitted at offset 0.
  - `--no-title` omits the title heading and promotes every content heading up
    one level (top-level blocks become the highest headings).
  - `--no-toc` omits the `:toc:` document-header attributes.
- Register-summary rows now link the register name to its detail table via an
  AsciiDoc cross-reference, using stable array-safe anchors.
- Every generated file now begins with an "automatically generated, do not edit
  manually" banner comment that includes the tool version.
- Field access side-effect notes shortened (e.g. `Self-clearing`) and the
  software-access column capitalised (`RW` / `RO` / `WO`).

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
