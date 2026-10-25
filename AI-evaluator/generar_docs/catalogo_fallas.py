"""
catalogo_fallas.py
Catálogo formal de fallas del SEP (UCR) y selector probabilístico de mutaciones
para la generación de tesis sintéticas reproducibles.
"""

import random
from typing import List, Dict, Any, Optional

CATALOGO_FALLAS = {
    # --- SEP-18-05: Tamaño de Papel ---
    "page_size.not_letter": {
        "rule": "SEP-18-05",
        "violation_id": "page_size.not_letter",
        "violation_numeric_id": 1,
        "category": "paper_size",
        "message": "Las páginas del documento no tienen tamaño Carta (Letter).",
        "mutation": {"page_size": "A4"}  # 21.00 x 29.70 cm
    },

    # --- SEP-18-03: Márgenes ---
    "margin.inner.too_small": {
        "rule": "SEP-18-03",
        "violation_id": "margin.inner.too_small",
        "violation_numeric_id": 2,
        "category": "margins",
        "message": "El margen interno/izquierdo es menor a 3.50 cm (incluso con tolerancia de 0.05 cm).",
        "mutation": {"margin_inner_cm": 2.10}  # viola el mínimo de 3.45 cm
    },
    "margin.inner.too_large": {
        "rule": "SEP-18-03",
        "violation_id": "margin.inner.too_large",
        "violation_numeric_id": 3,
        "category": "margins",
        "message": "El margen interno/izquierdo es mayor al límite superior permitido (3.55 cm).",
        "mutation": {"margin_inner_cm": 4.20}
    },
    "margin.outer.too_small": {
        "rule": "SEP-18-03",
        "violation_id": "margin.outer.too_small",
        "violation_numeric_id": 4,
        "category": "margins",
        "message": "El margen externo/derecho es menor al mínimo de 2.50 cm.",
        "mutation": {"margin_outer_cm": 1.80}  # viola el mínimo de 2.45 cm
    },
    "margin.outer.too_large": {
        "rule": "SEP-18-03",
        "violation_id": "margin.outer.too_large",
        "violation_numeric_id": 5,
        "category": "margins",
        "message": "El margen externo/derecho es mayor a 3.55 cm.",
        "mutation": {"margin_outer_cm": 4.10}
    },
    "margin.top.too_small": {
        "rule": "SEP-18-03",
        "violation_id": "margin.top.too_small",
        "violation_numeric_id": 6,
        "category": "margins",
        "message": "El margen superior es menor a 2.50 cm.",
        "mutation": {"margin_top_cm": 1.60}
    },
    "margin.top.too_large": {
        "rule": "SEP-18-03",
        "violation_id": "margin.top.too_large",
        "violation_numeric_id": 7,
        "category": "margins",
        "message": "El margen superior es mayor a 3.55 cm.",
        "mutation": {"margin_top_cm": 4.20}
    },
    "margin.bottom.too_small": {
        "rule": "SEP-18-03",
        "violation_id": "margin.bottom.too_small",
        "violation_numeric_id": 8,
        "category": "margins",
        "message": "El margen inferior es menor a 2.50 cm.",
        "mutation": {"margin_bottom_cm": 1.50}
    },
    "margin.bottom.too_large": {
        "rule": "SEP-18-03",
        "violation_id": "margin.bottom.too_large",
        "violation_numeric_id": 9,
        "category": "margins",
        "message": "El margen inferior es mayor a 3.55 cm.",
        "mutation": {"margin_bottom_cm": 4.30}
    },

    # --- SEP-18-04: Interlineado ---
    "line_spacing.too_small": {
        "rule": "SEP-18-04",
        "violation_id": "line_spacing.too_small",
        "violation_numeric_id": 10,
        "category": "line_spacing",
        "message": "El interlineado es menor a 1.5 líneas (texto apretado / espacio simple).",
        "mutation": {"line_spacing": 1.0}
    },
    "line_spacing.too_large": {
        "rule": "SEP-18-04",
        "violation_id": "line_spacing.too_large",
        "violation_numeric_id": 11,
        "category": "line_spacing",
        "message": "El interlineado es mayor a 2.0 líneas (espacio excesivo).",
        "mutation": {"line_spacing": 2.6}
    },

    # --- SEP-18-01 y SEP-18-02: Paginación ---
    "numbering.title.visible": {
        "rule": "SEP-18-01",
        "violation_id": "numbering.title.visible",
        "violation_numeric_id": 12,
        "category": "pagination",
        "message": "La hoja de título muestra un número de página visible (debe estar oculto).",
        "mutation": {"title_numbering_visible": True}
    },
    "numbering.preliminary.wrong_style": {
        "rule": "SEP-18-01",
        "violation_id": "numbering.preliminary.wrong_style",
        "violation_numeric_id": 13,
        "category": "pagination",
        "message": "La numeración de las páginas preliminares no usa números romanos en minúscula.",
        "mutation": {"preliminary_style": "arabic"}  # imprime 2, 3 en vez de ii, iii
    },
    "numbering.preliminary.wrong_position": {
        "rule": "SEP-18-01",
        "violation_id": "numbering.preliminary.wrong_position",
        "violation_numeric_id": 14,
        "category": "pagination",
        "message": "La numeración preliminar no está centrada o está a menos de 2 cm del borde inferior.",
        "mutation": {"preliminary_position": "top_right"}
    },
    "numbering.main.wrong_position": {
        "rule": "SEP-18-02",
        "violation_id": "numbering.main.wrong_position",
        "violation_numeric_id": 15,
        "category": "pagination",
        "message": "La numeración del Cuerpo o Parte Final no está en el ángulo superior derecho.",
        "mutation": {"main_position": "bottom_center"}
    },
    "numbering.main.wrong_style": {
        "rule": "SEP-18-02",
        "violation_id": "numbering.main.wrong_style",
        "violation_numeric_id": 16,
        "category": "pagination",
        "message": "La numeración del Cuerpo o Parte Final no usa números arábigos.",
        "mutation": {"main_style": "roman"}  # imprime ix, x en vez de 1, 2
    },

    # --- SEP-16-01: Macroestructura ---
    "structure.order.wrong": {
        "rule": "SEP-16-01",
        "violation_id": "structure.order.wrong",
        "violation_numeric_id": 17,
        "category": "structure",
        "message": "Las macropartes de la tesis no están en orden (Presentación, Cuerpo, Parte Final).",
        "mutation": {"macro_order": ["presentation", "final", "body"]}
    },

    # --- SEP-16-02: Presentación (Preliminares) ---
    "structure.presentation.order.wrong": {
        "rule": "SEP-16-02",
        "violation_id": "structure.presentation.order.wrong",
        "violation_numeric_id": 18,
        "category": "presentation_structure",
        "message": "El orden de los elementos de la Presentación es incorrecto.",
        "mutation": {"swap_presentation": ["table_of_contents", "approval_page"]}
    },
    "structure.presentation.title_page.missing": {
        "rule": "SEP-16-02",
        "violation_id": "structure.presentation.title_page.missing",
        "violation_numeric_id": 19,
        "category": "presentation_structure",
        "message": "Falta la Hoja de título en la Presentación.",
        "mutation": {"omit_sections": ["title_page"]}
    },
    "structure.presentation.dedication_acknowledgments.missing": {
        "rule": "SEP-16-02",
        "violation_id": "structure.presentation.dedication_acknowledgments.missing",
        "violation_numeric_id": 20,
        "category": "presentation_structure",
        "message": "Falta la sección de Dedicatoria y agradecimientos.",
        "mutation": {"omit_sections": ["dedication_acknowledgments"]}
    },
    "structure.presentation.approval_page.missing": {
        "rule": "SEP-16-02",
        "violation_id": "structure.presentation.approval_page.missing",
        "violation_numeric_id": 21,
        "category": "presentation_structure",
        "message": "Falta la Hoja de aprobación con las firmas del comité.",
        "mutation": {"omit_sections": ["approval_page"]}
    },
    "structure.presentation.table_of_contents.missing": {
        "rule": "SEP-16-02",
        "violation_id": "structure.presentation.table_of_contents.missing",
        "violation_numeric_id": 22,
        "category": "presentation_structure",
        "message": "Falta la tabla de contenido / Índice general.",
        "mutation": {"omit_sections": ["table_of_contents"]}
    },
    "structure.presentation.spanish_abstract.missing": {
        "rule": "SEP-16-02",
        "violation_id": "structure.presentation.spanish_abstract.missing",
        "violation_numeric_id": 23,
        "category": "presentation_structure",
        "message": "Falta el Resumen en español en la Presentación.",
        "mutation": {"omit_sections": ["spanish_abstract"]}
    },
    "structure.presentation.list_of_tables.missing": {
        "rule": "SEP-16-02",
        "violation_id": "structure.presentation.list_of_tables.missing",
        "violation_numeric_id": 24,
        "category": "presentation_structure",
        "message": "Falta la Lista de tablas.",
        "mutation": {"omit_sections": ["list_of_tables"]}
    },
    "structure.presentation.list_of_figures.missing": {
        "rule": "SEP-16-02",
        "violation_id": "structure.presentation.list_of_figures.missing",
        "violation_numeric_id": 25,
        "category": "presentation_structure",
        "message": "Falta la Lista de ilustraciones y figuras.",
        "mutation": {"omit_sections": ["list_of_figures"]}
    },
    "structure.presentation.list_of_abbreviations.missing": {
        "rule": "SEP-16-02",
        "violation_id": "structure.presentation.list_of_abbreviations.missing",
        "violation_numeric_id": 26,
        "category": "presentation_structure",
        "message": "Falta la Lista de abreviaturas.",
        "mutation": {"omit_sections": ["list_of_abbreviations"]}
    },

    # --- SEP-16-03: Cuerpo del Trabajo ---
    "structure.body.order.wrong": {
        "rule": "SEP-16-03",
        "violation_id": "structure.body.order.wrong",
        "violation_numeric_id": 27,
        "category": "body_structure",
        "message": "Las divisiones principales del Cuerpo no están en orden (Introducción, Desarrollo, Conclusiones).",
        "mutation": {"swap_body": ["conclusions", "development"]}
    },
    "structure.body.introduction.missing": {
        "rule": "SEP-16-03",
        "violation_id": "structure.body.introduction.missing",
        "violation_numeric_id": 28,
        "category": "body_structure",
        "message": "Falta la sección de Introducción en el Cuerpo del Trabajo.",
        "mutation": {"omit_sections": ["introduction"]}
    },
    "structure.body.development.missing": {
        "rule": "SEP-16-03",
        "violation_id": "structure.body.development.missing",
        "violation_numeric_id": 29,
        "category": "body_structure",
        "message": "Falta el Desarrollo del tema en el Cuerpo del Trabajo.",
        "mutation": {"omit_sections": ["development"]}
    },
    "structure.body.conclusions.missing": {
        "rule": "SEP-16-03",
        "violation_id": "structure.body.conclusions.missing",
        "violation_numeric_id": 30,
        "category": "body_structure",
        "message": "Faltan las Conclusiones en el Cuerpo del Trabajo.",
        "mutation": {"omit_sections": ["conclusions"]}
    },

    # --- SEP-16-04: Parte Final ---
    "structure.final.order.wrong": {
        "rule": "SEP-16-04",
        "violation_id": "structure.final.order.wrong",
        "violation_numeric_id": 31,
        "category": "final_structure",
        "message": "El orden de los elementos en la Parte Final es incorrecto.",
        "mutation": {"swap_final": ["appendix", "bibliography"]}
    },
    "structure.final.bibliography.missing": {
        "rule": "SEP-16-04",
        "violation_id": "structure.final.bibliography.missing",
        "violation_numeric_id": 32,
        "category": "final_structure",
        "message": "Falta la sección de Bibliografía en la Parte Final.",
        "mutation": {"omit_sections": ["bibliography"]}
    }
}

# Grupos de conflicto: no se pueden inyectar dos violaciones del mismo grupo a la vez
GRUPOS_MUTUAMENTE_EXCLUYENTES = [
    {"margin.inner.too_small", "margin.inner.too_large"},
    {"margin.outer.too_small", "margin.outer.too_large"},
    {"margin.top.too_small", "margin.top.too_large"},
    {"margin.bottom.too_small", "margin.bottom.too_large"},
    {"line_spacing.too_small", "line_spacing.too_large"},
    {"structure.presentation.order.wrong", "structure.presentation.title_page.missing"},
    {"structure.body.order.wrong", "structure.body.introduction.missing", "structure.body.conclusions.missing"},
    {"numbering.preliminary.wrong_style", "numbering.preliminary.wrong_position"},
    {"numbering.main.wrong_style", "numbering.main.wrong_position"}
]


def seleccionar_fallas(
    k_min: int = 1,
    k_max: int = 2,
    pass_prob: float = 0.15,
    seed: Optional[int] = None
) -> List[Dict[str, Any]]:
    """
    Selecciona de forma pseudoaleatoria (o determinista con semilla)
    entre k_min y k_max fallas normativas del catálogo sin colisiones lógicas.
    Con probabilidad pass_prob, devuelve lista vacía (caso PASS).
    """
    rng = random.Random(seed) if seed is not None else random.Random()

    # Probabilidad de generar un documento PASS limpio
    if rng.random() < pass_prob:
        return []

    num_fallas = rng.randint(k_min, k_max)
    claves_disponibles = list(CATALOGO_FALLAS.keys())
    rng.shuffle(claves_disponibles)

    seleccionadas: List[str] = []

    for clave in claves_disponibles:
        if len(seleccionadas) >= num_fallas:
            break

        # Verificar si colisiona con algún grupo mutuamente excluyente
        conflicto = False
        for grupo in GRUPOS_MUTUAMENTE_EXCLUYENTES:
            if clave in grupo and any(sel in grupo for sel in seleccionadas):
                conflicto = True
                break

        if not conflicto:
            seleccionadas.append(clave)

    resultado = []
    for clave in seleccionadas:
        info = CATALOGO_FALLAS[clave].copy()
        resultado.append(info)

    return resultado


def fusionar_mutaciones(fallas: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Combina las configuraciones de mutación de varias fallas seleccionadas
    en un único diccionario consolidado para el renderizador PDF.
    """
    config: Dict[str, Any] = {
        "page_size": "LETTER",
        "margin_inner_cm": 3.50,
        "margin_outer_cm": 2.54,
        "margin_top_cm": 2.54,
        "margin_bottom_cm": 2.54,
        "line_spacing": 1.5,
        "title_numbering_visible": False,
        "preliminary_style": "roman",
        "preliminary_position": "bottom_center",
        "main_style": "arabic",
        "main_position": "top_right",
        "macro_order": ["presentation", "body", "final"],
        "omit_sections": [],
        "swap_presentation": None,
        "swap_body": None,
        "swap_final": None
    }

    for f in fallas:
        mut = f.get("mutation", {})
        for k, v in mut.items():
            if k == "omit_sections":
                config["omit_sections"].extend(v)
            else:
                config[k] = v

    return config
