# PeakRDL-asciidoc

Export a [SystemRDL](https://www.accellera.org/downloads/standards/systemrdl)
register model to [AsciiDoc](https://asciidoc.org/) documentation.

This is a [PeakRDL](https://peakrdl.readthedocs.io) exporter plugin. Once
installed it adds a `peakrdl asciidoc` subcommand that walks an elaborated
register model and emits an AsciiDoc document with per-register field tables,
enum encodings, reset values, and address offsets.

## Features

- **Full field tables** — bits, field name, software access (`rw`/`ro`/`wo`),
  reset value, and description for every register.
- **Enum encoding tables** — fields with `encode` render a value/name/description
  table.
- **Access side-effect notes** (opt-in via `--field-props`) — annotate each
  field description with short parenthesised notes derived from the SystemRDL
  properties, e.g. `(Clear on read)`, `(Clear on write)`, `(Self-clearing
  (single pulse))`, `(Counter)`, `(Sticky)`.
- **Multiple blocks** — a top address map can contain several blocks
  (sub-`addrmap` / `regfile`) side by side, plus loose registers. All are
  documented.
- **Two layouts**
  - `sections` (default): each block gets its own AsciiDoc section, titled from
    its `name` property.
  - `flat`: one continuous stream of register tables with a single global
    summary.
- **Register summary tables** (on by default): a compact
  offset / register / description / reset overview. One per block in `sections`
  mode; one global table in `flat` mode. Disable with `--no-summary`.
- **Array-aware** — repeated (array) instances are documented **once** with an
  address-offset formula, e.g. `channel[12] @ 0x1000 += 0x200` renders as
  `0x1000 + N*0x200 (N = 0..11)` rather than 12 duplicated blocks.
- **Customizable** — override any built-in Jinja2 template via `--template-dir`.

## Installation

```bash
pip install peakrdl-asciidoc
```

This pulls in `systemrdl-compiler` and `jinja2`. To use the `peakrdl` command
line tool, also install PeakRDL (`pip install peakrdl`).

## Command line usage

```bash
# Default: sectioned layout with per-block summary tables
peakrdl asciidoc my_design.rdl -o my_design.adoc

# Flat layout, one big global summary
peakrdl asciidoc my_design.rdl -o my_design.adoc --layout flat

# No summary tables
peakrdl asciidoc my_design.rdl -o my_design.adoc --no-summary

# Annotate fields with access side-effects, e.g. (Clear on read)
peakrdl asciidoc my_design.rdl -o my_design.adoc --field-props

# Custom document title
peakrdl asciidoc my_design.rdl -o my_design.adoc --title "My Device Registers"
```

Summary tables are on by default (turn off with `--no-summary`); field
side-effect notes are off by default (turn on with `--field-props`).

Options:

| Option | Description |
| --- | --- |
| `-o PATH` | Output AsciiDoc file (required). |
| `--layout {sections,flat}` | Document layout. Default `sections`. |
| `--summary` / `--no-summary` | Emit register-summary tables. Default on. |
| `--field-props` | Annotate field descriptions with access side-effects. Off by default. |
| `--title TITLE` | Document title. Defaults to the top component's name. |
| `--template-dir DIR` | Directory of custom templates that override the built-ins. |

Render the resulting `.adoc` with
[Asciidoctor](https://asciidoctor.org/):

```bash
asciidoctor my_design.adoc          # -> HTML
asciidoctor-pdf my_design.adoc      # -> PDF
```

## Library usage

The exporter is usable standalone, without the PeakRDL command line tool:

```python
from systemrdl import RDLCompiler
from peakrdl_asciidoc import AsciiDocExporter

rdlc = RDLCompiler()
rdlc.compile_file("my_design.rdl")
root = rdlc.elaborate()

AsciiDocExporter().export(
    root.top,
    "my_design.adoc",
    layout="sections",   # or "flat"
    summary=True,        # register-summary tables (default on; --no-summary)
    field_props=False,   # field side-effect notes (default off; --field-props)
)
```

## Customizing output

Built-in templates live in `peakrdl_asciidoc/templates/`
(`top.adoc.jinja`, `block.adoc.jinja`, `summary.adoc.jinja`,
`register.adoc.jinja`). Copy any of them into your own directory, edit, and
point the exporter at it:

```bash
peakrdl asciidoc my_design.rdl -o out.adoc --template-dir ./my_templates
```

Templates in `--template-dir` take precedence over the built-ins; you only need
to override the file(s) you want to change.

## License

MIT — see [LICENSE](LICENSE).
