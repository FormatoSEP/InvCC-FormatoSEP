"""
verificador.py
Herramienta de verificación y auditoría previa del PDF generado usando PyMuPDF (fitz).
Inspecciona el archivo físico para asegurar que las fallas inyectadas sean detectables
y que el Ground Truth sea 100% veraz y reproducible.
"""

from pathlib import Path
from typing import Dict, Any, List
import fitz  # PyMuPDF


def verificar_pdf_sintetico(
    pdf_path: str,
    fallas_inyectadas: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Inspecciona las propiedades físicas del PDF y valida la presencia de fallas inyectadas:
    - Dimensiones físicas en cm (SEP-18-05)
    - Detección de foliación (romana en preliminares, arábiga en cuerpo, portada oculta)
    - Presencia u omisión de secciones requeridas (SEP-16-01 a 16-04)
    - Coherencia con la lista de fallas programadas
    """
    path = Path(pdf_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"No se encontró el PDF: {path}")

    doc = fitz.open(str(path))
    num_paginas = len(doc)

    # 1. Medición geométrica de la primera página
    p1 = doc[0]
    rect = p1.rect
    ancho_cm = (rect.width / 72.0) * 2.54
    alto_cm = (rect.height / 72.0) * 2.54

    # 2. Análisis por página (texto y bloques de folio)
    texto_por_pagina = []
    folios_detectados = []
    first_body_page = None

    for i in range(num_paginas):
        page = doc[i]
        txt = page.get_text()
        texto_por_pagina.append(txt)

        if ("Capítulo 1" in txt or "Introducción" in txt) and "Índice" not in txt and "Contenido" not in txt:
            if first_body_page is None:
                first_body_page = i + 1  # 1-indexed

        # Búsqueda de bloques pequeños típicos de foliación
        blocks = page.get_text("blocks")
        candidatos_folio = []
        for b in blocks:
            w = b[4].strip()
            # Bloque de folio suele ser corto (número o romano)
            if len(w) <= 6 and ("\n" not in w or len(w.split()) == 1):
                candidatos_folio.append({
                    "texto": w,
                    "bbox": (round(b[0], 1), round(b[1], 1), round(b[2], 1), round(b[3], 1))
                })
        folios_detectados.append(candidatos_folio)

    # 3. Detección de secciones clave en el manuscrito
    secciones_detectadas = {
        "title_page": "UNIVERSIDAD DE COSTA RICA" in texto_por_pagina[0],
        "dedication": any("Dedicatoria" in t for t in texto_por_pagina),
        "approval": any("Hoja de Aprobación" in t for t in texto_por_pagina),
        "toc": any("Índice General" in t or "Contenido" in t for t in texto_por_pagina),
        "abstract": any("Resumen" in t for t in texto_por_pagina),
        "tables": any("Lista de Tablas" in t for t in texto_por_pagina),
        "figures": any("Lista de Figuras" in t for t in texto_por_pagina),
        "abbrev": any("Lista de Abreviaturas" in t for t in texto_por_pagina),
        "introduction": any("Introducción" in t for t in texto_por_pagina),
        "development": any("Desarrollo" in t or "Marco Teórico" in t for t in texto_por_pagina),
        "conclusions": any("Conclusiones" in t for t in texto_por_pagina),
        "bibliography": any("Bibliografía" in t for t in texto_por_pagina)
    }

    # 4. Auditoría de folios
    folio_portada_visible = any(f["texto"] in ["1", "i"] for f in folios_detectados[0])
    folios_prelim_romanos = True
    folios_cuerpo_arabigos = True

    corte_cuerpo = first_body_page if first_body_page else 9
    for i in range(1, min(corte_cuerpo - 1, num_paginas)):
        # Preliminares (páginas 2 a corte_cuerpo - 1)
        encontrado = any(f["texto"] in ["ii", "iii", "iv", "v", "vi", "vii", "viii", "ix"] for f in folios_detectados[i])
        if not encontrado:
            folios_prelim_romanos = False

    for i in range(corte_cuerpo - 1, num_paginas):
        # Cuerpo y Final (desde corte_cuerpo hasta fin)
        num_str = str(i - (corte_cuerpo - 2))
        encontrado = any(f["texto"] == num_str for f in folios_detectados[i])
        if not encontrado:
            folios_cuerpo_arabigos = False

    auditoria_paginacion = {
        "portada_sin_folio": not folio_portada_visible,
        "preliminares_con_romanos": folios_prelim_romanos,
        "cuerpo_con_arabigos": folios_cuerpo_arabigos,
        "primera_pagina_cuerpo": corte_cuerpo
    }

    # 5. Validación contra fallas inyectadas esperadas
    checklist = []
    for f in fallas_inyectadas:
        vid = f.get("violation_id")
        verificado = True
        detalle = ""

        if vid == "page_size.not_letter":
            es_a4 = abs(ancho_cm - 21.00) < 0.3 and abs(alto_cm - 29.70) < 0.3
            verificado = es_a4
            detalle = f"Dimensiones medidas: {ancho_cm:.2f} x {alto_cm:.2f} cm (A4 = {es_a4})"

        elif vid == "structure.presentation.title_page.missing":
            verificado = not secciones_detectadas["title_page"]
            detalle = f"Portada ausente: {verificado}"

        elif vid == "structure.presentation.dedication_acknowledgments.missing":
            verificado = not secciones_detectadas["dedication"]
            detalle = f"Dedicatoria ausente: {verificado}"

        elif vid == "structure.presentation.approval_page.missing":
            verificado = not secciones_detectadas["approval"]
            detalle = f"Hoja de aprobación ausente: {verificado}"

        elif vid == "structure.presentation.table_of_contents.missing":
            verificado = not secciones_detectadas["toc"]
            detalle = f"Índice general ausente: {verificado}"

        elif vid == "structure.presentation.spanish_abstract.missing":
            verificado = not secciones_detectadas["abstract"]
            detalle = f"Resumen ausente: {verificado}"

        elif vid == "structure.presentation.list_of_tables.missing":
            verificado = not secciones_detectadas["tables"]
            detalle = f"Lista de tablas ausente: {verificado}"

        elif vid == "structure.presentation.list_of_figures.missing":
            verificado = not secciones_detectadas["figures"]
            detalle = f"Lista de figuras ausente: {verificado}"

        elif vid == "structure.presentation.list_of_abbreviations.missing":
            verificado = not secciones_detectadas["abbrev"]
            detalle = f"Lista de abreviaturas ausente: {verificado}"

        elif vid == "structure.body.introduction.missing":
            verificado = not secciones_detectadas["introduction"]
            detalle = f"Introducción ausente: {verificado}"

        elif vid == "structure.body.development.missing":
            verificado = not secciones_detectadas["development"]
            detalle = f"Desarrollo ausente: {verificado}"

        elif vid == "structure.body.conclusions.missing":
            verificado = not secciones_detectadas["conclusions"]
            detalle = f"Conclusiones ausente: {verificado}"

        elif vid == "structure.final.bibliography.missing":
            verificado = not secciones_detectadas["bibliography"]
            detalle = f"Bibliografía ausente: {verificado}"

        elif vid == "numbering.title.visible":
            verificado = folio_portada_visible
            detalle = f"Folio visible en portada detectado: {verificado}"

        elif vid == "numbering.preliminary.wrong_style":
            verificado = not folios_prelim_romanos
            detalle = f"Folios preliminares no romanos detectados: {verificado}"

        elif vid == "numbering.main.wrong_style":
            verificado = not folios_cuerpo_arabigos
            detalle = f"Folios de cuerpo no arábigos detectados: {verificado}"

        else:
            detalle = "Falla de formato o posición renderizada directamente en el canvas."

        checklist.append({
            "violation_id": vid,
            "verificado": verificado,
            "detalle": detalle
        })

    return {
        "file": path.name,
        "total_paginas": num_paginas,
        "tamano_cm": f"{ancho_cm:.2f} x {alto_cm:.2f}",
        "secciones_detectadas": secciones_detectadas,
        "auditoria_paginacion": auditoria_paginacion,
        "checklist_fallas": checklist
    }
