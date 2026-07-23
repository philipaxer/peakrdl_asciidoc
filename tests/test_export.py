import os

import pytest
from systemrdl import RDLCompiler

from peakrdl_asciidoc import AsciiDocExporter

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")


def elaborate(rdl_name):
    rdlc = RDLCompiler()
    rdlc.compile_file(os.path.join(DATA_DIR, rdl_name))
    return rdlc.elaborate().top


def render(tmp_path, rdl_name, **kwargs):
    top = elaborate(rdl_name)
    out = tmp_path / "out.adoc"
    AsciiDocExporter().export(top, str(out), **kwargs)
    return out.read_text()


# ---------------------------------------------------------------------------
# Layout: sections
# ---------------------------------------------------------------------------
def test_sections_emits_block_headings(tmp_path):
    text = render(tmp_path, "multiblock.rdl", layout="sections")
    assert "= Top Level" in text
    # Each block gets its own section heading from the `name` property.
    assert "== Diagnostic" in text
    assert "== DMA Engine" in text


def test_sections_per_block_summary(tmp_path):
    text = render(tmp_path, "multiblock.rdl", layout="sections", summary=True)
    # Summary table header appears (once per block that has registers).
    assert text.count("| Offset | Register | Description | Reset") >= 2


def test_no_summary_omits_tables(tmp_path):
    text = render(tmp_path, "multiblock.rdl", layout="sections", summary=False)
    assert "| Offset | Register | Description | Reset" not in text
    # Detail field tables are still present.
    assert "| Bits | Field | Access | Reset | Description" in text


# ---------------------------------------------------------------------------
# Layout: flat
# ---------------------------------------------------------------------------
def test_flat_single_global_summary(tmp_path):
    text = render(tmp_path, "multiblock.rdl", layout="flat", summary=True)
    # Exactly one summary table in flat mode.
    assert text.count("| Offset | Register | Description | Reset") == 1
    # No per-block section headings in flat mode.
    assert "== Diagnostic" not in text
    assert "== DMA Engine" not in text
    # Registers referenced by hierarchical path.
    assert "diag.status" in text
    assert "dma.start" in text


# ---------------------------------------------------------------------------
# Content correctness
# ---------------------------------------------------------------------------
def test_reset_hex_combined(tmp_path):
    # ctrl: en[0]=1, mode[2:1]=0  ->  reset 0x1
    text = render(tmp_path, "multiblock.rdl")
    assert "`0x1`" in text


def test_enum_encoding_table(tmp_path):
    text = render(tmp_path, "multiblock.rdl")
    assert "field encoding" in text
    assert "Full speed" in text  # desc of enum member `fast`
    assert "fast" in text


def test_field_access_strings(tmp_path):
    text = render(tmp_path, "multiblock.rdl")
    # status.busy is sw=r  -> ro
    assert "| ro " in text
    # ctrl.en is sw=rw     -> rw
    assert "| rw " in text


# ---------------------------------------------------------------------------
# Arrays: render once + offset formula
# ---------------------------------------------------------------------------
def test_array_rendered_once(tmp_path):
    text = render(tmp_path, "arrays.rdl", layout="sections")
    # The regfile array heading appears exactly once, with its dimension.
    assert text.count("== Channel[12]") == 1


def test_array_offset_formula(tmp_path):
    text = render(tmp_path, "arrays.rdl", layout="sections")
    assert "0x1000 + N*0x200" in text
    assert "N = 0..11" in text


def test_inner_register_array_formula(tmp_path):
    text = render(tmp_path, "arrays.rdl", layout="sections")
    # sample[4] @ 0x10 += 0x4 inside the channel regfile.
    assert "sample[4]" in text
    assert "0x10 + N*0x4" in text


def test_flat_arrays_not_unrolled(tmp_path):
    text = render(tmp_path, "arrays.rdl", layout="flat")
    # Would be 12*(1 cfg) if unrolled; kept as single entries instead.
    assert "channel[12].cfg" in text
    assert "channel[0]" not in text


# ---------------------------------------------------------------------------
# Field property annotations
# ---------------------------------------------------------------------------
def test_field_annotations_present(tmp_path):
    text = render(tmp_path, "flags.rdl", field_props=True)
    assert "(Clear on read)" in text
    assert "(Clear on write)" in text
    assert "(Set on write)" in text
    assert "(Self-clearing (single pulse))" in text
    assert "(Counter)" in text
    assert "(Sticky)" in text


def test_field_annotations_appended_to_desc(tmp_path):
    # rc_flag has both a description and a clear-on-read side effect.
    text = render(tmp_path, "flags.rdl", field_props=True)
    assert "Interrupt status register" in text  # register desc still present


def test_field_props_off_by_default(tmp_path):
    text = render(tmp_path, "flags.rdl")  # no field_props arg -> default
    assert "(Clear on read)" not in text
    assert "(Counter)" not in text


def test_no_field_props(tmp_path):
    text = render(tmp_path, "flags.rdl", field_props=False)
    for note in ("(Clear on read)", "(Counter)", "(Sticky)", "(Set on write)"):
        assert note not in text
    # Field table itself is still rendered.
    assert "`rc_flag`" in text


def test_plain_field_has_no_annotation(tmp_path):
    text = render(tmp_path, "flags.rdl", field_props=True)
    # The `plain` field row should carry no parenthesised note.
    plain_line = next(ln for ln in text.splitlines() if "`plain`" in ln)
    assert "(" not in plain_line


# ---------------------------------------------------------------------------
# Option validation
# ---------------------------------------------------------------------------
def test_invalid_layout_raises(tmp_path):
    top = elaborate("multiblock.rdl")
    with pytest.raises(ValueError):
        AsciiDocExporter().export(top, str(tmp_path / "x.adoc"), layout="bogus")
