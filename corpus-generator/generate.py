#!/usr/bin/env python3
"""Generate a reproducible corpus of synthetic LaTeX theses."""

from __future__ import annotations

import argparse
import binascii
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess
import sys
import zlib

from ground_truth import (
    SCHEMA_VERSION as GROUND_TRUTH_SCHEMA_VERSION,
    row_from_metadata,
    write_csv as write_ground_truth_csv,
    write_details as write_ground_truth_details,
)
from mutations import (
    MUTATION_IDS,
    apply_mutation,
    labels_for,
    make_valid_layout,
    select_mutation,
)


GENERATOR_VERSION = 2
MUTATION_CATALOG_VERSION = 1
PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_TEMPLATE = PROJECT_ROOT / "synthetic_template" / "thesis_template.tex"
DEFAULT_RULES = PROJECT_ROOT / "rules.json"

LOREM_WORDS = (
    "lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod "
    "tempor incididunt ut labore et dolore magna aliqua enim ad minim veniam "
    "quis nostrud exercitation ullamco laboris nisi aliquip ex ea commodo "
    "consequat duis aute irure reprehenderit voluptate velit esse cillum "
    "fugiat nulla pariatur excepteur sint occaecat cupidatat non proident "
    "sunt culpa qui officia deserunt mollit anim id est laborum integer "
    "facilisis posuere sapien vitae lectus malesuada feugiat suspendisse "
    "potenti curabitur vehicula tellus pharetra bibendum mauris faucibus "
    "convallis neque elementum placerat pellentesque habitant tristique"
).split()

CHAPTER_TOPICS = (
    "Introducción sintética",
    "Fundamentos de ejemplo",
    "Método simulado",
    "Desarrollo experimental",
    "Resultados ficticios",
    "Discusión ilustrativa",
    "Conclusiones sintéticas",
    "Trabajo complementario",
)

SECTION_TOPICS = (
    "Contexto",
    "Objetivos",
    "Conceptos principales",
    "Procedimiento",
    "Datos de ejemplo",
    "Análisis ilustrativo",
    "Observaciones",
    "Síntesis",
)


def stable_seed(*parts: object) -> int:
    """Return a stable unsigned 64-bit seed for the supplied values."""
    material = ":".join(str(part) for part in parts).encode("utf-8")
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big")


def local_seed(global_seed: int, corpus_index: int) -> int:
    return stable_seed("thesis", global_seed, corpus_index)


def load_rules(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def distributed_slots(
    count: int, section_slots: list[tuple[int, int]], rng: random.Random
) -> list[tuple[int, int]]:
    """Spread assets across sections before reusing a section."""
    result: list[tuple[int, int]] = []
    while len(result) < count:
        cycle = section_slots.copy()
        rng.shuffle(cycle)
        result.extend(cycle[: count - len(result)])
    return result


def generate_spec(
    args: argparse.Namespace, corpus_index: int, rules: dict | None = None
) -> dict:
    if rules is None:
        rules = load_rules(DEFAULT_RULES)

    thesis_seed = local_seed(args.seed, corpus_index)
    content_seed = stable_seed(thesis_seed, "content")
    mutation_seed = stable_seed(thesis_seed, "mutation")
    structure_rng = random.Random(stable_seed(content_seed, "structure"))

    chapter_count = structure_rng.randint(args.min_chapters, args.max_chapters)
    chapters: list[dict] = []
    section_slots: list[tuple[int, int]] = []

    for chapter_number in range(1, chapter_count + 1):
        section_count = structure_rng.randint(
            args.min_sections, args.max_sections
        )
        chapter = {
            "number": chapter_number,
            "title": CHAPTER_TOPICS[(chapter_number - 1) % len(CHAPTER_TOPICS)],
            "sections": [],
        }
        for section_number in range(1, section_count + 1):
            paragraph_count = structure_rng.randint(
                args.min_paragraphs, args.max_paragraphs
            )
            paragraph_items = [
                {
                    "type": "paragraph",
                    "number": paragraph_number,
                    "seed": stable_seed(
                        content_seed,
                        "paragraph",
                        chapter_number,
                        section_number,
                        paragraph_number,
                    ),
                    "citation": (
                        chapter_number == 1
                        and section_number == 1
                        and paragraph_number == 1
                    ),
                }
                for paragraph_number in range(1, paragraph_count + 1)
            ]
            chapter["sections"].append(
                {
                    "number": section_number,
                    "title": SECTION_TOPICS[
                        (chapter_number + section_number - 2)
                        % len(SECTION_TOPICS)
                    ],
                    "paragraphs": paragraph_count,
                    "items": paragraph_items,
                }
            )
            section_slots.append((chapter_number, section_number))
        chapters.append(chapter)

    figure_count = structure_rng.randint(args.min_figures, args.max_figures)
    table_count = structure_rng.randint(args.min_tables, args.max_tables)

    placement_rng = random.Random(stable_seed(content_seed, "placement"))
    figure_slots = distributed_slots(figure_count, section_slots, placement_rng)
    table_slots = distributed_slots(table_count, section_slots, placement_rng)

    figures: list[dict] = []
    for number, (chapter_number, section_number) in enumerate(figure_slots, 1):
        figure = {
            "id": f"figure_{number:03d}",
            "seed": stable_seed(content_seed, "figure", number),
            "file": f"figures/figure_{number:03d}.png",
            "caption": f"Figura sintética de ejemplo {number}",
            "label": f"fig:synthetic-{number:03d}",
            "chapter": chapter_number,
            "section": section_number,
            "width_fraction": round(placement_rng.uniform(0.58, 0.82), 2),
        }
        figures.append(figure)
        chapters[chapter_number - 1]["sections"][section_number - 1][
            "items"
        ].append({"type": "figure", "id": figure["id"]})

    tables: list[dict] = []
    for number, (chapter_number, section_number) in enumerate(table_slots, 1):
        table_rng = random.Random(stable_seed(content_seed, "table", number))
        table = {
            "id": f"table_{number:03d}",
            "seed": stable_seed(content_seed, "table", number),
            "caption": f"Datos sintéticos del cuadro {number}",
            "label": f"tab:synthetic-{number:03d}",
            "chapter": chapter_number,
            "section": section_number,
            "rows": table_rng.randint(3, 7),
            "columns": table_rng.randint(3, 5),
        }
        tables.append(table)
        chapters[chapter_number - 1]["sections"][section_number - 1][
            "items"
        ].append({"type": "table", "id": table["id"]})

    for chapter in chapters:
        for section in chapter["sections"]:
            order_rng = random.Random(
                stable_seed(
                    content_seed,
                    "order",
                    chapter["number"],
                    section["number"],
                )
            )
            order_rng.shuffle(section["items"])

    base_layout = make_valid_layout(rules)
    mutation_id = select_mutation(
        args.profile,
        args.valid_ratio,
        args.mutation_id,
        mutation_seed,
    )
    layout, mutations = apply_mutation(base_layout, mutation_id)

    thesis_id = f"thesis_{corpus_index:04d}"
    return {
        "generator_version": GENERATOR_VERSION,
        "id": thesis_id,
        "corpus_index": corpus_index,
        "seed": thesis_seed,
        "content_seed": content_seed,
        "mutation_seed": mutation_seed,
        "title": f"Tesis sintética reproducible {corpus_index:04d}",
        "author": f"Autor Sintético {corpus_index:04d}",
        "year": args.year,
        "chapter_count": chapter_count,
        "sections_per_chapter": [
            len(chapter["sections"]) for chapter in chapters
        ],
        "paragraphs_per_section": [
            [section["paragraphs"] for section in chapter["sections"]]
            for chapter in chapters
        ],
        "figure_count": figure_count,
        "table_count": table_count,
        "chapters": chapters,
        "figures": figures,
        "tables": tables,
        "layout": layout,
        "mutations": mutations,
        "labels": labels_for(mutations),
        "compile": {"status": "pending", "engine": "latexmk"},
    }


def make_paragraph(item: dict) -> str:
    rng = random.Random(item["seed"])
    sentences: list[str] = []
    for _ in range(rng.randint(3, 7)):
        words = [rng.choice(LOREM_WORDS) for _ in range(rng.randint(8, 18))]
        words[0] = words[0].capitalize()
        sentences.append(" ".join(words) + ".")
    paragraph = " ".join(sentences)
    if item.get("citation"):
        paragraph += " Esta fuente sintética se incluye como ejemplo~\\cite{referencia-sintetica}."
    return paragraph


def render_figure(figure: dict) -> str:
    return "\n".join(
        (
            r"\begin{figure}[htbp]",
            r"  \centering",
            f"  \\includegraphics[width={figure['width_fraction']}\\textwidth]"
            f"{{{figure['file']}}}",
            f"  \\caption{{{figure['caption']}}}",
            f"  \\label{{{figure['label']}}}",
            r"\end{figure}",
        )
    )


def render_table(table: dict) -> str:
    rng = random.Random(table["seed"])
    columns = table["columns"]
    header = ["Elemento"] + [f"Campo {column}" for column in range(2, columns + 1)]
    rows: list[list[str]] = []
    text_values = ("alfa", "beta", "gamma", "delta", "epsilon", "zeta")
    for row_number in range(1, table["rows"] + 1):
        row = [f"Caso {row_number}"]
        for _ in range(columns - 1):
            if rng.random() < 0.65:
                row.append(str(rng.randint(1, 999)))
            else:
                row.append(rng.choice(text_values))
        rows.append(row)

    latex_rows = ["    " + " & ".join(header) + r" \\"]
    latex_rows.append(r"    \hline")
    latex_rows.extend("    " + " & ".join(row) + r" \\" for row in rows)

    return "\n".join(
        (
            r"\begin{table}[htbp]",
            r"  \centering",
            r"  \small",
            r"  \setlength{\tabcolsep}{4pt}",
            f"  \\caption{{{table['caption']}}}",
            f"  \\label{{{table['label']}}}",
            f"  \\begin{{tabular}}{{l{'c' * (columns - 1)}}}",
            r"    \hline",
            *latex_rows,
            r"    \hline",
            r"  \end{tabular}",
            r"\end{table}",
        )
    )


def render_body(spec: dict) -> str:
    figures = {figure["id"]: figure for figure in spec["figures"]}
    tables = {table["id"]: table for table in spec["tables"]}
    blocks: list[str] = []

    for chapter in spec["chapters"]:
        blocks.append(f"\\chapter{{{chapter['title']}}}")
        for section in chapter["sections"]:
            blocks.append(f"\\section{{{section['title']}}}")
            for item in section["items"]:
                if item["type"] == "paragraph":
                    blocks.append(make_paragraph(item))
                elif item["type"] == "figure":
                    blocks.append(render_figure(figures[item["id"]]))
                elif item["type"] == "table":
                    blocks.append(render_table(tables[item["id"]]))
                else:
                    raise ValueError(f"Unknown content item: {item['type']}")

    return "\n\n".join(blocks)


def latex_escape(value: object) -> str:
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(character, character) for character in str(value))


def cm(value: object) -> str:
    return format(float(value), "g")


def latex_numbering_style(style: str) -> str:
    styles = {"lower_roman": "roman", "arabic": "arabic"}
    try:
        return styles[style]
    except KeyError as error:
        raise ValueError(f"Unsupported page-numbering style: {style}") from error


def render_main_page_number_placement(numbering: dict) -> str:
    position = numbering["main_position"]
    top = cm(numbering["main_top_distance_cm"])
    side = cm(numbering["main_right_distance_cm"])
    if position == "top_right":
        x_coordinate = rf"\dimexpr\paperwidth-{side}cm\relax"
        alignment = "r"
    elif position == "top_left":
        x_coordinate = f"{side}cm"
        alignment = "l"
    else:
        raise ValueError(f"Unsupported main page-number position: {position}")

    return "\n".join(
        (
            r"  \AtPageLowerLeft{%",
            r"    \put(",
            rf"      \LenToUnit{{{x_coordinate}}},",
            rf"      \LenToUnit{{\dimexpr\paperheight-{top}cm\relax}}",
            rf"    ){{\makebox[0pt][{alignment}]{{\normalfont\normalsize\thepage}}}}%",
            r"  }%",
        )
    )


def render_thesis(template: str, spec: dict) -> str:
    margins = spec["layout"]["margins"]
    numbering = spec["layout"]["numbering"]
    replacements = {
        "@@TITLE@@": latex_escape(spec["title"]),
        "@@AUTHOR@@": latex_escape(spec["author"]),
        "@@THESIS_ID@@": latex_escape(spec["id"]),
        "@@YEAR@@": latex_escape(spec["year"]),
        "@@MARGIN_INNER_CM@@": cm(margins["inner_cm"]),
        "@@MARGIN_OUTER_CM@@": cm(margins["outer_cm"]),
        "@@MARGIN_TOP_CM@@": cm(margins["top_cm"]),
        "@@MARGIN_BOTTOM_CM@@": cm(margins["bottom_cm"]),
        "@@TITLE_PAGE_VISIBILITY@@": (
            r"\syntheticshowtitlepagetrue"
            if numbering["title_visible"]
            else r"\syntheticshowtitlepagefalse"
        ),
        "@@PRELIMINARY_BOTTOM_DISTANCE_CM@@": cm(
            numbering["preliminary_bottom_distance_cm"]
        ),
        "@@MAIN_PAGE_NUMBER_PLACEMENT@@": render_main_page_number_placement(
            numbering
        ),
        "@@PRELIMINARY_NUMBERING_STYLE@@": latex_numbering_style(
            numbering["preliminary_style"]
        ),
        "@@MAIN_NUMBERING_STYLE@@": latex_numbering_style(
            numbering["main_style"]
        ),
        "@@MAIN_FIRST_NUMBER@@": str(numbering["main_first_number"]),
        "@@BODY@@": render_body(spec),
    }
    rendered = template
    for marker, value in replacements.items():
        if rendered.count(marker) != 1:
            raise ValueError(f"Template must contain marker {marker} exactly once")
        rendered = rendered.replace(marker, value)
    if "@@" in rendered:
        raise ValueError("Unresolved template marker remains in generated LaTeX")
    return rendered


def png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    checksum = binascii.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", checksum)


def write_synthetic_png(
    path: Path, seed: int, width: int = 640, height: int = 360
) -> None:
    """Write a deterministic RGB PNG using only the Python standard library."""
    rng = random.Random(seed)
    pixels = bytearray([248, 248, 248]) * (width * height)

    def set_pixel(x: int, y: int, color: tuple[int, int, int]) -> None:
        if 0 <= x < width and 0 <= y < height:
            offset = (y * width + x) * 3
            pixels[offset : offset + 3] = bytes(color)

    def rectangle(
        x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int]
    ) -> None:
        for y in range(max(0, y0), min(height, y1)):
            start = (y * width + max(0, x0)) * 3
            end = (y * width + min(width, x1)) * 3
            pixels[start:end] = bytes(color) * ((end - start) // 3)

    def line(
        x0: int,
        y0: int,
        x1: int,
        y1: int,
        color: tuple[int, int, int],
        thickness: int = 3,
    ) -> None:
        dx = abs(x1 - x0)
        sx = 1 if x0 < x1 else -1
        dy = -abs(y1 - y0)
        sy = 1 if y0 < y1 else -1
        error = dx + dy
        while True:
            for ox in range(-thickness // 2, thickness // 2 + 1):
                for oy in range(-thickness // 2, thickness // 2 + 1):
                    set_pixel(x0 + ox, y0 + oy, color)
            if x0 == x1 and y0 == y1:
                break
            doubled = 2 * error
            if doubled >= dy:
                error += dy
                x0 += sx
            if doubled <= dx:
                error += dx
                y0 += sy

    palette = (
        (45, 106, 166),
        (76, 145, 65),
        (210, 118, 39),
        (143, 88, 165),
        (190, 60, 67),
    )
    rectangle(55, 35, 58, height - 45, (70, 70, 70))
    rectangle(55, height - 48, width - 35, height - 45, (70, 70, 70))

    points: list[tuple[int, int]] = []
    for point_index in range(8):
        x = 75 + point_index * 70
        y = rng.randint(65, height - 75)
        points.append((x, y))
        color = rng.choice(palette)
        rectangle(x - 6, y - 6, x + 7, y + 7, color)
    plot_color = rng.choice(palette)
    for first, second in zip(points, points[1:]):
        line(*first, *second, plot_color)

    raw_rows = bytearray()
    row_size = width * 3
    for y in range(height):
        raw_rows.append(0)
        start = y * row_size
        raw_rows.extend(pixels[start : start + row_size])

    png = bytearray(b"\x89PNG\r\n\x1a\n")
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png.extend(png_chunk(b"IHDR", header))
    png.extend(png_chunk(b"IDAT", zlib.compress(bytes(raw_rows), 9)))
    png.extend(png_chunk(b"IEND", b""))
    path.write_bytes(png)


def write_json(path: Path, data: dict) -> None:
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def compile_thesis(document_dir: Path) -> tuple[bool, str]:
    build_dir = document_dir / ".build"
    build_dir.mkdir(exist_ok=True)
    environment = os.environ.copy()
    environment.update(
        {
            "FORCE_SOURCE_DATE": "1",
            "SOURCE_DATE_EPOCH": "946684800",
            "TZ": "UTC",
        }
    )
    command = [
        "latexmk",
        "-pdf",
        "-interaction=nonstopmode",
        "-halt-on-error",
        "-file-line-error",
        f"-outdir={build_dir}",
        "thesis.tex",
    ]
    completed = subprocess.run(
        command,
        cwd=document_dir,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    log = completed.stdout
    (document_dir / "compile.log").write_text(log, encoding="utf-8")
    built_pdf = build_dir / "thesis.pdf"
    if completed.returncode == 0 and built_pdf.exists():
        shutil.copyfile(built_pdf, document_dir / "thesis.pdf")
        shutil.rmtree(build_dir)
        return True, log
    return False, log


def summary_from_metadata(metadata: dict) -> dict:
    return {
        "id": metadata["id"],
        "corpus_index": metadata["corpus_index"],
        "seed": metadata["seed"],
        "chapters": metadata["chapter_count"],
        "sections_per_chapter": metadata["sections_per_chapter"],
        "paragraphs_per_section": metadata["paragraphs_per_section"],
        "figures": metadata["figure_count"],
        "tables": metadata["table_count"],
        "labels": metadata["labels"],
        "mutation_ids": [item["id"] for item in metadata["mutations"]],
        "compile_status": metadata["compile"]["status"],
        "metadata_file": f"{metadata['id']}/metadata.json",
    }


def validate_args(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    if args.count < 1:
        parser.error("--count must be at least 1")
    if args.start_index < 1:
        parser.error("--start-index must be at least 1")
    ranges = (
        ("chapters", args.min_chapters, args.max_chapters, 1),
        ("sections", args.min_sections, args.max_sections, 1),
        ("paragraphs", args.min_paragraphs, args.max_paragraphs, 1),
        ("figures", args.min_figures, args.max_figures, 0),
        ("tables", args.min_tables, args.max_tables, 0),
    )
    for name, minimum, maximum, lower_bound in ranges:
        if minimum < lower_bound or maximum < minimum:
            parser.error(
                f"invalid {name} range: expected {lower_bound} <= min <= max"
            )
    if not args.template.is_file():
        parser.error(f"template not found: {args.template}")
    if not args.rules.is_file():
        parser.error(f"rules snapshot not found: {args.rules}")
    if not 0.0 <= args.valid_ratio <= 1.0:
        parser.error("--valid-ratio must be between 0 and 1")
    if shutil.which("latexmk") is None:
        parser.error("latexmk is required but was not found on PATH")


def prepare_output_directory(output_dir: Path, overwrite: bool) -> None:
    if output_dir.exists() and any(output_dir.iterdir()):
        if not overwrite:
            raise RuntimeError(
                f"output directory is not empty: {output_dir} "
                "(use --overwrite to replace it)"
            )
        resolved = output_dir.resolve()
        protected = {Path("/").resolve(), Path.cwd().resolve(), Path.home().resolve()}
        if resolved in protected:
            raise RuntimeError(f"refusing to remove protected directory: {resolved}")
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Generate a reproducible corpus of valid and deliberately mutated "
            "synthetic theses."
        )
    )
    parser.add_argument("--count", type=int, required=True)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--start-index", type=int, default=1)
    parser.add_argument("--year", type=int, default=2026)
    parser.add_argument("--min-chapters", type=int, default=3)
    parser.add_argument("--max-chapters", type=int, default=5)
    parser.add_argument("--min-sections", type=int, default=2)
    parser.add_argument("--max-sections", type=int, default=4)
    parser.add_argument("--min-paragraphs", type=int, default=2)
    parser.add_argument("--max-paragraphs", type=int, default=5)
    parser.add_argument("--min-figures", type=int, default=0)
    parser.add_argument("--max-figures", type=int, default=4)
    parser.add_argument("--min-tables", type=int, default=0)
    parser.add_argument("--max-tables", type=int, default=4)
    parser.add_argument(
        "--output-dir", type=Path, default=PROJECT_ROOT / "output" / "corpus"
    )
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    parser.add_argument("--rules", type=Path, default=DEFAULT_RULES)
    parser.add_argument(
        "--profile",
        choices=("valid", "mixed"),
        default="valid",
        help="valid produces no violations; mixed selects at most one per document",
    )
    parser.add_argument(
        "--valid-ratio",
        type=float,
        default=0.25,
        help="probability of a valid document under the mixed profile",
    )
    parser.add_argument(
        "--mutation-id",
        choices=("none", *MUTATION_IDS),
        help="force one mutation for every document (or force none)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace a non-empty output directory",
    )
    return parser


def generate_corpus(args: argparse.Namespace) -> int:
    prepare_output_directory(args.output_dir, args.overwrite)
    template = args.template.read_text(encoding="utf-8")
    rules = load_rules(args.rules)
    indices = range(args.start_index, args.start_index + args.count)
    ground_truth_path = args.output_dir / "ground_truth.csv"
    ground_truth_details_path = args.output_dir / "ground_truth_details.jsonl"
    ground_truth_rows: list[dict] = []
    document_metadata: list[dict] = []
    manifest = {
        "generator_version": GENERATOR_VERSION,
        "mutation_catalog_version": MUTATION_CATALOG_VERSION,
        "ground_truth_schema_version": GROUND_TRUTH_SCHEMA_VERSION,
        "status": "running",
        "seed": args.seed,
        "seed_derivation": (
            "first 8 bytes of SHA-256('thesis:<global_seed>:<corpus_index>'), "
            "interpreted as an unsigned big-endian integer"
        ),
        "count": args.count,
        "start_index": args.start_index,
        "parameters": {
            "chapters": [args.min_chapters, args.max_chapters],
            "sections_per_chapter": [args.min_sections, args.max_sections],
            "paragraphs_per_section": [
                args.min_paragraphs,
                args.max_paragraphs,
            ],
            "figures": [args.min_figures, args.max_figures],
            "tables": [args.min_tables, args.max_tables],
            "year": args.year,
            "profile": args.profile,
            "valid_ratio": args.valid_ratio,
            "forced_mutation": args.mutation_id,
            "max_mutations_per_document": 1,
        },
        "ground_truth": {
            "csv": ground_truth_path.name,
            "details": ground_truth_details_path.name,
            "semantics": "1 = rule violated; 0 = rule not violated",
        },
        "documents": [],
        "failures": [],
    }
    manifest_path = args.output_dir / "manifest.json"
    write_json(manifest_path, manifest)
    write_ground_truth_csv(ground_truth_path, ground_truth_rows)
    write_ground_truth_details(ground_truth_details_path, document_metadata)

    for position, corpus_index in enumerate(indices, 1):
        spec = generate_spec(args, corpus_index, rules)
        document_dir = args.output_dir / spec["id"]
        figures_dir = document_dir / "figures"
        figures_dir.mkdir(parents=True)

        for figure in spec["figures"]:
            write_synthetic_png(document_dir / figure["file"], figure["seed"])

        (document_dir / "thesis.tex").write_text(
            render_thesis(template, spec), encoding="utf-8"
        )
        metadata_path = document_dir / "metadata.json"
        write_json(metadata_path, spec)

        print(f"[{position}/{args.count}] {spec['id']}: compiling...", flush=True)
        success, _ = compile_thesis(document_dir)
        spec["compile"]["status"] = "success" if success else "failed"
        write_json(metadata_path, spec)
        document_metadata.append(spec)
        ground_truth_rows.append(row_from_metadata(spec))
        write_ground_truth_csv(ground_truth_path, ground_truth_rows)
        write_ground_truth_details(ground_truth_details_path, document_metadata)
        manifest["documents"].append(summary_from_metadata(spec))
        if success:
            print(f"[{position}/{args.count}] {spec['id']}: OK", flush=True)
        else:
            manifest["failures"].append(spec["id"])
            print(
                f"[{position}/{args.count}] {spec['id']}: FAILED; "
                f"see {document_dir / 'compile.log'}",
                file=sys.stderr,
                flush=True,
            )
        write_json(manifest_path, manifest)

    manifest["status"] = "success" if not manifest["failures"] else "partial_failure"
    write_json(manifest_path, manifest)
    if manifest["failures"]:
        print(
            "Corpus generation was not fully successful. Failed IDs: "
            + ", ".join(manifest["failures"]),
            file=sys.stderr,
        )
        return 1
    print(f"Corpus generated successfully in {args.output_dir}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.output_dir = args.output_dir.resolve()
    args.template = args.template.resolve()
    args.rules = args.rules.resolve()
    validate_args(args, parser)
    try:
        return generate_corpus(args)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
