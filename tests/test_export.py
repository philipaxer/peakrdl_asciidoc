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
# Summary cross-reference links
# ---------------------------------------------------------------------------
def test_summary_links_to_register_anchor(tmp_path):
    text = render(tmp_path, "multiblock.rdl", layout="sections")
    # Register detail section carries an explicit anchor.
    assert "[#reg_top_ctrl]" in text
    # Summary cell cross-references that anchor.
    assert "<<reg_top_ctrl,`ctrl`>>" in text


def test_every_summary_xref_has_matching_anchor(tmp_path):
    import re as _re

    for layout in ("sections", "flat"):
        text = render(tmp_path, "arrays.rdl", layout=layout)
        xrefs = set(_re.findall(r"<<(reg_[A-Za-z0-9_]+),", text))
        anchors = set(_re.findall(r"\[#(reg_[A-Za-z0-9_]+)\]", text))
        assert xrefs, f"no xrefs found in {layout} layout"
        assert xrefs <= anchors, f"dangling xrefs in {layout}: {xrefs - anchors}"


def test_array_register_anchor_is_valid_id(tmp_path):
    # Array names contain [] and . which must be sanitised out of the ID.
    text = render(tmp_path, "arrays.rdl", layout="flat")
    assert "[#reg_arraydev_channel_12_cfg]" in text
    assert "<<reg_arraydev_channel_12_cfg,`arraydev.channel[12].cfg`>>" in text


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
    # status.busy is sw=r  -> RO
    assert "| RO " in text
    # ctrl.en is sw=rw     -> RW
    assert "| RW " in text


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
    assert "(Self-clearing)" in text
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
# Autogenerated banner
# ---------------------------------------------------------------------------
def test_autogenerated_banner(tmp_path):
    text = render(tmp_path, "multiblock.rdl")
    lines = text.splitlines()
    # Banner is the very first thing in the file, as AsciiDoc comments.
    assert lines[0].startswith("// This file was automatically generated by peakrdl-asciidoc")
    assert any("DO NOT EDIT MANUALLY" in ln for ln in lines[:3])


def test_banner_present_without_title(tmp_path):
    text = render(tmp_path, "multiblock.rdl", show_title=False)
    assert text.startswith("// This file was automatically generated by peakrdl-asciidoc")


# ---------------------------------------------------------------------------
# Title / TOC
# ---------------------------------------------------------------------------
def test_default_has_doc_title_and_toc(tmp_path):
    text = render(tmp_path, "multiblock.rdl")  # default
    assert "= Top Level" in text.splitlines()  # level-0 document title
    assert ":toc:" in text
    assert ":toclevels:" in text


def test_no_toc_keeps_title(tmp_path):
    text = render(tmp_path, "multiblock.rdl", toc=False)
    assert "= Top Level" in text.splitlines()  # title still present
    assert ":toc:" not in text
    assert ":toclevels:" not in text


def test_custom_title(tmp_path):
    text = render(tmp_path, "multiblock.rdl", title="My Registers")
    assert "= My Registers" in text.splitlines()


def test_no_title_omits_title_and_promotes_headings(tmp_path):
    text = render(tmp_path, "multiblock.rdl", show_title=False)
    # No title heading, no TOC.
    assert "= Top Level" not in text
    assert ":toc:" not in text
    # Blocks that were `== Diagnostic` are promoted to `= Diagnostic`.
    assert "= Diagnostic" in text
    assert "== Diagnostic" not in text
    # A register inside the block moves from `=== status` to `== status`.
    assert "== status" in text
    assert "=== status" not in text
    # Loose top-level register promoted from `== ctrl` to `= ctrl`.
    assert "= ctrl" in text
    # Description paragraph is retained.
    assert "Example device with multiple blocks." in text


def test_no_title_with_heading_offset(tmp_path):
    # no title + offset 1: content that was `==` -> `=` -> shifted back to `==`.
    text = render(tmp_path, "multiblock.rdl", show_title=False, heading_offset=1)
    assert "== Diagnostic" in text
    assert "= Diagnostic" not in text.replace("== Diagnostic", "")


# ---------------------------------------------------------------------------
# Heading offset (embedding)
# ---------------------------------------------------------------------------
def test_heading_offset_shifts_title_and_sections(tmp_path):
    # offset 2, title "Registers": title becomes a === section, blocks ====.
    text = render(
        tmp_path, "multiblock.rdl", title="Registers", heading_offset=2
    )
    assert "=== Registers" in text
    assert "==== Diagnostic" in text
    # Not a level-0 document title any more.
    assert "= Registers" not in text.splitlines()


def test_heading_offset_suppresses_toc(tmp_path):
    # Even with toc requested (default), offset > 0 emits no TOC.
    text = render(tmp_path, "multiblock.rdl", heading_offset=2)
    assert ":toc:" not in text
    assert ":toclevels:" not in text


def test_heading_offset_shifts_flat_headings(tmp_path):
    text = render(
        tmp_path, "multiblock.rdl", layout="flat", title="Registers", heading_offset=2
    )
    # Title (===), summary/registers sections (====), register detail (=====).
    assert "=== Registers" in text
    assert "==== Register summary" in text
    assert "==== Registers" in text
    assert "===== ctrl" in text


def test_heading_offset_zero_is_default(tmp_path):
    text = render(tmp_path, "multiblock.rdl")
    assert "== Diagnostic" in text
    assert "==== Diagnostic" not in text


def test_negative_heading_offset_raises(tmp_path):
    top = elaborate("multiblock.rdl")
    with pytest.raises(ValueError):
        AsciiDocExporter().export(
            top, str(tmp_path / "x.adoc"), heading_offset=-1
        )


# ---------------------------------------------------------------------------
# Option validation
# ---------------------------------------------------------------------------
def test_invalid_layout_raises(tmp_path):
    top = elaborate("multiblock.rdl")
    with pytest.raises(ValueError):
        AsciiDocExporter().export(top, str(tmp_path / "x.adoc"), layout="bogus")


# ---------------------------------------------------------------------------
# Conditional output (ifdef property)
# ---------------------------------------------------------------------------
def test_ifdef_off_by_default(tmp_path):
    text = render(tmp_path, "conditional.rdl")
    assert "ifdef::" not in text
    assert "endif::" not in text


def test_ifdef_wraps_block_section(tmp_path):
    text = render(tmp_path, "conditional.rdl", ifdef_property="doc_if")
    lines = text.splitlines()
    start = lines.index("ifdef::has-timer[]")
    end = len(lines) - 1 - lines[::-1].index("endif::has-timer[]")
    assert lines[start + 1] == "== Timer"
    # Both registers of the block sit inside its conditional.
    assert start < lines.index("=== div") < end
    assert start < lines.index("=== trim") < end


def test_ifdef_wraps_register_and_summary_row(tmp_path):
    text = render(tmp_path, "conditional.rdl", ifdef_property="doc_if")
    assert "ifdef::has-dbg[]\n[#reg_top_dbg]\n== dbg\n" in text
    assert "ifdef::has-dbg[]\n| `0x4` | <<reg_top_dbg,`dbg`>> |" in text
    # Section and summary row are each closed.
    assert text.count("ifdef::has-dbg[]") == 2
    assert text.count("endif::has-dbg[]") == 2


def test_ifdef_wraps_field_row_and_encoding(tmp_path):
    text = render(tmp_path, "conditional.rdl", ifdef_property="doc_if")
    assert "ifdef::has-turbo[]\n| 1 | `turbo` |" in text
    assert "ifdef::has-turbo[]\n.`turbo` field encoding" in text
    assert text.count("endif::has-turbo[]") == 2
    # The unconditional field of the same register is not wrapped.
    assert "ifdef::has-turbo[]\n| 0 | `en`" not in text


def test_ifdef_accepts_joined_attributes(tmp_path):
    text = render(tmp_path, "conditional.rdl", ifdef_property="doc_if")
    assert "ifdef::internal,has-trim[]\n[#reg_top_timer_trim]" in text
    assert "endif::internal,has-trim[]" in text


def test_ifdef_balanced(tmp_path):
    for layout in ("sections", "flat"):
        text = render(
            tmp_path, "conditional.rdl", layout=layout, ifdef_property="doc_if"
        )
        stack = []
        for line in text.splitlines():
            if line.startswith("ifdef::"):
                stack.append(line[len("ifdef::"):])
            elif line.startswith("endif::"):
                assert stack.pop() == line[len("endif::"):]
        assert not stack


def test_ifdef_flat_registers_inherit_block_condition(tmp_path):
    text = render(
        tmp_path, "conditional.rdl", layout="flat", ifdef_property="doc_if"
    )
    # No block section exists in the flat layout, so the register carries it.
    assert "ifdef::has-timer[]\n[#reg_top_timer_div]" in text
    assert (
        "ifdef::has-timer[]\nifdef::internal,has-trim[]\n[#reg_top_timer_trim]"
        in text
    )
    assert "ifdef::has-timer[]\n| `0x100` | <<reg_top_timer_div," in text


def test_ifdef_undefined_property_raises(tmp_path):
    top = elaborate("multiblock.rdl")
    with pytest.raises(ValueError, match="not defined"):
        AsciiDocExporter().export(
            top, str(tmp_path / "x.adoc"), ifdef_property="doc_if"
        )


def test_ifdef_invalid_value_raises(tmp_path):
    top = elaborate("conditional_bad.rdl")
    with pytest.raises(ValueError, match="attribute name"):
        AsciiDocExporter().export(
            top, str(tmp_path / "x.adoc"), ifdef_property="doc_if"
        )


# ---------------------------------------------------------------------------
# Anchor prefix
# ---------------------------------------------------------------------------
def test_anchor_prefix_on_anchors_and_links(tmp_path):
    text = render(tmp_path, "multiblock.rdl", anchor_prefix="{inst}-")
    assert "[#{inst}-reg_top_ctrl]" in text
    assert "<<{inst}-reg_top_ctrl,`ctrl`>>" in text
    # No anchor or link is left without the prefix.
    assert "[#reg_" not in text
    assert "<<reg_" not in text


def test_anchor_prefix_flat(tmp_path):
    text = render(
        tmp_path, "multiblock.rdl", layout="flat", anchor_prefix="{inst}-"
    )
    assert "[#{inst}-reg_top_diag_status]" in text
    assert "<<{inst}-reg_top_diag_status,`top.diag.status`>>" in text
