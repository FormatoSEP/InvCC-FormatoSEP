"""
generar_docs.py
Orquestador principal y CLI para la generación probabilística de tesis sintéticas
del SEP con Ground Truth controlado, foliación precisa y registro acumulativo en CSV.
"""

import sys
import os
import csv
import json
import argparse
from pathlib import Path
from typing import Dict, Any, List

from catalogo_fallas import seleccionar_fallas, fusionar_mutaciones
from cliente_llm import obtener_texto_tesis
from render_pdf import construir_pdf
from verificador import verificar_pdf_sintetico

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "state.json"
DEFAULT_OUTPUT_DIR = BASE_DIR / "output"
DEFAULT_CSV_PATH = BASE_DIR / "ground_truth.csv"


def cargar_estado(db_file: Path) -> Dict[str, Any]:
    """Carga la base de datos de estado (último ID generado)."""
    if db_file.exists():
        try:
            return json.loads(db_file.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"[Aviso] No se pudo leer {db_file}: {e}. Reiniciando estado base.")

    return {
        "last_id": 5,
        "prefix": "thesis",
        "digits": 4,
        "total_generated": 5,
        "history": []
    }


def guardar_estado(db_file: Path, estado: Dict[str, Any]):
    """Persiste el estado actualizado en el archivo JSON."""
    db_file.parent.mkdir(parents=True, exist_ok=True)
    db_file.write_text(json.dumps(estado, indent=2, ensure_ascii=False), encoding="utf-8")


def registrar_en_csv(csv_path: Path, registro: Dict[str, Any]):
    """Añade una fila al archivo CSV acumulativo de Ground Truth."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    existe = csv_path.exists()

    columnas = [
        "file",
        "doc_id",
        "decision_esperada",
        "num_violaciones",
        "reglas_violadas",
        "violation_ids",
        "violation_numeric_ids",
        "total_paginas",
        "dimensiones_cm",
        "detalles"
    ]

    with open(csv_path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columnas)
        if not existe:
            writer.writeheader()
        writer.writerow(registro)


def generar_documento(
    doc_id: int,
    prefix: str,
    digits: int,
    output_dir: Path,
    csv_path: Path,
    k_min: int = 1,
    k_max: int = 2,
    pass_prob: float = 0.15,
    seed: int = None,
    usar_offline: bool = False,
    tema_custom: str = None
) -> Dict[str, Any]:
    """
    Ejecuta el ciclo de vida completo para generar una tesis sintética:
    1. Selección de fallas probabilísticas
    2. Fusión de configuración de mutaciones
    3. Obtención/generación del texto académico vía Claude o caché
    4. Renderizado con ReportLab
    5. Validación física con PyMuPDF
    6. Guardado de JSON individual y CSV
    """
    nombre_base = f"{prefix}_{doc_id:0{digits}d}"
    pdf_filename = f"{nombre_base}.pdf"
    pdf_path = output_dir / pdf_filename
    json_path = output_dir / f"{nombre_base}.json"

    # 1. Selección estocástica de fallas
    seed_doc = seed if seed is not None else (doc_id * 1000 + 42)
    fallas = seleccionar_fallas(k_min=k_min, k_max=k_max, pass_prob=pass_prob, seed=seed_doc)
    decision_esperada = "PASS" if len(fallas) == 0 else "FAIL"

    # 2. Configuración de renderizado
    config_mut = fusionar_mutaciones(fallas)

    # 3. Obtención de texto estructurado
    datos_texto = obtener_texto_tesis(
        doc_id=doc_id,
        tema_custom=tema_custom,
        usar_offline=usar_offline
    )

    # 4. Renderizado PDF
    construir_pdf(datos_texto, config_mut, str(pdf_path))

    # 5. Verificación física con PyMuPDF
    resultado_verif = verificar_pdf_sintetico(str(pdf_path), fallas)

    # 6. Preparar y guardar JSON individual de Ground Truth
    gt_documento = {
        "file": pdf_filename,
        "doc_id": doc_id,
        "decision_esperada": decision_esperada,
        "num_violaciones": len(fallas),
        "total_paginas": resultado_verif["total_paginas"],
        "dimensiones_cm": resultado_verif["tamano_cm"],
        "titulo": datos_texto.get("titulo", ""),
        "autor": datos_texto.get("autor", ""),
        "fallas_inyectadas": fallas,
        "configuracion_render": config_mut,
        "auditoria_verificador": resultado_verif["checklist_fallas"]
    }
    json_path.write_text(json.dumps(gt_documento, indent=2, ensure_ascii=False), encoding="utf-8")

    # 7. Registrar en CSV acumulativo
    reglas_str = ";".join([f.get("rule", "") for f in fallas])
    vids_str = ";".join([f.get("violation_id", "") for f in fallas])
    vnums_str = ";".join([str(f.get("violation_numeric_id", "")) for f in fallas])
    detalles_str = " | ".join([f"{f.get('violation_id')}: {f.get('message')}" for f in fallas]) if fallas else "Documento conforme a normas SEP"

    fila_csv = {
        "file": pdf_filename,
        "doc_id": doc_id,
        "decision_esperada": decision_esperada,
        "num_violaciones": len(fallas),
        "reglas_violadas": reglas_str,
        "violation_ids": vids_str,
        "violation_numeric_ids": vnums_str,
        "total_paginas": resultado_verif["total_paginas"],
        "dimensiones_cm": resultado_verif["tamano_cm"],
        "detalles": detalles_str
    }
    registrar_en_csv(csv_path, fila_csv)

    return gt_documento


def main():
    parser = argparse.ArgumentParser(
        description="Generador probabilístico de tesis sintéticas para evaluación normativa del SEP (UCR)."
    )
    parser.add_argument(
        "-n", "--count",
        type=int,
        default=1,
        help="Cantidad de documentos a generar en esta corrida (por defecto: 1)."
    )
    parser.add_argument(
        "--db",
        type=str,
        default=str(DB_PATH),
        help="Ruta al archivo state.json que actúa como base de datos de IDs."
    )
    parser.add_argument(
        "-o", "--out-dir",
        type=str,
        default=str(DEFAULT_OUTPUT_DIR),
        help="Directorio donde se guardarán los PDFs y JSONs generados."
    )
    parser.add_argument(
        "--csv",
        type=str,
        default=str(DEFAULT_CSV_PATH),
        help="Ruta al archivo CSV acumulativo con el Ground Truth."
    )
    parser.add_argument(
        "--pass-prob",
        type=float,
        default=0.15,
        help="Probabilidad de generar un documento PASS sin violaciones (por defecto: 0.15 = 15%%)."
    )
    parser.add_argument(
        "--k-min",
        type=int,
        default=1,
        help="Cantidad mínima de fallas a inyectar por documento (por defecto: 1)."
    )
    parser.add_argument(
        "--k-max",
        type=int,
        default=2,
        help="Cantidad máxima de fallas a inyectar por documento (por defecto: 2)."
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Usa la plantilla académica offline sin llamar a la API de Anthropic (rápido y gratuito)."
    )
    parser.add_argument(
        "--topic",
        type=str,
        default=None,
        help="Tema personalizado para la tesis (opcional)."
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Semilla aleatoria para reproducibilidad matemática."
    )

    args = parser.parse_args()

    db_path = Path(args.db).resolve()
    output_dir = Path(args.out_dir).resolve()
    csv_path = Path(args.csv).resolve()

    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    # Cargar estado
    estado = cargar_estado(db_path)
    last_id = estado.get("last_id", 0)
    prefix = estado.get("prefix", "thesis")
    digits = estado.get("digits", 4)

    print(f"\n=======================================================", flush=True)
    print(f" GENERADOR PROBABILÍSTICO DE CORPUS SINTÉTICO SEP", flush=True)
    print(f"=======================================================", flush=True)
    print(f"Último ID registrado en base de datos: {last_id}", flush=True)
    print(f"Documentos a generar en esta corrida : {args.count}", flush=True)
    print(f"Rango de IDs a generar                : {last_id + 1} -> {last_id + args.count}", flush=True)
    print(f"Directorio de salida                  : {output_dir}", flush=True)
    print(f"Archivo Ground Truth CSV              : {csv_path}", flush=True)
    print(f"Modo de generación de texto           : {'Offline (Plantilla académica)' if args.offline else 'Online (Anthropic Claude API)'}\n", flush=True)

    generados = []
    for i in range(args.count):
        current_id = last_id + 1 + i
        print(f"[{i + 1}/{args.count}] Generando {prefix}_{current_id:0{digits}d}.pdf ...", flush=True)

        gt = generar_documento(
            doc_id=current_id,
            prefix=prefix,
            digits=digits,
            output_dir=output_dir,
            csv_path=csv_path,
            k_min=args.k_min,
            k_max=args.k_max,
            pass_prob=args.pass_prob,
            seed=(args.seed + i) if args.seed is not None else None,
            usar_offline=args.offline,
            tema_custom=args.topic
        )

        num_violaciones = gt["num_violaciones"]
        decision = gt["decision_esperada"]
        paginas = gt["total_paginas"]
        tamano = gt["dimensiones_cm"]

        if decision == "PASS":
            print(f"      Decisión: [PASS] (0 violaciones, {paginas} págs, {tamano} cm)", flush=True)
        else:
            v_list = ", ".join([f"{v.get('violation_id')} (#{v.get('violation_numeric_id')})" for v in gt["fallas_inyectadas"]])
            print(f"      Decisión: [FAIL] ({num_violaciones} violaciones, {paginas} págs, {tamano} cm)", flush=True)
            print(f"      Fallas inyectadas: {v_list}", flush=True)

        generados.append({
            "id": current_id,
            "file": gt["file"],
            "decision": decision,
            "num_violaciones": num_violaciones
        })

    # Actualizar estado en state.json
    estado["last_id"] = last_id + args.count
    estado["total_generated"] = estado.get("total_generated", 0) + args.count
    if "history" not in estado:
        estado["history"] = []
    estado["history"].extend(generados)

    guardar_estado(db_path, estado)

    print(f"\nGeneración finalizada con éxito.", flush=True)
    print(f"Nuevo último ID registrado en {db_path.name}: {estado['last_id']}", flush=True)
    print(f"Ground Truth CSV actualizado en: {csv_path}\n", flush=True)


if __name__ == "__main__":
    main()
