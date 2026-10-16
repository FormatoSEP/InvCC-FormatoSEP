"""Render a generated thesis specification into LaTeX."""

from __future__ import annotations

import random

import document_structure as structure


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
    """Generate one deterministic synthetic paragraph and optional citation."""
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
    return "\n".join(
        (
            r"\begin{syntheticparagraph}",
            paragraph,
            r"\end{syntheticparagraph}",
        )
    )


def render_figure(figure: dict) -> str:
    """Render one figure specification as a LaTeX float."""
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
    """Render one deterministic synthetic table as a LaTeX float."""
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


def render_chapter(chapter: dict, figures: dict, tables: dict) -> str:
    """Render a chapter and its ordered section content blocks."""
    blocks = [f"\\chapter{{{chapter['title']}}}"]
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


def render_title_page(spec: dict) -> str:
    """Render the thesis title page from document metadata."""
    title = latex_escape(spec["title"])
    thesis_id = latex_escape(spec["id"])
    author = latex_escape(spec["author"])
    year = latex_escape(spec["year"])
    return "\n".join(
        (
            r"\synthetictitlepagetrue",
            r"\begin{titlepage}",
            r"  \begin{center}",
            r"    \MakeUppercase{\large Universidad de Costa Rica}\\",
            r"    \MakeUppercase{\large Sistema de Estudios de Posgrado}\\",
            "",
            r"    \vspace*{\stretch{0.9}}",
            f"    {{\\LARGE\\textsc{{{title}}}\\par}}",
            "",
            r"    \vspace*{\stretch{0.9}}",
            r"    \parbox{\linewidth}{\centering",
            "      \\large Tesis sometida a la consideración de la Comisión del Programa",
            "      de Estudios de Posgrado en Computación e Informática para optar al grado",
            "      de Maestría Académica. Documento sintético "
            f"\\texttt{{{thesis_id}}}.\\par",
            r"    }",
            "",
            r"    \vspace*{\stretch{0.9}}",
            f"    {{\\Large\\MakeUppercase{{{author}}}\\par}}",
            "",
            r"    \vspace*{\stretch{0.9}}",
            r"    {\large Ciudad Universitaria ``Rodrigo Facio'', Costa Rica\\[1em]",
            f"    {year}\\par}}",
            r"  \end{center}",
            r"\end{titlepage}",
            r"\synthetictitlepagefalse",
            "",
            r"\setcounter{page}{2}",
        )
    )


def render_dedication_acknowledgments() -> str:
    """Render the synthetic dedication and acknowledgments page."""
    return "\n".join(
        (
            r"\chapter*{Dedicatoria y agradecimientos}",
            r"\phantomsection",
            r"\addcontentsline{toc}{section}{Dedicatoria y agradecimientos}",
            "",
            "Dedicatoria breve y genérica seguida de un agradecimiento sintético. Este",
            "contenido no corresponde a ninguna persona ni investigación real.",
        )
    )


def render_approval_page() -> str:
    """Render the approval page and its signature lines."""
    return "\n".join(
        (
            r"\chapter*{Hoja de Aprobación}",
            r"\phantomsection",
            r"\addcontentsline{toc}{section}{Hoja de Aprobación}",
            r"\begin{center}",
            r"  \parbox{0.9\textwidth}{\centering",
            "    Esta tesis fue aceptada por la Comisión del Programa de Estudios de",
            "    Posgrado en Computación e Informática de la Universidad de Costa Rica,",
            "    como requisito parcial para optar al grado de Maestría Académica.\\par",
            r"  }",
            "",
            r"  \vspace{2.2em}",
            r"  \rule{7cm}{0.4pt}\\",
            "  Persona directora de tesis",
            "",
            r"  \vspace{1.7em}",
            r"  \rule{7cm}{0.4pt}\\",
            "  Persona miembro del tribunal",
            "",
            r"  \vspace{1.7em}",
            r"  \rule{7cm}{0.4pt}\\",
            "  Persona miembro del tribunal",
            "",
            r"  \vspace{1.7em}",
            r"  \rule{7cm}{0.4pt}\\",
            "  Persona miembro del tribunal",
            "",
            r"  \vspace{1.7em}",
            r"  \rule{7cm}{0.4pt}\\",
            "  Persona representante del posgrado",
            "",
            r"  \vspace{1.7em}",
            r"  \rule{7cm}{0.4pt}\\",
            "  Persona autora",
            r"\end{center}",
        )
    )


def render_table_of_contents() -> str:
    """Render the automatic table of contents block."""
    return "\n".join(
        (
            r"\clearpage",
            r"\phantomsection",
            r"\renewcommand{\contentsname}{Índice}",
            r"\tableofcontents",
            r"\addcontentsline{toc}{section}{Índice}",
        )
    )


def render_spanish_abstract() -> str:
    """Render the Spanish abstract block."""
    return "\n".join(
        (
            r"\chapter*{Resumen}",
            r"\phantomsection",
            r"\addcontentsline{toc}{section}{Resumen}",
            "",
            "Este documento pertenece a un corpus sintético reproducible. Su contenido no",
            "presenta resultados de una investigación real; únicamente ejercita una",
            "estructura académica válida en formato PDF como ejemplo de un trabajo final de",
            "graduación (TFG), con capítulos, secciones, figuras y tablas.",
        )
    )


def render_foreign_abstract() -> str:
    """Render the foreign-language abstract block."""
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


def render_list_of_tables() -> str:
    """Render the automatic list of tables block."""
    return "\n".join(
        (
            r"\clearpage",
            r"\phantomsection",
            r"\renewcommand{\listtablename}{Lista de Tablas}",
            r"\listoftables",
            r"\addcontentsline{toc}{section}{Lista de Tablas}",
        )
    )


def render_list_of_figures() -> str:
    """Render the automatic list of figures block."""
    return "\n".join(
        (
            r"\clearpage",
            r"\phantomsection",
            r"\renewcommand{\listfigurename}{Lista de Ilustraciones y Figuras}",
            r"\listoffigures",
            r"\addcontentsline{toc}{section}{Lista de Ilustraciones y Figuras}",
        )
    )


def render_list_of_abbreviations() -> str:
    """Render the list of abbreviations used by synthetic content."""
    return "\n".join(
        (
            r"\chapter*{Lista de Abreviaturas}",
            r"\phantomsection",
            r"\addcontentsline{toc}{section}{Lista de Abreviaturas}",
            "",
            r"\begin{tabular}{ll}",
            r"  PDF: & Formato de documento portátil.\\",
            r"  TFG: & Trabajo final de graduación.\\",
            r"\end{tabular}",
        )
    )


def render_presentation_block(block_id: str, spec: dict) -> str:
    """Dispatch one presentation block to its renderer."""
    renderers = {
        structure.TITLE_PAGE: lambda: render_title_page(spec),
        structure.DEDICATION_ACKNOWLEDGMENTS: render_dedication_acknowledgments,
        structure.APPROVAL_PAGE: render_approval_page,
        structure.TABLE_OF_CONTENTS: render_table_of_contents,
        structure.SPANISH_ABSTRACT: render_spanish_abstract,
        structure.FOREIGN_ABSTRACT: render_foreign_abstract,
        structure.LIST_OF_TABLES: render_list_of_tables,
        structure.LIST_OF_FIGURES: render_list_of_figures,
        structure.LIST_OF_ABBREVIATIONS: render_list_of_abbreviations,
    }
    try:
        return renderers[block_id]()
    except KeyError as error:
        raise ValueError(f"Unknown presentation block: {block_id}") from error


def render_presentation(spec: dict) -> str:
    """Render presentation blocks in their specified order."""
    numbering = spec["layout"]["numbering"]
    blocks = [
        "\n".join(
            (
                "% Preliminary page numbering.",
                r"\clearpage",
                r"\syntheticmaincontentfalse",
                "\\pagenumbering"
                f"{{{latex_numbering_style(numbering['preliminary_style'])}}}",
            )
        )
    ]
    blocks.extend(
        render_presentation_block(block_id, spec)
        for block_id in spec["structure"]["presentation"]
    )
    return "\n\n".join(blocks)


def render_body(spec: dict) -> str:
    """Render main-content numbering and chapters in structural order."""
    figures = {figure["id"]: figure for figure in spec["figures"]}
    tables = {table["id"]: table for table in spec["tables"]}
    numbering = spec["layout"]["numbering"]
    blocks = [
        "\n".join(
            (
                "% Main-content page numbering.",
                r"\clearpage",
                r"\syntheticmaincontenttrue",
                "\\pagenumbering"
                f"{{{latex_numbering_style(numbering['main_style'])}}}",
                f"\\setcounter{{page}}{{{numbering['main_first_number']}}}",
            )
        )
    ]

    for role in spec["structure"]["body"]:
        matching_chapters = [
            chapter for chapter in spec["chapters"] if chapter["role"] == role
        ]
        if not matching_chapters:
            raise ValueError(f"Body block has no matching chapter: {role}")
        blocks.extend(
            render_chapter(chapter, figures, tables)
            for chapter in matching_chapters
        )

    blocks.append(
        "\n".join(
            (
                r"\clearpage",
                r"\xdef\SyntheticNextMainPage{\number\value{page}}",
            )
        )
    )

    return "\n\n".join(blocks)


def render_bibliography() -> str:
    """Render the synthetic bibliography block."""
    return "\n".join(
        (
            r"\clearpage",
            r"\syntheticappendixfalse",
            r"\phantomsection",
            r"\addcontentsline{toc}{chapter}{Bibliografía}",
            r"\begingroup",
            r"\footnotesize",
            r"\begin{thebibliography}{9}",
            r"  \bibitem{referencia-sintetica}",
            "  Autor de Ejemplo,",
            r"  \emph{Referencia sintética para validar una bibliografía},",
            "  Editorial de Ejemplo, 2026.",
            r"\end{thebibliography}",
            r"\endgroup",
        )
    )


def render_appendices() -> str:
    """Render the optional synthetic appendix block."""
    return "\n".join(
        (
            r"\clearpage",
            r"\syntheticappendixtrue",
            r"\normalsize",
            r"\appendix",
            r"\chapter{Material complementario}",
            "",
            "Este apéndice contiene material sintético complementario y ",
            "demuestra la estructura opcional de anexos de la tesis.",
        )
    )


def render_final_block(block_id: str) -> str:
    """Dispatch one final-part block to its renderer."""
    renderers = {
        structure.BIBLIOGRAPHY: render_bibliography,
        structure.APPENDICES: render_appendices,
    }
    try:
        return renderers[block_id]()
    except KeyError as error:
        raise ValueError(f"Unknown final block: {block_id}") from error


def render_final(spec: dict) -> str:
    """Render final-part blocks in their specified order."""
    numbering = spec["layout"]["numbering"]
    blocks = [
        "\n".join(
            (
                r"\clearpage",
                r"\syntheticmaincontenttrue",
                "\\pagenumbering"
                f"{{{latex_numbering_style(numbering['main_style'])}}}",
                r"\setcounter{page}{\SyntheticNextMainPage}",
            )
        )
    ]
    blocks.extend(
        render_final_block(block_id)
        for block_id in spec["structure"]["final"]
    )
    return "\n\n".join(blocks)


def render_document(spec: dict) -> str:
    """Render the three main thesis parts in their specified order."""
    renderers = {
        "presentation": lambda: render_presentation(spec),
        "body": lambda: render_body(spec),
        "final": lambda: render_final(spec),
    }
    blocks: list[str] = []
    for part in spec["structure"]["part_order"]:
        try:
            renderer = renderers[part]
        except KeyError as error:
            raise ValueError(f"Unknown thesis part: {part}") from error
        blocks.append(renderer())
    return "\n\n".join(blocks)


def latex_escape(value: object) -> str:
    """Escape LaTeX-special characters in generated metadata."""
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
    """Format a numeric centimeter value without unnecessary zeros."""
    return format(float(value), "g")


def latex_numbering_style(style: str) -> str:
    """Map an internal numbering style to its LaTeX name."""
    styles = {"lower_roman": "roman", "arabic": "arabic"}
    try:
        return styles[style]
    except KeyError as error:
        raise ValueError(f"Unsupported page-numbering style: {style}") from error


def render_line_spacing(factor: float) -> str:
    """Map a semantic line-spacing factor to a setspace command."""
    commands = {
        1.0: r"\singlespacing",
        1.5: r"\onehalfspacing",
        2.0: r"\doublespacing",
        2.25: r"\setstretch{1.86}",
    }
    try:
        return commands[factor]
    except KeyError as error:
        raise ValueError(f"Unsupported line-spacing factor: {factor}") from error


def render_preliminary_page_number_placement(numbering: dict) -> str:
    """Render preliminary page numbers at the configured vertical edge."""
    position = numbering["preliminary_position"]
    distance = cm(numbering["preliminary_edge_distance_cm"])
    if position == "bottom_center":
        y_coordinate = f"{distance}cm"
    elif position == "top_center":
        y_coordinate = rf"\dimexpr\paperheight-{distance}cm\relax"
    else:
        raise ValueError(
            f"Unsupported preliminary page-number position: {position}"
        )

    return "\n".join(
        (
            r"  \AtPageLowerLeft{%",
            r"    \put(",
            r"      \LenToUnit{\dimexpr\paperwidth/2\relax},",
            rf"      \LenToUnit{{{y_coordinate}}}",
            r"    ){\makebox[0pt][c]{\normalfont\normalsize\thepage}}%",
            r"  }%",
        )
    )


def render_main_page_number_placement(numbering: dict) -> str:
    """Render the absolute placement command for main-content page numbers."""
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
    """Fill all template markers from a complete thesis specification."""
    page = spec["layout"]["page"]
    margins = spec["layout"]["margins"]
    line_spacing = spec["layout"]["line_spacing"]
    numbering = spec["layout"]["numbering"]
    replacements = {
        "@@PAPER_SIZE@@": page["size"],
        "@@MARGIN_INNER_CM@@": cm(margins["inner_cm"]),
        "@@MARGIN_OUTER_CM@@": cm(margins["outer_cm"]),
        "@@MARGIN_TOP_CM@@": cm(margins["top_cm"]),
        "@@MARGIN_BOTTOM_CM@@": cm(margins["bottom_cm"]),
        "@@LINE_SPACING@@": render_line_spacing(line_spacing["factor"]),
        "@@TITLE_PAGE_VISIBILITY@@": (
            r"\syntheticshowtitlepagetrue"
            if numbering["title_visible"]
            else r"\syntheticshowtitlepagefalse"
        ),
        "@@PRELIMINARY_PAGE_NUMBER_PLACEMENT@@": (
            render_preliminary_page_number_placement(numbering)
        ),
        "@@MAIN_PAGE_NUMBER_PLACEMENT@@": render_main_page_number_placement(
            numbering
        ),
        "@@DOCUMENT@@": render_document(spec),
    }
    rendered = template
    for marker, value in replacements.items():
        if rendered.count(marker) != 1:
            raise ValueError(f"Template must contain marker {marker} exactly once")
        rendered = rendered.replace(marker, value)
    if "@@" in rendered:
        raise ValueError("Unresolved template marker remains in generated LaTeX")
    return rendered
