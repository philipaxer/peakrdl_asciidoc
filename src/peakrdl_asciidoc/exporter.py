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

import re
from importlib.metadata import PackageNotFoundError, version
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

try:
    _VERSION = version("peakrdl-asciidoc")
except PackageNotFoundError:  # pragma: no cover - only when running from source
    _VERSION = "unknown"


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
        self.jj_env.globals["anchor_id"] = anchor_id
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
        show_title: bool = True,
        toc: bool = True,
        heading_offset: int = 0,
        ifdef_property: Optional[str] = None,
        anchor_prefix: str = "",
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
        show_title:
            When ``True`` (default), emit a title heading for the whole
            document. When ``False``, the title is omitted and every content
            heading moves up one level (what would have been ``==`` becomes
            ``=``), so the top-level blocks become the highest headings. No TOC
            is emitted in this mode.
        toc:
            When ``True`` (default), emit ``:toc:`` / ``:toclevels:`` header
            attributes. These are AsciiDoc document-header attributes, so they
            are only emitted when a level-0 title is present, i.e. when
            ``show_title`` is true and ``heading_offset == 0``.
        heading_offset:
            Non-negative integer added to every generated heading level,
            including the title. With ``heading_offset == 0`` the title is a
            level-0 document title (``= Title``) and a TOC may be emitted. With
            ``heading_offset >= 1`` the title becomes a regular section heading
            (``== Title``, ``=== Title``, ...) and no TOC is emitted, so the
            output can be ``include::``-ed below an existing section. For
            example ``heading_offset=2`` with title "Registers" produces a
            ``=== Registers`` section that nests under a parent ``== ...``.
            Equivalent to AsciiDoc's ``include::file.adoc[leveloffset=+N]``.
        ifdef_property:
            Name of a user-defined SystemRDL property of type ``string``. A
            block, register or field that assigns it is wrapped in
            ``ifdef::<value>[]`` ... ``endif::<value>[]``, so the including
            document decides with an attribute whether that part is rendered.
            The value is an AsciiDoc attribute name, or several joined by
            ``,`` (any) or ``+`` (all). ``None`` (default) emits no
            conditionals.
        anchor_prefix:
            Text put in front of every register anchor and every
            cross-reference to one. It may hold an AsciiDoc attribute
            reference such as ``{inst}-``, which keeps the anchors unique when
            the output is included more than once in one document.
        template:
            Name of the top-level template to render.
        """
        if isinstance(node, RootNode):
            node = node.top

        if layout not in ("sections", "flat"):
            raise ValueError("layout must be 'sections' or 'flat'")

        if heading_offset < 0:
            raise ValueError("heading_offset must be >= 0")

        if title is None:
            title = node.get_property("name") or node.inst_name

        # An unknown name would read as "never assigned" on every node and
        # silently emit no conditional at all.
        if ifdef_property and (
            ifdef_property not in node.env.property_rules.user_properties
        ):
            raise ValueError(
                f"property '{ifdef_property}' is not defined in the SystemRDL source"
            )

        # In the flat layout a block has no section of its own to wrap, so
        # each register also carries the conditions of the blocks around it.
        inherit = layout == "flat"

        def conds(n: Node) -> List[str]:
            return ifdef_conditions(
                n, ifdef_property, inherit=inherit and isinstance(n, RegNode)
            )

        tmpl = self.jj_env.get_template(template)
        context = {
            "top": node,
            "generator_version": _VERSION,
            "title": title,
            "layout": layout,
            "summary": summary,
            "field_props": field_props,
            "show_title": show_title,
            # TOC attributes only belong under a level-0 document title.
            "show_toc": toc and heading_offset == 0 and show_title,
            # Helpers for template traversal
            "child_blocks": child_blocks,
            "child_registers": child_registers,
            "all_registers": all_registers,
            "node_name": node_name,
            "display_name": display_name,
            # When the title is hidden, promote every content heading one level
            # (heading(1) renders as the old heading(0), etc.).
            "heading": lambda depth: heading(
                depth + heading_offset - (0 if show_title else 1)
            ),
            "get_desc": get_desc,
            "anchor_id": lambda n: anchor_prefix + anchor_id(n),
            "ifdef_open": lambda n: "".join(f"ifdef::{c}[]\n" for c in conds(n)),
            "ifdef_close": lambda n: "".join(
                f"endif::{c}[]\n" for c in reversed(conds(n))
            ),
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


_ANCHOR_RE = re.compile(r"[^A-Za-z0-9]+")


def anchor_id(node: Node) -> str:
    """A valid, stable AsciiDoc anchor ID for a node, derived from its
    hierarchical (array-safe) path, e.g. ``reg_arraydev_channel_12_cfg``."""
    slug = _ANCHOR_RE.sub("_", hier_name(node)).strip("_").lower()
    return "reg_" + slug


_IFDEF_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]*([,+][A-Za-z0-9_][A-Za-z0-9_-]*)*")


def ifdef_conditions(
    node: Node, prop: Optional[str], inherit: bool = False
) -> List[str]:
    """Conditions under which ``node`` is rendered, outermost first.

    Each is the value ``node`` (or, with ``inherit``, a block that contains
    it) assigns to the user-defined property ``prop``: an AsciiDoc attribute
    name, or several joined by ``,`` or ``+``.
    """
    if not prop:
        return []
    chain: List[Node] = []
    n: Optional[Node] = node
    while n is not None and not isinstance(n, RootNode):
        chain.append(n)
        n = n.parent if inherit else None

    result: List[str] = []
    for n in reversed(chain):
        value = n.get_property(prop, default=None)
        if value is None:
            continue
        if not isinstance(value, str) or not _IFDEF_RE.fullmatch(value):
            raise ValueError(
                f"{hier_name(n)}: {prop} = {value!r} is not an AsciiDoc "
                "attribute name (several may be joined by ',' or '+')"
            )
        result.append(value)
    return result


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
        labels.append("Self-clearing")
    if field.get_property("counter"):
        labels.append("Counter")
    if field.get_property("intr"):
        labels.append("Interrupt")
    if field.get_property("stickybit"):
        labels.append("Sticky")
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
        return "RW"
    if r:
        return "RO"
    if w:
        return "WO"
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
