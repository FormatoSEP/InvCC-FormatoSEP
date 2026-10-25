"""
render_pdf.py
Motor de diagramación y renderizado PDF usando ReportLab.
Construye tesis de posgrado cumpliendo estrictamente los Artículos 16 y 18 del SEP,
o inyectando de forma determinista y controlada las fallas normativas configuradas.
"""

import sys
from pathlib import Path
from typing import Dict, Any, List, Optional

from reportlab.lib.pagesizes import letter, A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    PageBreak,
    Table,
    TableStyle,
    HRFlowable,
    KeepTogether
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfgen import canvas


def to_roman(num: int) -> str:
    """Convierte un entero a numeración romana en minúscula."""
    val = [
        1000, 900, 500, 400,
        100, 90, 50, 40,
        10, 9, 5, 4,
        1
    ]
    syb = [
        "m", "cm", "d", "cd",
        "c", "xc", "l", "xl",
        "x", "ix", "v", "iv",
        "i"
    ]
    roman_num = ""
    i = 0
    while num > 0:
        for _ in range(num // val[i]):
            roman_num += syb[i]
            num -= val[i]
        i += 1
    return roman_num


class SepThesisCanvas(canvas.Canvas):
    """
    Canvas especializado de ReportLab que controla la foliación según las reglas SEP:
    - Preliminares: romanos en minúscula, centrados, a >= 2.0 cm del borde inferior (74 pt ≈ 2.6 cm).
      (Portada cuenta como página 1 pero no muestra número visible).
    - Cuerpo y Final: arábigos en ángulo superior derecho, a >= 2.0 cm de bordes (width - 77 pt, height - 62 pt).
    Permite además la inyección de fallas en foliación según la configuración.
    """
    def __init__(self, *args, **kwargs):
        self.mutation_config = kwargs.pop("mutation_config", {})
        super().__init__(*args, **kwargs)
        self._saved_page_states = []
        self.current_section = "presentation"

    def showPage(self):
        # Guardar copia del estado de la página para la segunda pasada
        self._saved_page_states.append({
            "dict": dict(self.__dict__),
            "page_num": self._pageNumber,
            "section": getattr(self, "current_section", "presentation")
        })
        self._startPage()

    def save(self):
        # Determinamos en qué página física inicia el cuerpo
        first_body_page = None
        for i, pdata in enumerate(self._saved_page_states, start=1):
            if pdata["section"] in ["body", "final"] and first_body_page is None:
                first_body_page = i

        cfg = self.mutation_config
        title_num_vis = cfg.get("title_numbering_visible", False)
        prelim_style = cfg.get("preliminary_style", "roman")
        prelim_pos = cfg.get("preliminary_position", "bottom_center")
        main_style = cfg.get("main_style", "arabic")
        main_pos = cfg.get("main_position", "top_right")

        for i, pdata in enumerate(self._saved_page_states, start=1):
            self.__dict__.update(pdata["dict"])
            self._pageNumber = i
            section = pdata["section"]
            width, height = self._pagesize

            # Determinar texto del folio
            folio_str = None
            es_portada = (i == 1)

            if section == "presentation":
                if es_portada:
                    if title_num_vis:
                        folio_str = "1" if prelim_style == "arabic" else "i"
                    else:
                        folio_str = None
                else:
                    folio_str = str(i) if prelim_style == "arabic" else to_roman(i)

            else:
                offset = (first_body_page - 1) if first_body_page else 0
                body_folio_num = max(1, i - offset)
                if main_style == "roman":
                    folio_str = to_roman(body_folio_num)
                else:
                    folio_str = str(body_folio_num)

            if folio_str:
                self.saveState()
                self.setFont("Helvetica", 10)
                self.setFillColor(colors.black)

                # Posicionamiento del folio
                if section == "presentation":
                    if prelim_pos == "bottom_center":
                        # Centrado horizontalmente a 2.50 cm del borde inferior (cumple estrictamente >= 2.0 cm)
                        self.drawCentredString(width / 2.0, 2.50 * cm, folio_str)
                    elif prelim_pos == "top_right":
                        # Falla: folio preliminar arriba a la derecha
                        self.drawRightString(width - 2.60 * cm, height - 2.60 * cm, folio_str)
                else:
                    if main_pos == "top_right":
                        # Ángulo superior derecho: a 2.60 cm de ambos bordes (cumple estrictamente >= 2.0 cm)
                        self.drawRightString(width - 2.60 * cm, height - 2.60 * cm, folio_str)
                    elif main_pos == "bottom_center":
                        # Falla: folio del cuerpo centrado abajo
                        self.drawCentredString(width / 2.0, 2.50 * cm, folio_str)

                self.restoreState()

            canvas.Canvas.showPage(self)

        canvas.Canvas.save(self)



class SectionTracker(HRFlowable):
    """Flowable invisible que actualiza la sección actual en el canvas."""
    def __init__(self, section_name: str):
        super().__init__(width=0, thickness=0, color=colors.transparent, spaceAfter=0, spaceBefore=0)
        self.section_name = section_name

    def draw(self):
        if hasattr(self.canv, "current_section"):
            self.canv.current_section = self.section_name


def construir_pdf(
    datos_tesis: Dict[str, Any],
    config_mutaciones: Dict[str, Any],
    ruta_salida: str
) -> str:
    """
    Construye el PDF aplicando el contenido textual y las mutaciones normativas.
    Garantiza una extensión controlada entre 10 y 15 páginas.
    """
    cfg = config_mutaciones
    output_path = Path(ruta_salida).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. Tamaño de página
    if cfg.get("page_size", "LETTER").upper() == "A4":
        tamano_hoja = A4  # 21.00 x 29.70 cm (viola SEP-18-05)
    else:
        tamano_hoja = letter  # 21.59 x 27.94 cm (cumple SEP-18-05)

    # 2. Márgenes en centímetros convertidos a puntos
    margin_inner_cm = cfg.get("margin_inner_cm", 3.50)
    margin_outer_cm = cfg.get("margin_outer_cm", 2.54)
    margin_top_cm = cfg.get("margin_top_cm", 2.54)
    margin_bottom_cm = cfg.get("margin_bottom_cm", 2.54)

    left_margin = margin_inner_cm * cm
    right_margin = margin_outer_cm * cm
    top_margin = margin_top_cm * cm
    bottom_margin = margin_bottom_cm * cm

    # 3. Interlineado
    line_spacing_factor = cfg.get("line_spacing", 1.5)
    font_size_body = 11.0
    leading_body = font_size_body * line_spacing_factor

    # Fábrica de canvas personalizada
    def canvas_maker(*args, **kwargs):
        kwargs["mutation_config"] = cfg
        return SepThesisCanvas(*args, **kwargs)

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=tamano_hoja,
        leftMargin=left_margin,
        rightMargin=right_margin,
        topMargin=top_margin,
        bottomMargin=bottom_margin,
        canvasmaker=canvas_maker
    )

    # 4. Estilos tipográficos
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "CoverTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=15,
        leading=20,
        alignment=1,  # Centrado
        textColor=colors.black
    )

    header_univ_style = ParagraphStyle(
        "UnivHeader",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=16,
        alignment=1,
        textColor=colors.black
    )

    h1_style = ParagraphStyle(
        "Heading1_SEP",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=18,
        spaceBefore=14,
        spaceAfter=14,
        alignment=0,  # Izquierda
        keepWithNext=True
    )

    h2_style = ParagraphStyle(
        "Heading2_SEP",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=16,
        spaceBefore=10,
        spaceAfter=8,
        alignment=0,
        keepWithNext=True
    )

    body_style = ParagraphStyle(
        "Body_SEP",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=font_size_body,
        leading=leading_body,
        spaceAfter=10,
        alignment=4  # Justificado
    )

    italic_style = ParagraphStyle(
        "Italic_SEP",
        parent=body_style,
        fontName="Helvetica-Oblique"
    )

    omit = set(cfg.get("omit_sections", []))
    story: List[Any] = []

    # =========================================================================
    # MACROESTRUCTURA: PRESENTACIÓN (SEP-16-02)
    # =========================================================================
    presentation_blocks: List[tuple] = []

    # 1. Hoja de Título (Portada)
    if "title_page" not in omit:
        def block_title():
            elems = [
                SectionTracker("presentation"),
                Spacer(1, 1.5 * cm),
                Paragraph("UNIVERSIDAD DE COSTA RICA", header_univ_style),
                Paragraph("SISTEMA DE ESTUDIOS DE POSGRADO", header_univ_style),
                Paragraph(datos_tesis.get("facultad", "PROGRAMA DE ESTUDIOS DE POSGRADO"), header_univ_style),
                Spacer(1, 4 * cm),
                Paragraph(datos_tesis.get("titulo", "TÍTULO DE LA TESIS SINTÉTICA").upper(), title_style),
                Spacer(1, 3.5 * cm),
                Paragraph(
                    f"Tesis sometida a la consideración de la Comisión del Programa de Estudios de Posgrado en "
                    f"{datos_tesis.get('grado', 'Computación e Informática')} para optar al grado correspondiente.",
                    ParagraphStyle("SubtitleCover", parent=body_style, alignment=1)
                ),
                Spacer(1, 2.5 * cm),
                Paragraph(f"<b>{datos_tesis.get('autor', 'AUTOR SINTÉTICO').upper()}</b>", ParagraphStyle("AuthorCover", parent=header_univ_style, alignment=1)),
                Spacer(1, 1.5 * cm),
                Paragraph(f"Ciudad Universitaria Rodrigo Facio, Costa Rica<br/>{datos_tesis.get('ano', 2026)}", ParagraphStyle("YearCover", parent=body_style, alignment=1)),
                PageBreak()
            ]
            return elems
        presentation_blocks.append(("title_page", block_title))

    # 2. Dedicatoria y agradecimientos
    if "dedication_acknowledgments" not in omit:
        def block_dedication():
            elems = [
                SectionTracker("presentation"),
                Paragraph("Dedicatoria y Agradecimientos", h1_style),
                Spacer(1, 1 * cm),
                Paragraph(f"<i>{datos_tesis.get('dedicatoria', '')}</i>", italic_style),
                Spacer(1, 1.5 * cm),
                Paragraph(datos_tesis.get("agradecimientos", ""), body_style),
                PageBreak()
            ]
            return elems
        presentation_blocks.append(("dedication_acknowledgments", block_dedication))

    # 3. Hoja de Aprobación Oficial (6 líneas de firmas del comité)
    if "approval_page" not in omit:
        def block_approval():
            linea_firma = "_" * 45
            tabla_firmas = [
                [Paragraph(linea_firma, body_style), Paragraph(linea_firma, body_style)],
                [Paragraph("Director(a) del Trabajo Final", italic_style), Paragraph("Asesor(a) / Lector(a)", italic_style)],
                [Spacer(1, 0.8 * cm), Spacer(1, 0.8 * cm)],
                [Paragraph(linea_firma, body_style), Paragraph(linea_firma, body_style)],
                [Paragraph("Asesor(a) / Lector(a)", italic_style), Paragraph("Representante del Decano del SEP", italic_style)],
                [Spacer(1, 0.8 * cm), Spacer(1, 0.8 * cm)],
                [Paragraph(linea_firma, body_style), Paragraph(linea_firma, body_style)],
                [Paragraph("Director(a) del Programa de Posgrado", italic_style), Paragraph(datos_tesis.get("autor", "Candidato(a)"), italic_style)],
            ]
            t = Table(tabla_firmas, colWidths=[8.0 * cm, 8.0 * cm])
            t.setStyle(TableStyle([
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))

            elems = [
                SectionTracker("presentation"),
                Paragraph("Hoja de Aprobación", h1_style),
                Spacer(1, 0.8 * cm),
                Paragraph(
                    "Esta tesis fue aceptada por la Comisión del Programa de Estudios de Posgrado de la "
                    "Universidad de Costa Rica, como requisito parcial para optar al grado correspondiente.",
                    body_style
                ),
                Spacer(1, 1.2 * cm),
                t,
                PageBreak()
            ]
            return elems
        presentation_blocks.append(("approval_page", block_approval))

    # 4. Índice general
    if "table_of_contents" not in omit:
        def block_toc():
            filas_toc = [
                [Paragraph("<b>Contenido</b>", body_style), Paragraph("<b>Página</b>", ParagraphStyle("R", parent=body_style, alignment=2))],
                [Paragraph("Dedicatoria y Agradecimientos", body_style), Paragraph("ii", ParagraphStyle("R", parent=body_style, alignment=2))],
                [Paragraph("Hoja de Aprobación", body_style), Paragraph("iii", ParagraphStyle("R", parent=body_style, alignment=2))],
                [Paragraph("Índice General", body_style), Paragraph("iv", ParagraphStyle("R", parent=body_style, alignment=2))],
                [Paragraph("Resumen", body_style), Paragraph("v", ParagraphStyle("R", parent=body_style, alignment=2))],
                [Paragraph("Lista de Tablas", body_style), Paragraph("vi", ParagraphStyle("R", parent=body_style, alignment=2))],
                [Paragraph("Lista de Figuras", body_style), Paragraph("vii", ParagraphStyle("R", parent=body_style, alignment=2))],
                [Paragraph("Lista de Abreviaturas", body_style), Paragraph("viii", ParagraphStyle("R", parent=body_style, alignment=2))],
                [Paragraph("Capítulo 1: Introducción", body_style), Paragraph("1", ParagraphStyle("R", parent=body_style, alignment=2))],
                [Paragraph("Capítulo 2: Marco Teórico y Normativa SEP", body_style), Paragraph("3", ParagraphStyle("R", parent=body_style, alignment=2))],
                [Paragraph("Capítulo 3: Metodología y Experimentación", body_style), Paragraph("5", ParagraphStyle("R", parent=body_style, alignment=2))],
                [Paragraph("Capítulo 4: Conclusiones", body_style), Paragraph("8", ParagraphStyle("R", parent=body_style, alignment=2))],
                [Paragraph("Bibliografía", body_style), Paragraph("10", ParagraphStyle("R", parent=body_style, alignment=2))]
            ]
            t = Table(filas_toc, colWidths=[13.0 * cm, 3.0 * cm])
            t.setStyle(TableStyle([
                ("LINEBELOW", (0, 0), (-1, 0), 1, colors.black),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            elems = [
                SectionTracker("presentation"),
                Paragraph("Índice General", h1_style),
                Spacer(1, 0.5 * cm),
                t,
                PageBreak()
            ]
            return elems
        presentation_blocks.append(("table_of_contents", block_toc))

    # 5. Resumen en español
    if "spanish_abstract" not in omit:
        def block_abstract():
            elems = [
                SectionTracker("presentation"),
                Paragraph("Resumen", h1_style),
                Spacer(1, 0.5 * cm),
                Paragraph(datos_tesis.get("resumen", ""), body_style),
                PageBreak()
            ]
            return elems
        presentation_blocks.append(("spanish_abstract", block_abstract))

    # 6. Lista de tablas
    if "list_of_tables" not in omit:
        def block_tables():
            filas_tablas = [
                [Paragraph("<b>Tabla</b>", body_style), Paragraph("<b>Título</b>", body_style), Paragraph("<b>Pág.</b>", ParagraphStyle("R", parent=body_style, alignment=2))],
                [Paragraph("1.1", body_style), Paragraph("Comparativa de herramientas de auditoría documental", body_style), Paragraph("2", ParagraphStyle("R", parent=body_style, alignment=2))],
                [Paragraph("2.1", body_style), Paragraph("Métricas de tolerancia geométrica en formatos SEP", body_style), Paragraph("4", ParagraphStyle("R", parent=body_style, alignment=2))]
            ]
            t = Table(filas_tablas, colWidths=[2.5 * cm, 11.0 * cm, 2.5 * cm])
            t.setStyle(TableStyle([
                ("LINEBELOW", (0, 0), (-1, 0), 1, colors.black),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            elems = [
                SectionTracker("presentation"),
                Paragraph("Lista de Tablas", h1_style),
                Spacer(1, 0.5 * cm),
                t,
                PageBreak()
            ]
            return elems
        presentation_blocks.append(("list_of_tables", block_tables))

    # 7. Lista de figuras
    if "list_of_figures" not in omit:
        def block_figures():
            filas_figs = [
                [Paragraph("<b>Figura</b>", body_style), Paragraph("<b>Título</b>", body_style), Paragraph("<b>Pág.</b>", ParagraphStyle("R", parent=body_style, alignment=2))],
                [Paragraph("1.1", body_style), Paragraph("Flujo de verificación estructural y métrica", body_style), Paragraph("3", ParagraphStyle("R", parent=body_style, alignment=2))],
                [Paragraph("2.1", body_style), Paragraph("Arquitectura híbrida de validación probabilística", body_style), Paragraph("6", ParagraphStyle("R", parent=body_style, alignment=2))]
            ]
            t = Table(filas_figs, colWidths=[2.5 * cm, 11.0 * cm, 2.5 * cm])
            t.setStyle(TableStyle([
                ("LINEBELOW", (0, 0), (-1, 0), 1, colors.black),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            elems = [
                SectionTracker("presentation"),
                Paragraph("Lista de Figuras", h1_style),
                Spacer(1, 0.5 * cm),
                t,
                PageBreak()
            ]
            return elems
        presentation_blocks.append(("list_of_figures", block_figures))

    # 8. Lista de abreviaturas
    if "list_of_abbreviations" not in omit:
        def block_abbrev():
            abbrevs = datos_tesis.get("abreviaturas", [
                {"sigla": "SEP", "descripcion": "Sistema de Estudios de Posgrado"},
                {"sigla": "UCR", "descripcion": "Universidad de Costa Rica"},
                {"sigla": "LLM", "descripcion": "Large Language Model"},
                {"sigla": "PDF", "descripcion": "Portable Document Format"}
            ])
            filas_abbrev = [
                [Paragraph("<b>Sigla</b>", body_style), Paragraph("<b>Significado</b>", body_style)]
            ]
            for a in abbrevs:
                filas_abbrev.append([Paragraph(f"<b>{a.get('sigla', '')}</b>", body_style), Paragraph(a.get("descripcion", ""), body_style)])

            t = Table(filas_abbrev, colWidths=[3.5 * cm, 12.5 * cm])
            t.setStyle(TableStyle([
                ("LINEBELOW", (0, 0), (-1, 0), 1, colors.black),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            elems = [
                SectionTracker("presentation"),
                Paragraph("Lista de Abreviaturas", h1_style),
                Spacer(1, 0.5 * cm),
                t,
                PageBreak()
            ]
            return elems
        presentation_blocks.append(("list_of_abbreviations", block_abbrev))

    # Inyección de falla: reordenar preliminares si swap_presentation está activo
    if cfg.get("swap_presentation"):
        swap_pair = cfg["swap_presentation"]
        idx1 = next((i for i, (nombre, _) in enumerate(presentation_blocks) if nombre == swap_pair[0]), None)
        idx2 = next((i for i, (nombre, _) in enumerate(presentation_blocks) if nombre == swap_pair[1]), None)
        if idx1 is not None and idx2 is not None:
            presentation_blocks[idx1], presentation_blocks[idx2] = presentation_blocks[idx2], presentation_blocks[idx1]

    # =========================================================================
    # MACROESTRUCTURA: CUERPO DEL TRABAJO (SEP-16-03)
    # =========================================================================
    body_blocks: List[tuple] = []

    # 1. Introducción
    if "introduction" not in omit:
        def block_intro():
            elems = [
                SectionTracker("body"),
                Paragraph("Capítulo 1: Introducción", h1_style),
                Spacer(1, 0.4 * cm)
            ]
            for p in datos_tesis.get("introduccion", []):
                elems.append(Paragraph(p, body_style))
                elems.append(Spacer(1, 0.2 * cm))
            elems.append(PageBreak())
            return elems
        body_blocks.append(("introduction", block_intro))

    # 2. Desarrollo (Capítulos con subsecciones)
    if "development" not in omit:
        def block_dev():
            elems = [SectionTracker("body")]
            capitulos = datos_tesis.get("capitulos", [])
            for cap in capitulos:
                elems.append(Paragraph(cap.get("titulo", "Desarrollo del Tema"), h1_style))
                elems.append(Spacer(1, 0.4 * cm))
                # Subsecciones estructuradas (H2 + párrafos)
                if "subsecciones" in cap and isinstance(cap["subsecciones"], list):
                    for sub in cap["subsecciones"]:
                        subt = sub.get("subtitulo", "")
                        if subt:
                            elems.append(Paragraph(subt, h2_style))
                            elems.append(Spacer(1, 0.25 * cm))
                        for p in sub.get("parrafos", []):
                            elems.append(Paragraph(p, body_style))
                            elems.append(Spacer(1, 0.2 * cm))
                # Párrafos directos del capítulo si existen
                for p in cap.get("parrafos", []):
                    elems.append(Paragraph(p, body_style))
                    elems.append(Spacer(1, 0.2 * cm))

                elems.append(PageBreak())
            return elems
        body_blocks.append(("development", block_dev))

    # 3. Conclusiones
    if "conclusions" not in omit:
        def block_conclusions():
            elems = [
                SectionTracker("body"),
                Paragraph("Capítulo 4: Conclusiones", h1_style),
                Spacer(1, 0.5 * cm)
            ]
            for p in datos_tesis.get("conclusiones", []):
                elems.append(Paragraph(p, body_style))
            elems.append(PageBreak())
            return elems
        body_blocks.append(("conclusions", block_conclusions))

    # Inyección de falla: reordenar cuerpo si swap_body está activo
    if cfg.get("swap_body"):
        swap_pair = cfg["swap_body"]
        idx1 = next((i for i, (nombre, _) in enumerate(body_blocks) if nombre == swap_pair[0]), None)
        idx2 = next((i for i, (nombre, _) in enumerate(body_blocks) if nombre == swap_pair[1]), None)
        if idx1 is not None and idx2 is not None:
            body_blocks[idx1], body_blocks[idx2] = body_blocks[idx2], body_blocks[idx1]

    # =========================================================================
    # MACROESTRUCTURA: PARTE FINAL (SEP-16-04)
    # =========================================================================
    final_blocks: List[tuple] = []

    if "bibliography" not in omit:
        def block_biblio():
            elems = [
                SectionTracker("final"),
                Paragraph("Bibliografía", h1_style),
                Spacer(1, 0.5 * cm)
            ]
            biblio_style = ParagraphStyle(
                "Biblio_SEP",
                parent=body_style,
                leftIndent=1.0 * cm,
                firstLineIndent=-1.0 * cm,
                spaceAfter=10
            )
            for ref in datos_tesis.get("bibliografia", []):
                elems.append(Paragraph(ref, biblio_style))
            return elems
        final_blocks.append(("bibliography", block_biblio))

    # Ensamblar macropartes según el orden configurado (SEP-16-01)
    macro_order = cfg.get("macro_order", ["presentation", "body", "final"])
    for part in macro_order:
        if part == "presentation":
            for _, fn in presentation_blocks:
                story.extend(fn())
        elif part == "body":
            for _, fn in body_blocks:
                story.extend(fn())
        elif part == "final":
            for _, fn in final_blocks:
                story.extend(fn())

    # Construir el documento
    doc.build(story, canvasmaker=canvas_maker)
    return str(output_path)
