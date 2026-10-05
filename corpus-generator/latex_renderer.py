"""Render a generated thesis specification into LaTeX."""

from __future__ import annotations

import random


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


def make_paragraph(item: dict) -> str:
    rng = random.Random(item["seed"])
    sentences: list[str] = []
    for _ in range(rng.randint(3, 7)):
        words = [rng.choice(LOREM_WORDS) for _ in range(rng.randint(8, 18))]
        words[0] = words[0].capitalize()
        sentences.append(" ".join(words) + ".")
    paragraph = " ".join(sentences)
    if item.get("citation"):
        paragraph += (
            " Esta fuente sintética se incluye como "
            "ejemplo~\\cite{referencia-sintetica}."
        )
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

    row_ending = " \\\\"
    latex_rows = ["    " + " & ".join(header) + row_ending]
    latex_rows.append(r"    \hline")
    latex_rows.extend("    " + " & ".join(row) + row_ending for row in rows)

    return "\n".join(
        (
            r"\begin{table}[htbp]",
            r"  \centering",
            r"  \small",
            r"  \setlength{\tabcolsep}{4pt}",
            r"  \setlength{\belowcaptionskip}{0.75em}",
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


def render_foreign_abstract(spec: dict) -> str:
    if not spec["structure"]["presentation"]["foreign_abstract"]:
        return ""
    return "\n".join(
        (
            r"\chapter*{Abstract}",
            r"\phantomsection",
            r"\addcontentsline{toc}{section}{Abstract}",
            "",
            "This reproducible synthetic thesis is intended exclusively for ",
            "testing the structure and formatting of academic PDF documents.",
        )
    )


def render_list_of_tables(spec: dict) -> str:
    if not spec["structure"]["presentation"]["list_of_tables"]:
        return ""
    return "\n".join(
        (
            r"\clearpage",
            r"\phantomsection",
            r"\renewcommand{\listtablename}{Lista de Tablas}",
            r"\listoftables",
            r"\addcontentsline{toc}{section}{Lista de Tablas}",
        )
    )


def render_list_of_figures(spec: dict) -> str:
    if not spec["structure"]["presentation"]["list_of_figures"]:
        return ""
    return "\n".join(
        (
            r"\clearpage",
            r"\phantomsection",
            r"\renewcommand{\listfigurename}{Lista de Ilustraciones y Figuras}",
            r"\listoffigures",
            r"\addcontentsline{toc}{section}{Lista de Ilustraciones y Figuras}",
        )
    )


def render_appendices(spec: dict) -> str:
    if not spec["structure"]["final"]["appendices"]:
        return ""
    return "\n".join(
        (
            r"\clearpage",
            r"\normalsize",
            r"\appendix",
            r"\chapter{Material complementario}",
            "",
            "Este apéndice contiene material sintético complementario y ",
            "demuestra la estructura opcional de anexos de la tesis.",
        )
    )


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
        "@@FOREIGN_ABSTRACT@@": render_foreign_abstract(spec),
        "@@LIST_OF_TABLES@@": render_list_of_tables(spec),
        "@@LIST_OF_FIGURES@@": render_list_of_figures(spec),
        "@@BODY@@": render_body(spec),
        "@@APPENDICES@@": render_appendices(spec),
    }
    rendered = template
    for marker, value in replacements.items():
        if rendered.count(marker) != 1:
            raise ValueError(f"Template must contain marker {marker} exactly once")
        rendered = rendered.replace(marker, value)
    if "@@" in rendered:
        raise ValueError("Unresolved template marker remains in generated LaTeX")
    return rendered
