"""Standalone AsciiDoc exporter for SystemRDL register models.

This module is intentionally free of any PeakRDL command-line dependencies so
that it can be reused directly as a library::

    from systemrdl import RDLCompiler
    from peakrdl_asciidoc import AsciiDocExporter

    rdlc = RDLCompiler()
    rdlc.compile_file("my_design.rdl")
    root = rdlc.elaborate()
    AsciiDocExporter().export(root.top, "my_design.adoc")
"""

from typing import List, Optional, Union

import jinja2
from systemrdl.rdltypes import OnReadType, OnWriteType
from systemrdl.node import (
    AddrmapNode,
    FieldNode,
    MemNode,
    Node,
    RegfileNode,
    RegNode,
    RootNode,
)

# Node types that are treated as "blocks" -- container instances that get their
# own section / summary table.
BlockNode = (AddrmapNode, RegfileNode, MemNode)


class AsciiDocExporter:
    """Render a SystemRDL register model as an AsciiDoc document."""

    def __init__(self, user_template_dir: Optional[str] = None) -> None:
        loaders: List[jinja2.BaseLoader] = []
        if user_template_dir:
            loaders.append(jinja2.FileSystemLoader(user_template_dir))
        loaders.append(jinja2.PackageLoader("peakrdl_asciidoc", "templates"))

        self.jj_env = jinja2.Environment(
            loader=jinja2.ChoiceLoader(loaders),
            trim_blocks=True,
            lstrip_blocks=True,
            keep_trailing_newline=True,
        )
        self.jj_env.filters["hex"] = _hex
        self.jj_env.filters["access"] = access_str
        self.jj_env.filters["bitrange"] = bitrange
        self.jj_env.globals["format_offset"] = format_offset
        self.jj_env.globals["index_ranges"] = index_ranges
        self.jj_env.globals["array_suffix"] = array_suffix
        self.jj_env.globals["reg_reset"] = reg_reset
        self.jj_env.globals["hier_name"] = hier_name
        self.jj_env.globals["field_annotations"] = field_annotations
        self.jj_env.globals["field_notes"] = field_notes

    def export(
        self,
        node: Union[RootNode, AddrmapNode],
        path: str,
        *,
        title: Optional[str] = None,
        layout: str = "sections",
        summary: bool = True,
        field_props: bool = False,
        template: str = "top.adoc.jinja",
    ) -> None:
        """Export ``node`` to an AsciiDoc file at ``path``.

        Parameters
        ----------
        node:
            The top ``AddrmapNode`` (or a ``RootNode``, whose ``top`` is used).
        title:
            Document title. Defaults to the node's ``name`` property or instance
            name.
        layout:
            ``"sections"`` (one AsciiDoc section per block) or ``"flat"`` (one
            continuous stream of register tables with a single global summary).
        summary:
            When ``True``, emit register-summary tables (per block in
            ``sections`` mode, one global table in ``flat`` mode).
        field_props:
            When ``True`` (default off), append short parenthesised notes to
            each field's description for access side-effects (clear-on-read,
            single-pulse, counter, ...).
        template:
            Name of the top-level template to render.
        """
        if isinstance(node, RootNode):
            node = node.top

        if layout not in ("sections", "flat"):
            raise ValueError("layout must be 'sections' or 'flat'")

        if title is None:
            title = node.get_property("name") or node.inst_name

        tmpl = self.jj_env.get_template(template)
        context = {
            "top": node,
            "title": title,
            "layout": layout,
            "summary": summary,
            "field_props": field_props,
            # Helpers for template traversal
            "child_blocks": child_blocks,
            "child_registers": child_registers,
            "all_registers": all_registers,
            "node_name": node_name,
            "display_name": display_name,
            "heading": heading,
            "get_desc": get_desc,
        }
        rendered = tmpl.render(**context)

        with open(path, "w", encoding="utf-8") as f:
            f.write(rendered)


# ---------------------------------------------------------------------------
# Traversal helpers
# ---------------------------------------------------------------------------
def child_registers(node: Node) -> List[RegNode]:
    """Direct register children of ``node`` (arrays appear once, not unrolled)."""
    return [c for c in node.children(unroll=False) if isinstance(c, RegNode)]


def child_blocks(node: Node) -> List[Node]:
    """Direct block children (addrmap/regfile/mem), arrays not unrolled."""
    return [c for c in node.children(unroll=False) if isinstance(c, BlockNode)]


def all_registers(node: Node) -> List[RegNode]:
    """Every register in the subtree, arrays kept as single entries."""
    return [d for d in node.descendants(unroll=False) if isinstance(d, RegNode)]


# ---------------------------------------------------------------------------
# Naming / formatting helpers
# ---------------------------------------------------------------------------
def array_suffix(node: Node) -> str:
    """Return e.g. ``[12]`` or ``[2][4]`` for an array node, else ``""``."""
    if getattr(node, "is_array", False) and node.array_dimensions:
        return "".join(f"[{d}]" for d in node.array_dimensions)
    return ""


def node_name(node: Node) -> str:
    """Instance name with any array dimensions appended."""
    return node.inst_name + array_suffix(node)


def display_name(node: Node) -> str:
    """Human title (``name`` property, falling back to instance name) plus
    any array dimensions -- used for block section headings."""
    name = node.get_property("name") or node.inst_name
    return name + array_suffix(node)


def hier_name(node: Node) -> str:
    """Dotted hierarchical name (array-safe), from the top block down to node.

    Unlike ``Node.get_path()`` this never requires array indices to be known;
    array segments keep their dimension suffix instead (e.g.
    ``grammeter[12].state[3]``).
    """
    parts: List[str] = []
    n: Optional[Node] = node
    while n is not None and not isinstance(n, RootNode) and n.inst_name:
        parts.append(n.inst_name + array_suffix(n))
        n = n.parent
    return ".".join(reversed(parts))


def heading(depth: int) -> str:
    """AsciiDoc section heading marker for a given nesting depth (>=0)."""
    return "=" * (depth + 1)


def get_desc(node: Node) -> str:
    """Single-line-friendly description text for a node ('' when absent)."""
    desc = node.get_property("desc")
    return desc.strip() if desc else ""


def _hex(value: Optional[int], width: int = 0) -> str:
    if value is None:
        return "-"
    if width:
        return f"0x{value:0{width}X}"
    return f"0x{value:X}"


def bitrange(field: FieldNode) -> str:
    if field.msb == field.lsb:
        return str(field.lsb)
    return f"{field.msb}:{field.lsb}"


_ONREAD_LABELS = {
    OnReadType.rclr: "Clear on read",
    OnReadType.rset: "Set on read",
}

_ONWRITE_LABELS = {
    OnWriteType.woclr: "Clear on write",
    OnWriteType.woset: "Set on write",
    OnWriteType.wot: "Toggle on write",
    OnWriteType.wzc: "Clear on write-zero",
    OnWriteType.wzs: "Set on write-zero",
    OnWriteType.wzt: "Toggle on write-zero",
    OnWriteType.wclr: "Clear on any write",
    OnWriteType.wset: "Set on any write",
}


def field_annotations(field: FieldNode) -> List[str]:
    """Short human-readable labels for a field's access side-effects and
    special behaviours (clear-on-read, single-pulse, counter, ...).

    Hardware-access properties (hw=, hwset/hwclr, we/wel) are intentionally
    omitted since they are already implied by the Access column.
    """
    labels: List[str] = []

    onread = field.get_property("onread")
    if onread in _ONREAD_LABELS:
        labels.append(_ONREAD_LABELS[onread])

    onwrite = field.get_property("onwrite")
    if onwrite in _ONWRITE_LABELS:
        labels.append(_ONWRITE_LABELS[onwrite])

    if field.get_property("singlepulse"):
        labels.append("Self-clearing (single pulse)")
    if field.get_property("counter"):
        labels.append("Counter")
    if field.get_property("intr"):
        labels.append("Interrupt")
    if field.get_property("stickybit"):
        labels.append("Sticky (per-bit)")
    elif field.get_property("sticky"):
        labels.append("Sticky")

    return labels


def field_notes(field: FieldNode, enabled: bool = True) -> str:
    """Annotations formatted as a description suffix, e.g. `` (Clear on read)``.

    Returns an empty string when disabled or when the field has no relevant
    properties. Kept as a single expression so templates can append it inline
    without disturbing table-row newlines.
    """
    if not enabled:
        return ""
    return "".join(f" ({label})" for label in field_annotations(field))


def access_str(field: FieldNode) -> str:
    """Software access string: rw / ro / wo / -- (na)."""
    r = field.is_sw_readable
    w = field.is_sw_writable
    if r and w:
        return "rw"
    if r:
        return "ro"
    if w:
        return "wo"
    return "--"


def reg_reset(reg: RegNode) -> Optional[int]:
    """Combined reset value of a register (OR of field resets), or None.

    Fields without a defined reset contribute 0. Returns ``None`` only when no
    field in the register defines a reset value at all.
    """
    value = 0
    any_reset = False
    for field in reg.fields():
        rst = field.get_property("reset")
        if rst is not None:
            any_reset = True
            value |= (int(rst) & ((1 << field.width) - 1)) << field.lsb
    return value if any_reset else None


def format_offset(node: Node, absolute: bool = False) -> str:
    """Human-readable offset for a (possibly array) node.

    Scalar  -> ``0x0004``
    1-D arr -> ``0x1000 + N*0x200`` (with range shown separately by the caller)
    N-D arr -> ``0x1000 + (i0*A1 + i1)*0x200`` style row-major formula

    When ``absolute`` is true the base is the node's absolute address rather
    than its offset relative to the immediate parent.
    """
    base = node.raw_absolute_address if absolute else node.raw_address_offset
    if not (getattr(node, "is_array", False) and node.array_dimensions):
        return _hex(base)

    dims = node.array_dimensions
    stride = node.array_stride
    idx_names = _index_names(len(dims))

    if len(dims) == 1:
        term = f"{idx_names[0]}*{_hex(stride)}"
    else:
        # Row-major flattened index: (((i0*d1) + i1)*d2 + i2) ...
        flat = idx_names[0]
        for d, name in zip(dims[1:], idx_names[1:]):
            flat = f"({flat})*{d} + {name}"
        term = f"({flat})*{_hex(stride)}"
    return f"{_hex(base)} + {term}"


def index_ranges(node: Node) -> str:
    """Return e.g. ``N = 0..11`` or ``i0 = 0..1, i1 = 0..3`` for an array."""
    dims = node.array_dimensions or []
    names = _index_names(len(dims))
    return ", ".join(f"{n} = 0..{d - 1}" for n, d in zip(names, dims))


def _index_names(n: int) -> List[str]:
    if n == 1:
        return ["N"]
    return [f"i{i}" for i in range(n)]
