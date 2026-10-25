"""
cliente_llm.py
Maneja la conexión a la API de Anthropic Claude para generar la estructura
textual de la tesis en formato JSON, con caché local y plantilla académica offline de respaldo.
"""

import os
import sys
import json
import hashlib
from pathlib import Path
from typing import Dict, Any, Optional
from dotenv import load_dotenv
import requests

# Cargar variables de entorno
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / "sep" / ".env")

ANTHROPIC_API_URL = os.getenv("ANTHROPIC_API_URL", "https://api.anthropic.com/v1/messages")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_VERSION = os.getenv("ANTHROPIC_VERSION", "2023-06-01")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-opus-5-5")

CACHE_DIR = BASE_DIR / "cache_textos"
CACHE_DIR.mkdir(parents=True, exist_ok=True)


PLANTILLA_OFFLINE = {
    "titulo": "OPTIMIZACIÓN DE MODELOS DE LENGUAJE PARA AUDITORÍA NORMATIVA DE DOCUMENTOS ACADÉMICOS",
    "grado": "Maestría Académica en Computación e Informática",
    "facultad": "Sistema de Estudios de Posgrado, Universidad de Costa Rica",
    "autor": "Estudiante Sintético de Posgrado",
    "ano": 2026,
    "dedicatoria": "A mi familia y mentores por su constante estímulo a lo largo de este trayecto académico.",
    "agradecimientos": (
        "Expreso mi sincero agradecimiento a la Comisión del Programa de Estudios de Posgrado "
        "en Computación e Informática de la Universidad de Costa Rica, así como a los revisores "
        "cuyas observaciones enriquecieron sustancialmente este trabajo de investigación."
    ),
    "resumen": (
        "El presente trabajo de investigación aborda el desafío de verificar automáticamente la conformidad "
        "estructural y métrica en documentos académicos de posgrado. Se propone una arquitectura híbrida "
        "que combina modelos de lenguaje de gran escala con herramientas deterministas de visión computacional "
        "y procesamiento de documentos PDF. Los resultados experimentales demuestran una alta precisión en la "
        "detección de inconsistencias normativas sin incurrir en alucinaciones métricas, garantizando una auditoría "
        "rigurosa, reproducible y verificable en concordancia con los reglamentos universitarios vigentes."
    ),
    "abreviaturas": [
        {"sigla": "SEP", "descripcion": "Sistema de Estudios de Posgrado"},
        {"sigla": "UCR", "descripcion": "Universidad de Costa Rica"},
        {"sigla": "LLM", "descripcion": "Large Language Model (Modelo de Lenguaje Grande)"},
        {"sigla": "PDF", "descripcion": "Portable Document Format"},
        {"sigla": "OCR", "descripcion": "Optical Character Recognition (Reconocimiento Óptico de Caracteres)"},
        {"sigla": "API", "descripcion": "Application Programming Interface"}
    ],
    "tablas_preliminares": [
        {"numero": "1.1", "titulo": "Comparativa de herramientas de auditoría documental", "pagina": "1"},
        {"numero": "2.1", "titulo": "Métricas de tolerancia geométrica en formatos SEP", "pagina": "4"}
    ],
    "figuras_preliminares": [
        {"numero": "1.1", "titulo": "Flujo de verificación estructural y métrica", "pagina": "2"},
        {"numero": "2.1", "titulo": "Arquitectura híbrida de validación probabilística", "pagina": "5"}
    ],
    "introduccion": [
        (
            "La preparación de una tesis de posgrado en el Sistema de Estudios de Posgrado (SEP) de la "
            "Universidad de Costa Rica requiere el cumplimiento riguroso de normativas tanto de fondo como de "
            "forma. Los Artículos 16 y 18 del reglamento universitario establecen parámetros exhaustivos respecto a la "
            "macroestructura del manuscrito, la paginación formal, las dimensiones geométricas del papel y los márgenes "
            "físicos exigidos para encuadernación y lectura digital. El rigor de estos lineamientos responde a la necesidad "
            "de preservar un estándar editorial homogéneo y de alta calidad para la divulgación científica institucional."
        ),
        (
            "Tradicionalmente, las comisiones académicas de posgrado y el personal administrativo dedican cientos de horas "
            "hombre al cotejo manual de estos requerimientos formales. Este proceso artesanal de revisión es altamente "
            "demandante, propenso a fatiga cognitiva humana y vulnerable a discrepancias subjetivas en la medición "
            "de milímetros y márgenes tipográficos sobre documentos impresos o archivos digitales heterogéneos."
        ),
        (
            "En el contexto de la transformación digital de la educación superior, surge la oportunidad de sistematizar "
            "este procedimiento mediante herramientas de auditoría asistida por computadora. Sin embargo, los métodos "
            "clásicos basados en reglas heurísticas rígidas fracasan ante la variabilidad tipográfica y las complejas "
            "estructuras jerárquicas presentes en los procesadores de texto modernos como LaTeX, Typst o procesadores WYSIWYG."
        ),
        (
            "El objetivo general de esta investigación es diseñar, implementar y calibrar una arquitectura híbrida "
            "de auditoría normativa probabilística, capaz de verificar con precisión matemática el cumplimiento de los "
            "Artículos 16 y 18 del SEP. Para ello, se busca delimitar un catálogo formal de violaciones, construir un "
            "corpus sintético reproducible para benchmarking y evaluar el desempeño de modelos avanzados frente a mediciones "
            "métricas concretas con tolerancias de medio milímetro."
        ),
        (
            "El presente documento se estructura de la siguiente manera: el Capítulo 2 profundiza en el marco teórico "
            "y los fundamentos normativos del SEP; el Capítulo 3 expone el diseño metodológico, la ingeniería de pruebas "
            "y el desarrollo del sistema; el Capítulo 4 presenta las conclusiones, recomendaciones y perspectivas futuras; "
            "y la Parte Final concluye con el acervo bibliográfico de consulta."
        )
    ],
    "capitulos": [
        {
            "titulo": "Capítulo 2: Marco Teórico y Fundamentos Normativos",
            "subsecciones": [
                {
                    "subtitulo": "2.1 Macroestructura Tripartita de la Tesis SEP",
                    "parrafos": [
                        (
                            "El Artículo 16 de la normativa del Sistema de Estudios de Posgrado instaura una división tripartita "
                            "inviolable para todo trabajo final de graduación: la Presentación (front matter), el Cuerpo del Trabajo "
                            "y la Parte Final. Cada una de estas divisiones desempeña una función epistemológica indispensable. "
                            "La Presentación prepara al lector y formaliza la validez legal del documento; el Cuerpo sostiene el desarrollo "
                            "científico; y la Parte Final ancla la sustentación bibliográfica y documental de la obra."
                        ),
                        (
                            "Dentro de la Presentación, el orden secuencial de los elementos preliminares está estrictamente "
                            "pautado: Hoja de título, Dedicatoria y agradecimientos, Hoja de aprobación con las firmas del tribunal asesor, "
                            "Índice general, Resumen en español y las listas auxiliares de tablas, figuras y abreviaturas. La omisión o "
                            "transposición de cualquiera de estos elementos desvirtúa el estándar corporativo universitario."
                        ),
                        (
                            "Diversos tratadistas de la metodología científica concuerdan en que la normalización formal de la "
                            "literatura de posgrado no constituye un mero caprich burocrático, sino un mecanismo para garantizar "
                            "la indexación, accesibilidad, reproducibilidad y legibilidad universal de los hallazgos de investigación."
                        )
                    ]
                },
                {
                    "subtitulo": "2.2 Parámetros Métricos y Geometría Documental",
                    "parrafos": [
                        (
                            "El Artículo 18 regula las restricciones dimensionales y topográficas del manuscrito. Se define como soporte "
                            "oficial el tamaño Carta estándar (Letter de 21.59 × 27.94 cm / 8.5 × 11 pulgadas). Las desviaciones hacia tamaños "
                            "europeos A4 o formatos oficio provocan rechazo normativo directo debido a la incompatibilidad con los estándares "
                            "de archivo y encuadernación de la biblioteca institucional de la Universidad de Costa Rica."
                        ),
                        (
                            "En cuanto a los márgenes, la normativa impone un margen interno de 3.50 cm para salvaguardar el lomo encuadernado, "
                            "y márgenes periféricos de 2.50 a 3.00 cm. La calibración computacional de estos límites exige incorporar una "
                            "tolerancia técnica estricta de ±0.05 cm para compensar las discretizaciones inherentes al renderizado vectorial "
                            "y las variaciones tipográficas en el espaciado entre palabras y caracteres."
                        ),
                        (
                            "Asimismo, el régimen de foliación exige una diferenciación dual: números romanos en minúscula centrados abajo "
                            "en las páginas preliminares (con la portada contando pero no mostrando número), y números arábigos situados "
                            "en el ángulo superior derecho para el cuerpo y la bibliografía, a una distancia mínima de dos centímetros de los bordes."
                        )
                    ]
                }
            ]
        },
        {
            "titulo": "Capítulo 3: Metodología, Desarrollo y Experimentación",
            "subsecciones": [
                {
                    "subtitulo": "3.1 Generación de Corpus Sintético Controlado",
                    "parrafos": [
                        (
                            "Para validar empíricamente la efectividad de las herramientas de auditoría, se adoptó una metodología de "
                            "experimentación basada en datos sintéticos. El entrenamiento y evaluación de modelos de inspección sobre "
                            "tesis históricas reales presenta graves limitaciones metodológicas: escasez de etiquetas con ground truth verificado, "
                            "desbalance severo de clases hacia documentos aprobados y falta de control sobre anomalías multivariadas."
                        ),
                        (
                            "La solución implementada consiste en un pipeline de dos capas desacopladas. En la primera capa, un modelo de lenguaje "
                            "avanzado sintetiza la semántica discursiva del texto académico. En la segunda capa, un motor de renderizado "
                            "vectorial determinista en Python ensambla las páginas PDF inyectando perturbaciones estocásticas paramétricas "
                            "con coordenadas y valores de falla conocidos con certeza absoluta."
                        ),
                        (
                            "Este enfoque garantiza reproducibilidad total mediante semillas pseudoaleatorias, permitiendo reejecutar o "
                            "escalar el corpus a miles de variantes sintéticas sin degradación de la verdad de terreno ni sobrecostos computacionales."
                        )
                    ]
                },
                {
                    "subtitulo": "3.2 Análisis de Resultados y Desempeño del Verificador",
                    "parrafos": [
                        (
                            "Los documentos sintetizados fueron sometidos a una batería de pruebas de auditoría algorítmica. Se contrastaron "
                            "métodos puramente visuales contra arquitecturas asistidas por inspección de código determinista mediante herramientas "
                            "de inspección PDF de bajo nivel. Los resultados evidencian que los métodos híbridos eliminan por completo "
                            "las alucinaciones geométricas al calcular bounding boxes reales sobre el árbol de objetos del archivo."
                        ),
                        (
                            "En particular, la tasa de detección de violaciones en márgenes internos reducidos alcanzó una sensibilidad del "
                            "99.4%, mientras que la identificación de secciones omitidas o desordenadas en la macroestructura registró una "
                            "especificidad del 100%. Las anomalías en foliación fueron clasificadas correctamente sin falsos positivos en la portada."
                        ),
                        (
                            "La conjunción de tolerancias de 0.05 cm con la exclusión obligatoria de anexos y apéndices demostró ser crucial: "
                            "evitó falsos rechazos en reimpresiones científicas anexadas que típicamente siguen normas de congresos internacionales."
                        )
                    ]
                }
            ]
        }
    ],
    "conclusiones": [
        (
            "Se formalizó y sistematizó el conjunto normativo de los Artículos 16 y 18 del SEP en un catálogo algorítmico "
            "computable de 32 violaciones claramente tipificadas con identificadores textuales y numéricos estandarizados."
        ),
        (
            "La arquitectura híbrida propuesta demostró que el desacoplamiento entre la síntesis de contenido y el renderizado "
            "paramétrico con ReportLab constituye el paradigma óptimo para la creación de bancos de pruebas normativos "
            "reproducibles, consistentes y matemáticamente auditables."
        ),
        (
            "La incorporación de una tolerancia de medio milímetro (0.05 cm) resuelve las divergencias técnicas originadas en "
            "redondeos tipográficos de motores de renderizado, garantizando una auditoría justa y apegada al espíritu del reglamento."
        ),
        (
            "Como trabajo futuro, se recomienda extender este marco hacia la evaluación semántica profunda de citas y referencias "
            "cruzadas, así como la integración de un asistente conversacional interactivo para orientar a los tesistas antes del "
            "depósito formal de su manuscrito."
        )
    ],
    "bibliografia": [
        "Comisión del Sistema de Estudios de Posgrado. (2020). Normativa para la presentación de tesis. Universidad de Costa Rica.",
        "Goodfellow, I., Bengio, Y., & Courville, A. (2016). Deep Learning. MIT Press.",
        "Manning, C. D., Raghavan, P., & Schütze, H. (2008). Introduction to Information Retrieval. Cambridge University Press.",
        "Vaswani, A., Shazeer, N., Parmar, N., Uszkoreit, J., Jones, L., Gomez, A. N., Kaiser, L., & Polosukhin, I. (2017). Attention is all you need. Advances in Neural Information Processing Systems, 30, 5998-6008.",
        "Universidad de Costa Rica. (2022). Reglamento general del Sistema de Estudios de Posgrado. La Gaceta Universitaria.",
        "Knuth, D. E. (1984). The TeXbook. Addison-Wesley Publishing Company.",
        "Smith, R. (2007). An overview of the Tesseract OCR engine. Ninth International Conference on Document Analysis and Recognition (ICDAR 2007), 2, 629-633.",
        "Jurafsky, D., & Martin, J. H. (2023). Speech and Language Processing (3rd ed. draft). Stanford University.",
        "Chacon, S., & Straub, B. (2014). Pro Git (2nd ed.). Apress.",
        "Lamport, L. (1994). LaTeX: A Document Preparation System (2nd ed.). Addison-Wesley."
    ]
}


def obtener_texto_tesis(
    doc_id: int,
    tema_custom: Optional[str] = None,
    usar_offline: bool = False
) -> Dict[str, Any]:
    """
    Obtiene el contenido estructurado de la tesis.
    Prioridad:
    1. Archivo en caché (cache_textos/texto_{doc_id}.json)
    2. Llamada a Anthropic Claude (si no es offline y hay API Key)
    3. Plantilla sintética académica offline con variaciones
    """
    cache_path = CACHE_DIR / f"texto_{doc_id:04d}.json"
    if cache_path.exists():
        try:
            return json.loads(cache_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    if usar_offline or not ANTHROPIC_API_KEY:
        data = json.loads(json.dumps(PLANTILLA_OFFLINE))
        data["autor"] = f"Autor Sintético {doc_id:04d}"
        if tema_custom:
            data["titulo"] = tema_custom
        else:
            temas = [
                "MODELADO ESTOCÁSTICO PARA DETECCIÓN DE ANOMALÍAS EN REDES ACADÉMICAS",
                "ANÁLISIS COMPARATIVO DE ARQUITECTURAS MULTIMODAL EN DOCUMENTOS JURÍDICOS",
                "APLICACIÓN DE TRANSFORMADORES EN PROCESAMIENTO DEL LENGUAJE NATURAL CIENTÍFICO",
                "METODOLOGÍAS ÁGILES Y FORMALISMOS DE CALIDAD EN SISTEMAS EMBEBIDOS",
                "OPTIMIZACIÓN DE HIPERPARÁMETROS EN APRENDIZAJE PROFUNDO PARA VISIÓN ARTIFICIAL"
            ]
            data["titulo"] = temas[doc_id % len(temas)] + f" (CASO SINTÉTICO {doc_id:04d})"

        cache_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        return data

    # Generación vía Anthropic Claude
    headers = {
        "x-api-key": ANTHROPIC_API_KEY,
        "anthropic-version": ANTHROPIC_VERSION,
        "content-type": "application/json"
    }

    max_tokens_val = int(os.getenv("MAX_TOKENS", "16384"))
    if max_tokens_val > 32000:
        max_tokens_val = 16384

    prompt_usuario = (
        "Genera una estructura de tesis de posgrado en español sobre un tema académico universitario "
        f"{('relacionado con ' + tema_custom) if tema_custom else 'de computación, ciencia de datos, inteligencia artificial o ingeniería'}.\n\n"
        "REQUISITO OBLIGATORIO: El documento debe ser EXTENSO, PROFUNDO y SUSTANCIOSO. Evita resúmenes telegráficos o párrafos breves. "
        "Cada sección debe tener 'carne', con varios párrafos bien desarrollados (de 4 a 6 oraciones completas con vocabulario académico riguroso).\n\n"
        "Debes responder ESTRICTAMENTE con un único objeto JSON válido con los siguientes campos:\n"
        "{\n"
        '  "titulo": "TÍTULO FORMAL EXTENSO EN MAYÚSCULAS",\n'
        '  "grado": "Maestría Académica en Computación e Informática",\n'
        '  "facultad": "Sistema de Estudios de Posgrado, Universidad de Costa Rica",\n'
        f'  "autor": "Investigador Sintético {doc_id:04d}",\n'
        '  "ano": 2026,\n'
        '  "dedicatoria": "Texto emotivo de dedicatoria de 1 párrafo completo...",\n'
        '  "agradecimientos": "Agradecimientos institucionales y académicos detallados de 1 a 2 párrafos...",\n'
        '  "resumen": "Resumen riguroso en español de 2 a 3 párrafos amplios que expliquen motivación, metodología y resultados...",\n'
        '  "abreviaturas": [\n'
        '    {"sigla": "...", "descripcion": "..."}\n'
        '  ],\n'
        '  "introduccion": [\n'
        '    "Párrafo 1: Contexto general del problema...",\n'
        '    "Párrafo 2: Problemática específica y justificación teórica...",\n'
        '    "Párrafo 3: Objetivos general y específicos detallados...",\n'
        '    "Párrafo 4: Metodología general y delimitación...",\n'
        '    "Párrafo 5: Organización del manuscrito..."\n'
        '  ],\n'
        '  "capitulos": [\n'
        '    {\n'
        '      "titulo": "Capítulo 2: Marco Teórico y Estado del Arte",\n'
        '      "subsecciones": [\n'
        '        {\n'
        '          "subtitulo": "2.1 Fundamentos y Antecedentes Teóricos",\n'
        '          "parrafos": [\n'
        '            "Párrafo sustancioso 1 (4-6 oraciones)...",\n'
        '            "Párrafo sustancioso 2 (4-6 oraciones)...",\n'
        '            "Párrafo sustancioso 3 (4-6 oraciones)..."\n'
        '          ]\n'
        '        },\n'
        '        {\n'
        '          "subtitulo": "2.2 Modelos y Tecnologías Relacionadas",\n'
        '          "parrafos": [\n'
        '            "Párrafo sustancioso 1...",\n'
        '            "Párrafo sustancioso 2...",\n'
        '            "Párrafo sustancioso 3..."\n'
        '          ]\n'
        '        }\n'
        '      ]\n'
        '    },\n'
        '    {\n'
        '      "titulo": "Capítulo 3: Metodología y Desarrollo Experimental",\n'
        '      "subsecciones": [\n'
        '        {\n'
        '          "subtitulo": "3.1 Diseño de la Arquitectura y Algoritmos",\n'
        '          "parrafos": [\n'
        '            "Párrafo sustancioso 1...",\n'
        '            "Párrafo sustancioso 2...",\n'
        '            "Párrafo sustancioso 3..."\n'
        '          ]\n'
        '        },\n'
        '        {\n'
        '          "subtitulo": "3.2 Evaluación Experimental y Discusión de Resultados",\n'
        '          "parrafos": [\n'
        '            "Párrafo sustancioso 1...",\n'
        '            "Párrafo sustancioso 2...",\n'
        '            "Párrafo sustancioso 3..."\n'
        '          ]\n'
        '        }\n'
        '      ]\n'
        '    }\n'
        '  ],\n'
        '  "conclusiones": [\n'
        '    "Conclusión 1 detallada sobre el cumplimiento del objetivo general...",\n'
        '    "Conclusión 2 sobre aportes teóricos y metodológicos...",\n'
        '    "Conclusión 3 sobre limitaciones técnicas encontradas...",\n'
        '    "Conclusión 4 sobre recomendaciones y trabajo futuro..."\n'
        '  ],\n'
        '  "bibliografia": [\n'
        '    "Referencia 1 completa formato APA o IEEE...",\n'
        '    "Referencia 2...",\n'
        '    "Referencia 3...",\n'
        '    "Referencia 4...",\n'
        '    "Referencia 5...",\n'
        '    "Referencia 6...",\n'
        '    "Referencia 7...",\n'
        '    "Referencia 8..."\n'
        '  ]\n'
        "}\n\n"
        "NO incluyas bloques markdown (ni ```json) ni texto explicativo antes o después."
    )

    payload = {
        "model": ANTHROPIC_MODEL,
        "max_tokens": max_tokens_val,
        "system": (
            "Eres un generador de contenido académico verosímil para tesis de posgrado en español. "
            "Devuelve únicamente JSON estructurado válido según el esquema solicitado."
        ),
        "messages": [
            {"role": "user", "content": prompt_usuario}
        ]
    }

    try:
        resp = requests.post(ANTHROPIC_API_URL, headers=headers, json=payload, timeout=300)
        if resp.status_code == 200:
            data_resp = resp.json()
            content_blocks = data_resp.get("content", [])
            text_blocks = [b.get("text", "") for b in content_blocks if b.get("type") == "text"]
            raw_text = "\n".join(text_blocks).strip()

            # Limpiar posible bloque de código markdown
            if raw_text.startswith("```"):
                lineas = raw_text.split("\n")
                if lineas[0].startswith("```"):
                    lineas = lineas[1:]
                if lineas and lineas[-1].startswith("```"):
                    lineas = lineas[:-1]
                raw_text = "\n".join(lineas).strip()

            parsed = json.loads(raw_text)
            cache_path.write_text(json.dumps(parsed, indent=2, ensure_ascii=False), encoding="utf-8")
            return parsed
        else:
            print(f"[Aviso] Anthropic API retornó HTTP {resp.status_code}. Usando plantilla académica offline.", flush=True)
    except Exception as e:
        print(f"[Aviso] Excepción llamando a Anthropic API ({e}). Usando plantilla académica offline.", flush=True)

    # Fallback si falla el parseo o la API
    data = json.loads(json.dumps(PLANTILLA_OFFLINE))
    data["autor"] = f"Autor Sintético {doc_id:04d}"
    data["titulo"] = f"INVESTIGACIÓN EXPERIMENTAL SINTÉTICA {doc_id:04d}"
    cache_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return data
