import os
import re
import sys
import json
import time
import queue
import base64
import argparse
import threading
import subprocess
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

# Asegurar codificación UTF-8 en consolas Windows
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import requests
import yaml
import pymupdf

# Cargar variables de entorno (.env)
load_dotenv()

ANTHROPIC_API_URL = os.getenv(
    "ANTHROPIC_API_URL",
    "https://api.anthropic.com/v1/messages"
)
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
ANTHROPIC_VERSION = os.getenv("ANTHROPIC_VERSION", "2023-06-01")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-opus-5-5")
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "127000"))

# Ruta al archivo de prompt (configurable por variable o entorno)
PROMPT_PATH = os.getenv("PROMPT_PATH", "../prompts/prompt_v3.0.md")

# ---------------------------------------------------------------------------
# PROMPT CACHING
# El PDF y el system prompt se marcan con cache_control. En la 1ra iteración
# de cada PDF se escriben en caché (1.25x precio de entrada); en las
# iteraciones siguientes se leen de caché (0.05x en Opus 5.5).
# La caché dura 5 minutos y se renueva con cada lectura.
# ---------------------------------------------------------------------------
USAR_CACHE = os.getenv("USAR_CACHE", "1") == "1"
CACHE_CONTROL = {"type": "ephemeral"}

# Precios en USD por millón de tokens (Claude Opus 5.5, tarifa estándar)
PRECIO_INPUT = float(os.getenv("PRECIO_INPUT", "4.00"))
PRECIO_OUTPUT = float(os.getenv("PRECIO_OUTPUT", "20.00"))
PRECIO_CACHE_WRITE = float(os.getenv("PRECIO_CACHE_WRITE", "5.00"))   # escritura 5 min
PRECIO_CACHE_READ = float(os.getenv("PRECIO_CACHE_READ", "0.20"))     # lectura


def calcular_costo(input_tok: int, output_tok: int, cache_write: int, cache_read: int) -> float:
    """Costo estimado en USD según las tarifas configuradas."""
    return round(
        (input_tok * PRECIO_INPUT
         + output_tok * PRECIO_OUTPUT
         + cache_write * PRECIO_CACHE_WRITE
         + cache_read * PRECIO_CACHE_READ) / 1_000_000,
        4
    )


# Definición de herramientas dinámicas (Tool Use)
TOOLS = [
    {
        "name": "ejecutar_script_python",
        "description": (
            "Ejecuta código Python en el entorno local para inspeccionar el archivo PDF "
            "(puedes importar y usar pymupdf / fitz u otras librerías para medir dimensiones de páginas, "
            "bounding boxes de texto en centímetros, márgenes de cualquier página, conteo de líneas, etc.). "
            "Devuelve la salida en stdout. Úsalo para validar con precisión matemática cualquier regla métrica."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "codigo": {
                    "type": "string",
                    "description": "Código Python a ejecutar. Asegúrate de imprimir (print) los resultados que necesites analizar."
                }
            },
            "required": ["codigo"]
        }
    }
]


def obtener_prompt(prompt_ruta: str = None) -> str:
    """
    Carga el contenido del archivo de prompt (por defecto prompts/prompt_v3.0.md).
    Busca en la ruta especificada, en relación al script o al workspace.
    """
    ruta_str = prompt_ruta or PROMPT_PATH
    base_dir = Path(__file__).resolve().parent
    workspace_dir = base_dir.parent

    candidatos = [
        Path(ruta_str),
        base_dir / ruta_str,
        workspace_dir / ruta_str,
        workspace_dir / "prompts" / "prompt_v3.0.md",
        base_dir.parent / "prompts" / "prompt_v3.0.md",
        workspace_dir / "prompt_v3.0.md",
        Path("prompts/prompt_v3.0.md"),
        Path("prompt_v3.0.md"),
        workspace_dir / "prompts" / "prompt_v2.0.md",
        base_dir.parent / "prompts" / "prompt_v2.0.md",
        Path("prompts/prompt_v2.0.md"),
        Path("investigacion/InvCC-FormatoSEP/AI-evaluator/prompts/prompt_v3.0.md"),
    ]

    for c in candidatos:
        if c.exists() and c.is_file():
            return c.read_text(encoding="utf-8").strip()

    raise FileNotFoundError(
        f"No se encontró el archivo de prompt en las rutas evaluadas: {[str(c) for c in candidatos]}"
    )


def _mover_breakpoint_conversacion(messages: list, bloque_anterior):
    """
    Coloca un cache_control en el último bloque del último mensaje 'user'
    (normalmente el tool_result más reciente) y lo quita del anterior.
    Así el historial acumulado (respuestas + resultados de herramientas)
    también se lee de caché en la siguiente iteración.
    Límite de la API: 4 breakpoints. Aquí se usan máximo 3:
    system, PDF y este breakpoint móvil.
    """
    if bloque_anterior is not None:
        bloque_anterior.pop("cache_control", None)

    ultimo = messages[-1]
    if ultimo.get("role") != "user" or not isinstance(ultimo.get("content"), list):
        return None
    bloque = ultimo["content"][-1]
    if bloque.get("type") == "document":
        return None  # el PDF ya tiene su propio breakpoint fijo
    bloque["cache_control"] = CACHE_CONTROL
    return bloque


def evaluar_documento(
    pdf_path: str,
    system_prompt: str = None,
    prompt_path: str = None,
    verbose: bool = False,
    lock_consola: threading.Lock = None,
    tag_hilo: str = ""
) -> tuple:
    """
    Evalúa un PDF contra el prompt SEP usando Anthropic API y ejecución local de Python.
    Retorna una tupla (parsed_data, stats_dict).
    """
    file_path = Path(pdf_path).resolve()
    if not file_path.exists() or not file_path.is_file():
        raise FileNotFoundError(f"No se encontró el archivo: {file_path}")

    if not ANTHROPIC_API_KEY:
        raise ValueError("No se configuró ANTHROPIC_API_KEY en las variables de entorno.")

    headers = {
        "x-api-key": ANTHROPIC_API_KEY,
        "anthropic-version": ANTHROPIC_VERSION,
        "content-type": "application/json"
    }

    prompt_base = system_prompt or obtener_prompt(prompt_path)

    # Instrucción GENÉRICA (sin el nombre del archivo) para que el system prompt
    # sea idéntico byte a byte entre PDFs y su caché se reutilice entre documentos.
    instruccion_herramienta = (
        "\n\n---\n"
        "# HERRAMIENTA DISPONIBLE: ejecutar_script_python\n"
        "Tienes acceso a la herramienta `ejecutar_script_python` para inspeccionar el archivo PDF adjunto. "
        "Si requieres ejecutar código, el archivo está disponible directamente en el directorio de trabajo "
        "con el nombre indicado en el mensaje del usuario (por ejemplo: `import pymupdf; d = pymupdf.open('<archivo>.pdf')`).\n"
        "Puedes generar y ejecutar código Python en tiempo real "
        "para medir con precisión matemática milimétrica cualquier margen, caja de texto, folio, relación de aspecto "
        "o tamaño de página antes de emitir tu veredicto final. Si tienes dudas en una medición visual, ejecuta código "
        "para resolver la incertidumbre de forma determinista."
    )
    prompt_con_herramienta = prompt_base + instruccion_herramienta

    # System como bloque con cache_control (cachea tools + system)
    system_blocks = [{"type": "text", "text": prompt_con_herramienta}]
    if USAR_CACHE:
        system_blocks[0]["cache_control"] = CACHE_CONTROL

    with open(file_path, "rb") as f:
        pdf_b64 = base64.b64encode(f.read()).decode("utf-8")

    # Bloque del PDF con cache_control: se cobra completo solo en la 1ra iteración
    documento_block = {
        "type": "document",
        "source": {
            "type": "base64",
            "media_type": "application/pdf",
            "data": pdf_b64
        }
    }
    if USAR_CACHE:
        documento_block["cache_control"] = CACHE_CONTROL

    content_payload = [
        documento_block,
        {
            "type": "text",
            "text": (
                f"Evalúa el archivo PDF adjunto ({file_path.name}) conforme al alcance y criterios del prompt. "
                "Recuerda que los Anexos y Apéndices (páginas posteriores a la Bibliografía que contienen papers o artículos) "
                "quedan completamente excluidos e ignorados de la auditoría de márgenes e interlineado.\n"
                f"Tienes la herramienta `ejecutar_script_python` disponible si necesitas ejecutar código para medir "
                f"o inspeccionar con certeza matemática cualquier página del archivo usando `{file_path.name}`.\n\n"
                "Genera ÚNICAMENTE la salida final en bloque YAML (```yaml) según el Verifier Output Contract especificado."
            )
        }
    ]

    # Ventana de contexto NUEVA por PDF: este historial vive solo durante
    # la evaluación de este documento y se descarta al retornar.
    messages = [
        {
            "role": "user",
            "content": content_payload
        }
    ]

    # Bucle conversacional con soporte de Tool Calling dinámico
    max_iteraciones = 10
    iteracion = 0
    final_response_data = None
    total_input_tokens = 0
    total_output_tokens = 0
    total_cache_write = 0
    total_cache_read = 0
    tool_calls_count = 0
    bloque_breakpoint_movil = None

    while iteracion < max_iteraciones:
        iteracion += 1

        if USAR_CACHE and iteracion > 1:
            bloque_breakpoint_movil = _mover_breakpoint_conversacion(messages, bloque_breakpoint_movil)

        payload = {
            "model": ANTHROPIC_MODEL,
            "max_tokens": MAX_TOKENS,
            "system": system_blocks,
            "tools": TOOLS,
            "messages": messages
        }

        # Envío HTTP con reintentos automáticos ante desconexión o sobrecarga
        max_reintentos_red = 4
        response = None
        for intento_red in range(1, max_reintentos_red + 1):
            try:
                response = requests.post(
                    ANTHROPIC_API_URL,
                    headers=headers,
                    json=payload,
                    timeout=300
                )
                if response.status_code in [429, 529, 500, 502, 503, 504]:
                    if intento_red == max_reintentos_red:
                        raise RuntimeError(
                            f"Error en Anthropic API tras {max_reintentos_red} intentos (HTTP {response.status_code}): {response.text}"
                        )
                    espera = intento_red * 5
                    if verbose:
                        print(f"      {tag_hilo}[Reintento {intento_red}/{max_reintentos_red}] HTTP {response.status_code}. Reintentando en {espera}s...", flush=True)
                    time.sleep(espera)
                    continue
                break
            except (requests.exceptions.ConnectionError, requests.exceptions.Timeout, requests.exceptions.ChunkedEncodingError) as e_red:
                if intento_red == max_reintentos_red:
                    raise e_red
                espera = intento_red * 5
                if verbose:
                    print(f"      {tag_hilo}[Reintento {intento_red}/{max_reintentos_red}] Corte de red ({e_red.__class__.__name__}). Reintentando en {espera}s...", flush=True)
                time.sleep(espera)

        if response is None or response.status_code != 200:
            status_txt = response.status_code if response else "N/A"
            body_txt = response.text if response else "Sin respuesta"
            raise RuntimeError(
                f"Error en Anthropic API (HTTP {status_txt}): {body_txt}"
            )

        response_data = response.json()
        final_response_data = response_data
        stop_reason = response_data.get("stop_reason")
        content_blocks = response_data.get("content", [])

        # Acumular uso de tokens (con caché, input_tokens ya NO incluye lo cacheado)
        usage = response_data.get("usage", {})
        it_in = usage.get("input_tokens", 0) or 0
        it_out = usage.get("output_tokens", 0) or 0
        it_cw = usage.get("cache_creation_input_tokens", 0) or 0
        it_cr = usage.get("cache_read_input_tokens", 0) or 0
        total_input_tokens += it_in
        total_output_tokens += it_out
        total_cache_write += it_cw
        total_cache_read += it_cr

        if verbose:
            msg_iter = (
                f"\n      {tag_hilo}[Iter {iteracion}] input={it_in} cache_write={it_cw} "
                f"cache_read={it_cr} output={it_out}"
            )
            if lock_consola:
                with lock_consola:
                    print(msg_iter, flush=True)
            else:
                print(msg_iter, flush=True)

        # Agregar respuesta del asistente al historial de mensajes
        messages.append({"role": "assistant", "content": content_blocks})

        if stop_reason == "max_tokens":
            raise RuntimeError(
                f"La respuesta fue truncada porque alcanzó el límite de MAX_TOKENS ({MAX_TOKENS})."
            )

        # Si el modelo solicitó ejecutar herramientas (tool_use)
        tool_use_blocks = [b for b in content_blocks if b.get("type") == "tool_use"]
        if stop_reason == "tool_use" and tool_use_blocks:
            tool_calls_count += len(tool_use_blocks)
            tool_results = []
            for tu in tool_use_blocks:
                tool_name = tu.get("name")
                tool_input = tu.get("input", {})
                tool_id = tu.get("id")

                if tool_name == "ejecutar_script_python":
                    codigo = tool_input.get("codigo", "")
                    if verbose:
                        call_msg = f"      {tag_hilo}[Tool Call] Ejecutando código de inspección..."
                        if lock_consola:
                            with lock_consola:
                                print(call_msg, flush=True)
                        else:
                            print(call_msg, flush=True)

                    # Ejecutar en el subproceso de Python
                    try:
                        proc = subprocess.run(
                            [sys.executable, "-c", codigo],
                            cwd=str(file_path.parent),
                            capture_output=True,
                            text=True,
                            timeout=60
                        )
                        salida = proc.stdout
                        if proc.stderr:
                            salida += f"\nSTDERR:\n{proc.stderr}"
                        if not salida.strip():
                            salida = "(El script ejecutó con código 0 sin salida en stdout)"
                    except subprocess.TimeoutExpired:
                        salida = "Error: La ejecución del script excedió el tiempo límite de 60 segundos."
                    except Exception as e_proc:
                        salida = f"Error al ejecutar el script: {e_proc}"

                    if verbose:
                        preview_salida = salida.strip().replace("\n", " ")[:120]
                        out_msg = f"      {tag_hilo}[Tool Output] {preview_salida}..."
                        if lock_consola:
                            with lock_consola:
                                print(out_msg, flush=True)
                        else:
                            print(out_msg, flush=True)

                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": tool_id,
                        "content": salida.strip()
                    })
                else:
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": tool_id,
                        "content": f"Herramienta desconocida: {tool_name}",
                        "is_error": True
                    })

            messages.append({"role": "user", "content": tool_results})
            continue

        # Si el modelo terminó normalmente (end_turn)
        break

    # Extraer el texto final de la respuesta
    content_blocks = final_response_data.get("content", [])
    text_blocks = [b.get("text", "") for b in content_blocks if b.get("type") == "text"]
    raw_response = "\n".join(text_blocks).strip()

    # Extracción del bloque YAML o JSON
    clean_str = raw_response
    code_match = re.search(r"```(?:yaml|json)?\s*([\s\S]*?)\s*```", raw_response)
    if code_match:
        clean_str = code_match.group(1).strip()

    def _reparar_unquoted_colons_yaml(txt: str) -> str:
        def repl(m):
            prefix = m.group(1)
            val = m.group(2).strip()
            if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")) or val.startswith('|') or val.startswith('>'):
                return m.group(0)
            val_clean = val.replace('"', '\\"')
            return f'{prefix}"{val_clean}"'
        return re.sub(r'^(\s*(?:message|description)\s*:\s*)(.+)$', repl, txt, flags=re.MULTILINE)

    try:
        parsed_data = yaml.safe_load(clean_str)
    except Exception as e_yaml:
        try:
            reparado = _reparar_unquoted_colons_yaml(clean_str)
            parsed_data = yaml.safe_load(reparado)
        except Exception:
            try:
                parsed_data = json.loads(clean_str)
            except Exception as e_json:
                raise RuntimeError(
                    f"Error al decodificar la respuesta (ni YAML ni JSON válido):\n"
                    f"YAML error: {e_yaml}\nJSON error: {e_json}\n"
                    f"Respuesta del modelo:\n{clean_str[:800]}..."
                )

    stats = {
        "input_tokens": total_input_tokens,
        "output_tokens": total_output_tokens,
        "cache_write_tokens": total_cache_write,
        "cache_read_tokens": total_cache_read,
        "costo_usd": calcular_costo(
            total_input_tokens, total_output_tokens, total_cache_write, total_cache_read
        ),
        "tool_calls": tool_calls_count,
        "iteraciones": iteracion
    }

    return parsed_data, stats


def _upsert_doc(docs_list: list, doc_item: dict):
    """Actualiza un documento si ya existe por nombre de archivo o lo agrega."""
    for i, d in enumerate(docs_list):
        if d.get("file") == doc_item.get("file"):
            docs_list[i] = doc_item
            return
    docs_list.append(doc_item)


def _upsert_met(met_list: list, met_item: dict):
    """Actualiza una métrica si ya existe por nombre de archivo o la agrega."""
    for i, m in enumerate(met_list):
        if m.get("archivo") == met_item.get("archivo"):
            met_list[i] = met_item
            return
    met_list.append(met_item)


def formatear_duracion(segundos: float) -> str:
    """Convierte segundos en representación legible (e.g. '2m 15s' o '45.2s')."""
    segs_int = int(segundos)
    horas = segs_int // 3600
    minutos = (segs_int % 3600) // 60
    resto_segs = segs_int % 60
    if horas > 0:
        return f"{horas}h {minutos}m {resto_segs}s"
    elif minutos > 0:
        return f"{minutos}m {resto_segs}s"
    else:
        return f"{segundos:.1f}s"


def _tokens_doc(doc_stats: dict) -> dict:
    """Bloque de tokens/costo por documento para metricas.json."""
    return {
        "input": doc_stats.get("input_tokens", 0),
        "output": doc_stats.get("output_tokens", 0),
        "cache_write": doc_stats.get("cache_write_tokens", 0),
        "cache_read": doc_stats.get("cache_read_tokens", 0),
        "costo_usd": doc_stats.get("costo_usd", 0.0)
    }


def normalizar_hallazgo_v12(h: dict) -> dict:
    """Normaliza un finding al Verifier Output Contract v1.2."""
    violation_id = h.get("violation_id")
    rule_actual = str(h.get("rule", "")).strip().lower()

    # Mapeo estricto a las 5 categorías enum del contrato oficial
    if violation_id and isinstance(violation_id, str):
        prefix = violation_id.split(".")[0].strip().lower()
        if prefix == "page_size":
            rule_cat = "page_size"
        elif prefix == "margin":
            rule_cat = "margin"
        elif prefix == "line_spacing":
            rule_cat = "line_spacing"
        elif prefix == "numbering":
            rule_cat = "page_numbering"
        elif prefix == "structure":
            rule_cat = "document_structure"
        else:
            rule_cat = "document_structure"
    else:
        if "page_size" in rule_actual or "18-05" in rule_actual or "papel" in rule_actual:
            rule_cat = "page_size"
        elif "margin" in rule_actual or "18-03" in rule_actual:
            rule_cat = "margin"
        elif "line_spacing" in rule_actual or "spacing" in rule_actual or "interlineado" in rule_actual or "18-04" in rule_actual:
            rule_cat = "line_spacing"
        elif "numbering" in rule_actual or "paginacion" in rule_actual or "folio" in rule_actual or "18-01" in rule_actual or "18-02" in rule_actual:
            rule_cat = "page_numbering"
        else:
            rule_cat = "document_structure"

    evidence_raw = h.get("evidence", [])
    evidence_norm = []
    if isinstance(evidence_raw, list):
        for ev in evidence_raw:
            if isinstance(ev, dict):
                evidence_norm.append({
                    "page": ev.get("page"),
                    "logical_page": ev.get("logical_page", None),
                    "description": ev.get("description", "")
                })

    return {
        "rule": rule_cat,
        "violation_id": h.get("violation_id"),
        "violation_numeric_id": h.get("violation_numeric_id"),
        "message": h.get("message", ""),
        "evidence": evidence_norm
    }


def normalizar_documento_v12(doc: dict, file_name: str) -> dict:
    """Garantiza que el documento cumpla el Verifier Output Contract v1.2."""
    viols_raw = doc.get("violations", [])
    viols = [normalizar_hallazgo_v12(v) for v in viols_raw if isinstance(v, dict)] if isinstance(viols_raw, list) else []

    uncs_raw = doc.get("uncertainties", [])
    uncs = [normalizar_hallazgo_v12(u) for u in uncs_raw if isinstance(u, dict)] if isinstance(uncs_raw, list) else []

    # Decisión según orden reglamentario
    if viols:
        decision = "FAIL"
    elif uncs:
        decision = "UNCERTAIN"
    else:
        decision = "PASS"

    return {
        "file": file_name,
        "decision": decision,
        "violations": viols,
        "uncertainties": uncs
    }


def guardar_consolidado(docs: list, out_target: Path):
    """Guarda el consolidado de documentos ordenados por nombre en YAML y JSON (Contrato v1.2)."""
    docs_ordenados = sorted(docs, key=lambda x: str(x.get("file", "")))
    p_count = sum(1 for d in docs_ordenados if d.get("decision") == "PASS")
    f_count = sum(1 for d in docs_ordenados if d.get("decision") == "FAIL")
    u_count = sum(1 for d in docs_ordenados if d.get("decision") == "UNCERTAIN")

    data = {
        "schema_version": "1.2",
        "summary": {
            "total": len(docs_ordenados),
            "passed": p_count,
            "failed": f_count,
            "uncertain": u_count
        },
        "documents": docs_ordenados
    }

    out_target.parent.mkdir(parents=True, exist_ok=True)
    with open(out_target, "w", encoding="utf-8") as f_y:
        yaml.dump(data, f_y, allow_unicode=True, sort_keys=False)
    with open(out_target.with_suffix(".json"), "w", encoding="utf-8") as f_j:
        json.dump(data, f_j, indent=2, ensure_ascii=False)


def guardar_metricas(
    metrics_list: list,
    output_metrics_file: Path,
    start_time_total: float,
    total_esperados: int,
    concurrencia_info: dict = None
):
    """Calcula y guarda el reporte consolidado de métricas, tiempos y concurrencia en JSON."""
    now = time.time()
    tiempo_total = round(now - start_time_total, 2)
    procesados = len(metrics_list)

    # Ordenar métricas por nombre de archivo para coherencia
    metrics_ordenadas = sorted(metrics_list, key=lambda x: str(x.get("archivo", "")))

    p_count = sum(1 for m in metrics_ordenadas if m.get("decision") == "PASS")
    f_count = sum(1 for m in metrics_ordenadas if m.get("decision") == "FAIL")
    u_count = sum(1 for m in metrics_ordenadas if m.get("decision") not in ("PASS", "FAIL"))

    tasa_pass = round((p_count / procesados * 100), 2) if procesados else 0.0
    tasa_fail = round((f_count / procesados * 100), 2) if procesados else 0.0

    promedio_tiempo = (
        round(sum(m.get("tiempo_segundos", 0) for m in metrics_ordenadas) / procesados, 2)
        if procesados else 0.0
    )

    conteo_reglas = {}
    conteo_tipos = {}
    total_violaciones = 0
    for m in metrics_ordenadas:
        total_violaciones += m.get("total_violaciones", 0)
        for r in m.get("reglas_violadas", []):
            conteo_reglas[r] = conteo_reglas.get(r, 0) + 1
        for v in m.get("violaciones_detectadas", []):
            conteo_tipos[v] = conteo_tipos.get(v, 0) + 1

    total_in_tok = sum(m.get("tokens", {}).get("input", 0) for m in metrics_ordenadas)
    total_out_tok = sum(m.get("tokens", {}).get("output", 0) for m in metrics_ordenadas)
    total_cw_tok = sum(m.get("tokens", {}).get("cache_write", 0) for m in metrics_ordenadas)
    total_cr_tok = sum(m.get("tokens", {}).get("cache_read", 0) for m in metrics_ordenadas)
    total_tools = sum(m.get("tool_calls", 0) for m in metrics_ordenadas)

    entrada_total = total_in_tok + total_cw_tok + total_cr_tok
    costo_real = calcular_costo(total_in_tok, total_out_tok, total_cw_tok, total_cr_tok)
    costo_sin_cache = calcular_costo(entrada_total, total_out_tok, 0, 0)

    data = {
        "timestamp_inicio": datetime.fromtimestamp(start_time_total).isoformat(),
        "timestamp_actualizacion": datetime.fromtimestamp(now).isoformat(),
        "tiempo_total_segundos": tiempo_total,
        "tiempo_total_formateado": formatear_duracion(tiempo_total),
        "tiempo_promedio_por_archivo_segundos": promedio_tiempo,
        "concurrencia": concurrencia_info or {},
        "total_archivos_carpeta": total_esperados,
        "total_archivos_procesados": procesados,
        "resumen_decisiones": {
            "total": procesados,
            "passed": p_count,
            "failed": f_count,
            "uncertain": u_count,
            "tasa_aprobacion_pct": tasa_pass,
            "tasa_rechazo_pct": tasa_fail
        },
        "estadisticas_violaciones": {
            "total_violaciones_detectadas": total_violaciones,
            "promedio_violaciones_por_archivo": round(total_violaciones / procesados, 2) if procesados else 0.0,
            "conteo_por_regla": dict(sorted(conteo_reglas.items())),
            "conteo_por_tipo_falla": dict(sorted(conteo_tipos.items(), key=lambda x: x[1], reverse=True))
        },
        "consumo_tokens_llm": {
            "modelo": ANTHROPIC_MODEL,
            "cache_activado": USAR_CACHE,
            "total_input_tokens_sin_cache": total_in_tok,
            "total_cache_write_tokens": total_cw_tok,
            "total_cache_read_tokens": total_cr_tok,
            "total_input_tokens": entrada_total,
            "total_output_tokens": total_out_tok,
            "total_tokens": entrada_total + total_out_tok,
            "total_tool_calls": total_tools,
            "costo_estimado_usd": costo_real,
            "costo_equivalente_sin_cache_usd": costo_sin_cache,
            "ahorro_usd": round(costo_sin_cache - costo_real, 4)
        },
        "archivos": metrics_ordenadas
    }

    output_metrics_file.parent.mkdir(parents=True, exist_ok=True)
    with open(output_metrics_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def worker_loop(
    worker_id: int,
    cola_archivos: queue.Queue,
    system_prompt: str,
    args,
    out_dir: Path,
    output_file: Path,
    metricas_file: Path,
    tiempo_inicio_total: float,
    total_archivos: int,
    all_documents: list,
    all_metrics: list,
    lock_escritura: threading.Lock,
    lock_consola: threading.Lock,
    contador_completados: list,
    stop_event: threading.Event,
    concurrencia_info: dict
):
    """
    Bucle de ejecución para cada hilo worker:
    1. Toma atómicamente un PDF de la cola (ningún otro hilo lo toca).
    2. Ejecuta la evaluación completa con Anthropic API.
    3. Normaliza al Verifier Output Contract v1.2 (reglas como enums de categoría).
    4. Con el candado de escritura, guarda incrementalmente sin interferencias.
    """
    tag_hilo = f"[Hilo-{worker_id}] " if concurrencia_info.get("hilos_activos", 1) > 1 else ""

    while not stop_event.is_set():
        try:
            item = cola_archivos.get_nowait()
        except queue.Empty:
            break

        _idx_asignado, pdf_file = item
        t_file_start = time.time()

        paginas_pdf = None
        try:
            with pymupdf.open(pdf_file) as d_pdf:
                paginas_pdf = len(d_pdf)
        except Exception:
            pass
        tamano_kb = round(pdf_file.stat().st_size / 1024, 2)

        try:
            res, doc_stats = evaluar_documento(
                pdf_path=str(pdf_file),
                system_prompt=system_prompt,
                verbose=args.verbose,
                lock_consola=lock_consola,
                tag_hilo=tag_hilo
            )
            t_file_end = time.time()
            file_elapsed = round(t_file_end - t_file_start, 2)
            costo_txt = f"${doc_stats.get('costo_usd', 0):.4f}"

            docs_encontrados = []
            if isinstance(res, dict):
                if "documents" in res and isinstance(res["documents"], list):
                    docs_encontrados = res["documents"]
                elif "file" in res and "decision" in res:
                    docs_encontrados = [res]
                elif "violations" in res or "decision" in res:
                    docs_encontrados = [res]

            if docs_encontrados:
                for raw_doc in docs_encontrados:
                    doc = normalizar_documento_v12(raw_doc, pdf_file.name)
                    decision = doc["decision"]

                    # Guardar copia individual en out/<nombre_pdf>.json
                    indiv_json = out_dir / f"{pdf_file.stem}.json"
                    with open(indiv_json, "w", encoding="utf-8") as f_indiv:
                        json.dump(doc, f_indiv, indent=2, ensure_ascii=False)

                    viols = doc.get("violations", [])
                    metric_entry = {
                        "archivo": pdf_file.name,
                        "hilo_asignado": worker_id,
                        "paginas": paginas_pdf,
                        "tamano_kb": tamano_kb,
                        "tiempo_segundos": file_elapsed,
                        "tiempo_formateado": formatear_duracion(file_elapsed),
                        "decision": decision,
                        "total_violaciones": len(viols),
                        "reglas_violadas": sorted(list({v.get("rule") for v in viols if v.get("rule")})),
                        "violaciones_detectadas": [v.get("violation_id") for v in viols if v.get("violation_id")],
                        "tokens": _tokens_doc(doc_stats),
                        "tool_calls": doc_stats.get("tool_calls", 0),
                        "iteraciones": doc_stats.get("iteraciones", 0)
                    }

                    # CANDADO DE ESCRITURA: Solo un hilo escribe a la vez en disco y memoria compartida
                    with lock_escritura:
                        contador_completados[0] += 1
                        comp = contador_completados[0]
                        _upsert_doc(all_documents, doc)
                        _upsert_met(all_metrics, metric_entry)
                        guardar_consolidado(all_documents, output_file)
                        guardar_metricas(
                            all_metrics,
                            metricas_file,
                            tiempo_inicio_total,
                            total_archivos,
                            concurrencia_info
                        )

                    # CANDADO DE CONSOLA: Impresión limpia sin líneas entrecortadas
                    with lock_consola:
                        print(
                            f"[{comp}/{total_archivos}] {tag_hilo}Evaluando {pdf_file.name} ... [{decision}] ({file_elapsed}s, {costo_txt})",
                            flush=True
                        )
            else:
                doc = normalizar_documento_v12({"file": pdf_file.name, "decision": "UNKNOWN"}, pdf_file.name)
                metric_entry = {
                    "archivo": pdf_file.name,
                    "hilo_asignado": worker_id,
                    "paginas": paginas_pdf,
                    "tamano_kb": tamano_kb,
                    "tiempo_segundos": file_elapsed,
                    "tiempo_formateado": formatear_duracion(file_elapsed),
                    "decision": doc["decision"],
                    "total_violaciones": 0,
                    "reglas_violadas": [],
                    "violaciones_detectadas": [],
                    "tokens": _tokens_doc(doc_stats),
                    "tool_calls": doc_stats.get("tool_calls", 0),
                    "iteraciones": doc_stats.get("iteraciones", 0)
                }
                with lock_escritura:
                    contador_completados[0] += 1
                    comp = contador_completados[0]
                    _upsert_doc(all_documents, doc)
                    _upsert_met(all_metrics, metric_entry)
                    guardar_consolidado(all_documents, output_file)
                    guardar_metricas(
                        all_metrics,
                        metricas_file,
                        tiempo_inicio_total,
                        total_archivos,
                        concurrencia_info
                    )

                with lock_consola:
                    print(
                        f"[{comp}/{total_archivos}] {tag_hilo}Evaluando {pdf_file.name} ... [UNKNOWN] ({file_elapsed}s, {costo_txt})",
                        flush=True
                    )

        except Exception as e:
            t_file_end = time.time()
            file_elapsed = round(t_file_end - t_file_start, 2)
            doc_error = {
                "file": pdf_file.name,
                "decision": "UNCERTAIN",
                "violations": [],
                "uncertainties": [
                    {
                        "rule": "document_structure",
                        "violation_id": None,
                        "violation_numeric_id": None,
                        "message": f"Error durante la evaluación: {str(e)}",
                        "evidence": [
                            {
                                "page": None,
                                "logical_page": None,
                                "description": f"Excepción en ejecución: {str(e)}"
                            }
                        ]
                    }
                ]
            }
            metric_entry = {
                "archivo": pdf_file.name,
                "hilo_asignado": worker_id,
                "paginas": paginas_pdf,
                "tamano_kb": tamano_kb,
                "tiempo_segundos": file_elapsed,
                "tiempo_formateado": formatear_duracion(file_elapsed),
                "decision": "ERROR",
                "total_violaciones": 0,
                "reglas_violadas": [],
                "violaciones_detectadas": [],
                "error": str(e),
                "tokens": _tokens_doc({}),
                "tool_calls": 0,
                "iteraciones": 0
            }
            with lock_escritura:
                contador_completados[0] += 1
                comp = contador_completados[0]
                _upsert_doc(all_documents, doc_error)
                _upsert_met(all_metrics, metric_entry)
                guardar_consolidado(all_documents, output_file)
                guardar_metricas(
                    all_metrics,
                    metricas_file,
                    tiempo_inicio_total,
                    total_archivos,
                    concurrencia_info
                )

            with lock_consola:
                print(
                    f"[{comp}/{total_archivos}] {tag_hilo}Evaluando {pdf_file.name} ... [ERROR: {e}] ({file_elapsed}s)",
                    flush=True
                )
        finally:
            cola_archivos.task_done()


def main():
    parser = argparse.ArgumentParser(
        description="Verificador probabilístico SEP (UCR) v3: Soporte de paralelismo multihilo y selección de cola segura."
    )
    parser.add_argument(
        "target",
        metavar="pdf_o_carpeta",
        type=str,
        help="Ruta a un archivo PDF o a una carpeta con archivos PDF para evaluar."
    )
    parser.add_argument(
        "-o", "--output",
        type=str,
        default=None,
        help="Carpeta o ruta del archivo de salida consolidado (por defecto: out_v3/output.yaml). Si no existe, se crea automáticamente."
    )
    parser.add_argument(
        "-p", "--prompt",
        type=str,
        default=None,
        help="Ruta al archivo de prompt (por defecto: prompts/prompt_v3.0.md)."
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Muestra mensajes detallados de depuración, tool calling y caché."
    )

    # Parámetros de paralelismo
    cpu_sistema = os.cpu_count() or 4
    group_paralelo = parser.add_mutually_exclusive_group()
    group_paralelo.add_argument(
        "--paralelo",
        dest="paralelo",
        action="store_true",
        default=True,
        help=f"Activa la evaluación paralela multihilo (por defecto: activado, detecta {cpu_sistema} hilos en la PC)."
    )
    group_paralelo.add_argument(
        "--secuencial",
        dest="paralelo",
        action="store_false",
        help="Desactiva el paralelismo y procesa archivo por archivo en 1 solo hilo."
    )
    parser.add_argument(
        "-w", "--workers",
        type=int,
        default=None,
        help=f"Número específico de hilos concurrentes a utilizar. Por defecto se usan los hilos lógicos de la CPU ({cpu_sistema})."
    )
    parser.add_argument(
        "--reintentar-fallidos", "--reanudar",
        dest="reintentar_fallidos",
        action="store_true",
        help="Si ya existe un output.yaml en la carpeta de salida, conserva los documentos ya evaluados con éxito y reintenta únicamente los que tuvieron errores de red o ejecución."
    )

    args = parser.parse_args()

    target_path = Path(args.target).resolve()
    if target_path.is_file():
        if target_path.suffix.lower() != ".pdf":
            print(f"Error: El archivo especificado no es un PDF: {target_path}", file=sys.stderr)
            sys.exit(1)
        pdf_files = [target_path]
    elif target_path.is_dir():
        pdf_files = sorted(
            [p for p in target_path.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"]
        )
        if not pdf_files:
            print(f"Error: No se encontraron archivos .pdf en la carpeta: {target_path}", file=sys.stderr)
            sys.exit(1)
    else:
        print(f"Error: No se encontró el archivo o carpeta: {target_path}", file=sys.stderr)
        sys.exit(1)

    # Cargar prompt del sistema una sola vez para todos los documentos
    try:
        system_prompt = obtener_prompt(args.prompt)
    except Exception as e:
        print(f"Error cargando prompt: {e}", file=sys.stderr)
        sys.exit(1)

    # Determinar ruta y carpeta de salida (si no existe, se crea automáticamente)
    base_dir = Path(__file__).resolve().parent
    if not args.output:
        out_dir = base_dir / "out_v3"
        out_dir.mkdir(parents=True, exist_ok=True)
        output_file = out_dir / "output.yaml"
    else:
        out_target = Path(args.output).resolve()
        if out_target.suffix.lower() in [".yaml", ".yml", ".json"]:
            output_file = out_target
            out_dir = out_target.parent
            out_dir.mkdir(parents=True, exist_ok=True)
        else:
            out_dir = out_target
            out_dir.mkdir(parents=True, exist_ok=True)
            output_file = out_dir / "output.yaml"

    total_archivos = len(pdf_files)
    metricas_file = out_dir / "metricas.json"

    # Lógica de reanudación y reintento de fallidos
    all_documents = []
    all_metrics = []
    archivos_a_encolar = pdf_files
    completados_iniciales = 0

    if args.reintentar_fallidos and output_file.exists():
        try:
            with open(output_file, "r", encoding="utf-8") as f_y:
                prev_data = yaml.safe_load(f_y)
                if isinstance(prev_data, dict) and "documents" in prev_data:
                    for d in prev_data["documents"]:
                        uncs = d.get("uncertainties", [])
                        es_error = any("Error durante la evaluación" in str(u.get("message", "")) for u in uncs)
                        if not es_error and d.get("decision") in ["PASS", "FAIL", "UNCERTAIN"]:
                            all_documents.append(d)

            if metricas_file.exists():
                with open(metricas_file, "r", encoding="utf-8") as f_m:
                    prev_m = json.load(f_m)
                    if isinstance(prev_m, dict) and "archivos" in prev_m:
                        for m in prev_m["archivos"]:
                            if m.get("decision") != "ERROR":
                                all_metrics.append(m)

            nombres_listos = {d.get("file") for d in all_documents}
            archivos_a_encolar = [p for p in pdf_files if p.name not in nombres_listos]
            completados_iniciales = len(nombres_listos)
            print(f"\n[Reanudar] Se conservaron {completados_iniciales} documentos previamente evaluados con éxito.")
            print(f"[Reanudar] Reintentando {len(archivos_a_encolar)} archivos pendientes o con error previo.\n", flush=True)

            if not archivos_a_encolar:
                print("Todos los archivos ya están evaluados con éxito. Nada pendiente por reintentar.")
                sys.exit(0)
        except Exception as e_load:
            print(f"[Advertencia] Error al leer archivo previo ({e_load}). Se procesarán todos los archivos.", flush=True)
            all_documents = []
            all_metrics = []
            archivos_a_encolar = pdf_files
            completados_iniciales = 0

    # Configuración de concurrencia y trabajadores
    if not args.paralelo or len(archivos_a_encolar) == 1:
        num_workers = 1
        modo_ejecucion = "Secuencial (1 hilo)"
    else:
        if args.workers is not None and args.workers > 0:
            num_workers = min(len(archivos_a_encolar), args.workers)
        else:
            num_workers = min(len(archivos_a_encolar), cpu_sistema)
        modo_ejecucion = f"Paralelo ({num_workers} hilos activos de {cpu_sistema} detectados en CPU)"

    concurrencia_info = {
        "modo": "paralelo" if num_workers > 1 else "secuencial",
        "hilos_activos": num_workers,
        "hilos_cpu_detectados": cpu_sistema,
        "archivos_por_procesar": total_archivos
    }

    print(f"\n=======================================================")
    print(f"  VERIFICADOR SEP (UCR) v3 - EVALUACIÓN CON IA")
    print(f"=======================================================")
    print(f"  * Modelo:          {ANTHROPIC_MODEL}")
    print(f"  * Prompt Caching:  {'ACTIVADO' if USAR_CACHE else 'DESACTIVADO'}")
    print(f"  * Total PDFs:      {total_archivos} ({len(archivos_a_encolar)} en cola)")
    print(f"  * CPU Hilos:       {cpu_sistema} detectados en la máquina")
    print(f"  * Concurrencia:    {modo_ejecucion}")
    print(f"  * Carpeta salida:  {out_dir}")
    print(f"=======================================================\n", flush=True)

    # 1. Pila / Cola segura de archivos (thread-safe)
    # Ningún hilo procesa un archivo que ya tomó otro hilo.
    cola_archivos = queue.Queue()
    for idx, pdf_path in enumerate(archivos_a_encolar, start=completados_iniciales + 1):
        cola_archivos.put((idx, pdf_path))

    # 2. Candados de sincronización (Locks)
    lock_escritura = threading.Lock()  # Candado para escribir solo uno a la vez en disco/memoria
    lock_consola = threading.Lock()    # Candado para imprimir en terminal de forma limpia

    contador_completados = [completados_iniciales]
    stop_event = threading.Event()
    tiempo_inicio_total = time.time()

    threads = []
    for w_id in range(1, num_workers + 1):
        t = threading.Thread(
            target=worker_loop,
            args=(
                w_id,
                cola_archivos,
                system_prompt,
                args,
                out_dir,
                output_file,
                metricas_file,
                tiempo_inicio_total,
                total_archivos,
                all_documents,
                all_metrics,
                lock_escritura,
                lock_consola,
                contador_completados,
                stop_event,
                concurrencia_info
            ),
            daemon=True
        )
        threads.append(t)
        t.start()

    try:
        # Esperar activamente a que los hilos completen la cola
        while any(t.is_alive() for t in threads):
            time.sleep(0.3)

        for t in threads:
            t.join()

        tiempo_fin_total = time.time()
        guardar_consolidado(all_documents, output_file)
        guardar_metricas(
            all_metrics,
            metricas_file,
            tiempo_inicio_total,
            total_archivos,
            concurrencia_info
        )

        duracion_total_fmt = formatear_duracion(tiempo_fin_total - tiempo_inicio_total)
        costo_total = sum(m.get("tokens", {}).get("costo_usd", 0) for m in all_metrics)

        print(f"\nProceso completado en {duracion_total_fmt}. Costo estimado: ${costo_total:.4f} USD", flush=True)
        print(f"Resultados consolidados: {output_file} y {output_file.with_suffix('.json')}", flush=True)
        print(f"Métricas de análisis:    {metricas_file}\n", flush=True)

    except KeyboardInterrupt:
        stop_event.set()
        with lock_escritura:
            guardar_consolidado(all_documents, output_file)
            guardar_metricas(
                all_metrics,
                metricas_file,
                tiempo_inicio_total,
                total_archivos,
                concurrencia_info
            )
        with lock_consola:
            print(f"\n\n[Interrupción] Se detuvo el proceso. Se guardaron los {len(all_documents)} documentos procesados en: {output_file}", flush=True)
            print(f"Métricas guardadas en: {metricas_file}", flush=True)


if __name__ == "__main__":
    main()
