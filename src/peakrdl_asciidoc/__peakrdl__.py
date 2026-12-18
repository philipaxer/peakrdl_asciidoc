"""PeakRDL exporter subcommand descriptor for the AsciiDoc exporter."""

from typing import TYPE_CHECKING

from peakrdl.plugins.exporter import ExporterSubcommandPlugin

from .exporter import AsciiDocExporter

if TYPE_CHECKING:
    import argparse

    from systemrdl.node import AddrmapNode


class AsciiDocExporterDescriptor(ExporterSubcommandPlugin):
    short_desc = "Generate AsciiDoc register documentation"
    long_desc = (
        "Walk the elaborated SystemRDL model and render an AsciiDoc document "
        "describing every register and field. Repeated (array) instances are "
        "documented once, with an address-offset formula. Blocks can each get "
        "their own section, and an optional per-block register summary table "
        "is emitted up front."
    )

    def add_exporter_arguments(self, arg_group: "argparse._ActionsContainer") -> None:
        arg_group.add_argument(
            "--layout",
            choices=["sections", "flat"],
            default="sections",
            help=(
                "Document layout. 'sections' gives each block its own heading "
                "(default); 'flat' emits one continuous stream of register "
                "tables with a single global summary."
            ),
        )
        arg_group.add_argument(
            "--title",
            default=None,
            help="Document title (defaults to the top-level component name).",
        )

        summary = arg_group.add_mutually_exclusive_group()
        summary.add_argument(
            "--summary",
            dest="summary",
            action="store_true",
            default=True,
            help="Emit register-summary tables (default).",
        )
        summary.add_argument(
            "--no-summary",
            dest="summary",
            action="store_false",
            help="Do not emit register-summary tables.",
        )

        arg_group.add_argument(
            "--no-title",
            dest="show_title",
            action="store_false",
            default=True,
            help=(
                "Do not emit a title heading. Every content heading moves up "
                "one level (top-level blocks become the highest headings) and "
                "no TOC is emitted."
            ),
        )

        arg_group.add_argument(
            "--no-toc",
            dest="toc",
            action="store_false",
            default=True,
            help=(
                "Do not emit the :toc: document-header attributes. (A TOC is "
                "only emitted for a standalone document, i.e. --heading-offset "
                "0.)"
            ),
        )

        arg_group.add_argument(
            "--heading-offset",
            type=int,
            default=0,
            metavar="N",
            help=(
                "Add N to every generated heading level, including the title, "
                "so the output can be include::-ed below an existing section. "
                "At 0 the title is a level-0 document title with an optional "
                "TOC; at >=1 the title becomes a section heading (no TOC). "
                "E.g. --title Registers --heading-offset 2 emits a "
                "'=== Registers' section."
            ),
        )

        arg_group.add_argument(
            "--field-props",
            dest="field_props",
            action="store_true",
            default=False,
            help=(
                "Append short notes to field descriptions for access "
                "side-effects, e.g. (Clear on read), (Counter). Off by default."
            ),
        )

        arg_group.add_argument(
            "--ifdef-property",
            default=None,
            metavar="NAME",
            help=(
                "Name of a user-defined string property. A block, register or "
                "field that assigns it is wrapped in ifdef::<value>[] ... "
                "endif::<value>[], so the including document selects with an "
                "attribute whether that part is rendered."
            ),
        )

        arg_group.add_argument(
            "--anchor-prefix",
            default="",
            metavar="TEXT",
            help=(
                "Put TEXT in front of every register anchor and every "
                "cross-reference to one. It may hold an attribute reference, "
                "e.g. '{inst}-', to keep anchors unique when the output is "
                "included more than once in one document."
            ),
        )

        arg_group.add_argument(
            "--template-dir",
            default=None,
            help=(
                "Directory containing custom templates that override the "
                "built-in ones (e.g. a modified top.adoc.jinja)."
            ),
        )

    def do_export(self, top_node: "AddrmapNode", options: "argparse.Namespace") -> None:
        exporter = AsciiDocExporter(user_template_dir=options.template_dir)
        exporter.export(
            top_node,
            options.output,
            title=options.title,
            layout=options.layout,
            summary=options.summary,
            field_props=options.field_props,
            show_title=options.show_title,
            toc=options.toc,
            heading_offset=options.heading_offset,
            ifdef_property=options.ifdef_property,
            anchor_prefix=options.anchor_prefix,
        )
