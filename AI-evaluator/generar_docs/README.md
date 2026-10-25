# Generador Probabilístico de Corpus Sintético SEP (UCR)

Módulo generador de tesis sintéticas para la calibración y evaluación de conformidad normativa según los **Artículos 16 y 18 del Sistema de Estudios de Posgrado (SEP)** de la Universidad de Costa Rica.

---

## 🎯 Arquitectura Híbrida

1. **Capa Semántica (Anthropic Claude API):**
   - Genera el contenido temático y la estructura académica en formato JSON estricto (`cliente_llm.py`).
   - Cuenta con sistema de caché en disco (`cache_textos/`) y plantilla sintética académica de respaldo para trabajo offline (`--offline`).
2. **Capa de Control Métrico y Renderizado (ReportLab + PyMuPDF):**
   - Construye el documento PDF con foliación y dimensiones milimétricas exactas (`render_pdf.py`).
   - Inyecta determinísticamente las fallas normativas elegidas por el selector estocástico (`catalogo_fallas.py`).
   - Verifica físicamente el PDF generado con PyMuPDF (`verificador.py`).
3. **Base de Datos de Estado y Ground Truth:**
   - Registra el último ID generado en `state.json` para no tener que pasarlo como argumento manual.
   - Consolida el Ground Truth en un CSV acumulativo (`ground_truth.csv`) y genera un JSON detallado por cada archivo.

---

## 🚀 Uso Rápido

### 1. Generación estándar (Online vía Claude)
Genera el siguiente documento incrementando automáticamente el ID desde `state.json`:
```powershell
python generar_docs.py -n 1
```

### 2. Generar múltiples documentos (Lote)
Genera 5 tesis (ej. de la 10 a la 14) con 1 a 3 fallas por documento:
```powershell
python generar_docs.py -n 5 --k-min 1 --k-max 3
```

### 3. Generación Offline (Gratuita y ultrarrápida)
Usa la plantilla académica de posgrado sin consumir tokens de la API:
```powershell
python generar_docs.py -n 10 --offline
```

### 4. Configurar un tema específico
```powershell
python generar_docs.py -n 1 --topic "Criptografía Post-Cuántica en Infraestructuras Críticas"
```

---

## ⚙️ Parámetros CLI

| Parámetro | Tipo | Por defecto | Descripción |
| :--- | :---: | :---: | :--- |
| `-n`, `--count` | `int` | `1` | Número de documentos a generar en la corrida. |
| `--db` | `str` | `./state.json` | Ruta a la base de datos de estado que guarda el `last_id`. |
| `-o`, `--out-dir` | `str` | `./output` | Carpeta de salida para PDFs y metadatos JSON. |
| `--csv` | `str` | `./ground_truth.csv`| Ruta al CSV acumulativo de Ground Truth. |
| `--pass-prob` | `float` | `0.15` (15%) | Probabilidad de generar un caso limpio de control (PASS). |
| `--k-min` | `int` | `1` | Mínimo de violaciones a inyectar por documento. |
| `--k-max` | `int` | `2` | Máximo de violaciones a inyectar por documento. |
| `--offline` | `flag` | `False` | Ejecuta sin llamar a la API de Anthropic. |
| `--seed` | `int` | `None` | Semilla aleatoria para reproducibilidad determinista. |
| `--topic` | `str` | `None` | Tema personalizado para la tesis generada. |

---

## 📊 Estructura de Salida

- `output/thesis_XXXX.pdf`: Manuscrito PDF compilado (10 a 15 páginas).
- `output/thesis_XXXX.json`: Ficha completa con las violaciones inyectadas, configuración y auditoría geométrica.
- `ground_truth.csv`: Registro tabular acumulativo con las columnas:
  - `file`, `doc_id`, `decision_esperada`, `num_violaciones`, `reglas_violadas`, `violation_ids`, `violation_numeric_ids`, `total_paginas`, `dimensiones_cm`, `detalles`.
- `state.json`: Historial y puntero al último ID generado.
