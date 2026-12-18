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
  offset / register / description / reset overview. The register name in each
  row is a cross-reference link that jumps to that register's detail table. One
  summary per block in `sections` mode; one global table in `flat` mode.
  Disable with `--no-summary`.
- **Array-aware** — repeated (array) instances are documented **once** with an
  address-offset formula, e.g. `channel[12] @ 0x1000 += 0x200` renders as
  `0x1000 + N*0x200 (N = 0..11)` rather than 12 duplicated blocks.
- **Standalone or includable** — by default a complete document (level-0 title +
  TOC). Use `--no-toc` to drop the TOC, and `--heading-offset N` to push the
  title down to a normal section heading so the output can be `include::`-ed
  under an existing section of a larger document.
- **Conditional output** (opt-in via `--ifdef-property`) — a block, register or
  field tagged in the SystemRDL source is wrapped in `ifdef::...[]`, so the
  including document selects per build which parts are rendered.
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

# Standalone document without a table of contents
peakrdl asciidoc my_design.rdl -o my_design.adoc --no-toc

# No title heading at all (top-level blocks become the highest headings)
peakrdl asciidoc my_design.rdl -o my_design.adoc --no-title

# Includable section for a larger document
peakrdl asciidoc my_design.rdl -o registers.adoc --title Registers --heading-offset 2
```

### Including the output in a larger document

`--heading-offset N` adds `N` levels to **every** generated heading, including
the title. At `N = 0` the title is a level-0 AsciiDoc document title (`= Title`)
and a TOC may be emitted. At `N >= 1` the title becomes a regular section
heading and no TOC is emitted, so the file slots cleanly under a parent section.

For a parent structured like:

```asciidoc
== Some Section
include::registers.adoc[]
```

generate with `--title Registers --heading-offset 2`, which produces:

```asciidoc
=== Registers
==== ctrl
...
```

This is equivalent to AsciiDoc's own `include::registers.adoc[leveloffset=+2]`,
which you can use instead if you prefer to keep the offset in the parent
document (in that case generate with the default `--heading-offset 0`).

### Conditional output and repeated includes

One register description often serves several builds of a design that differ
in which optional parts exist. Declare a string property in the SystemRDL
source and assign it wherever a block, register or field is optional; the
value is the AsciiDoc attribute that must be set for that part to be rendered:

```systemrdl
property doc_if { component = addrmap | regfile | reg | field; type = string; };

addrmap my_design {
    regfile {
        doc_if = "has-timer";
        reg { field { sw = rw; hw = r; } value[15:0] = 0; } div @ 0x0;
    } timer @ 0x100;
};
```

```bash
peakrdl asciidoc my_design.rdl -o registers.adoc --ifdef-property doc_if
```

The timer section is emitted between `ifdef::has-timer[]` and
`endif::has-timer[]`, and the parent document decides:

```asciidoc
:has-timer:
include::registers.adoc[]
```

A value may join several attributes with `,` (any of them) or `+` (all of
them), as `ifdef` itself accepts. A tagged register is also removed from the
summary table, and a tagged field from its register's field table.

To include the same output more than once in one document, for example once
per instance of a block, the anchors must differ per include. Generate with
an attribute reference as the prefix and set that attribute before each
include:

```bash
peakrdl asciidoc my_design.rdl -o registers.adoc --anchor-prefix '{inst}-'
```

```asciidoc
:inst: timer0
include::registers.adoc[]

:inst: timer1
include::registers.adoc[]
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
| `--no-title` | Omit the title heading; every content heading moves up one level (top-level blocks become the highest headings). No TOC. |
| `--no-toc` | Do not emit the `:toc:` header attributes. A TOC is only ever emitted with a level-0 title (title shown, `--heading-offset` 0). |
| `--heading-offset N` | Add N levels to every generated heading (including the title) so the output nests under an existing section. Default 0. |
| `--ifdef-property NAME` | Wrap every block, register or field that assigns the user-defined string property NAME in `ifdef::<value>[]` ... `endif::<value>[]`. Off by default. |
| `--anchor-prefix TEXT` | Put TEXT in front of every register anchor and every cross-reference to one. Default empty. |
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
    show_title=True,     # emit the title heading (--no-title)
    toc=True,            # emit :toc: header, title + offset 0 only (--no-toc)
    heading_offset=0,    # shift all headings incl. title deeper (--heading-offset)
    ifdef_property=None, # property whose value wraps a part in ifdef (--ifdef-property)
    anchor_prefix="",    # text before every register anchor (--anchor-prefix)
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
