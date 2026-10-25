# AI-Evaluator: Verificador Inteligente y Generador de Tesis SEP (UCR)

Módulo de investigación para la verificación de cumplimiento de formato y estructura de tesis de posgrado del **Sistema de Estudios de Posgrado (SEP) de la Universidad de Costa Rica (UCR)** (Artículos 16 y 18), combinando modelos de lenguaje avanzados (**Claude Opus** vía Anthropic API) con ejecución de herramientas deterministas en tiempo real (**PyMuPDF / ReportLab**).

---

## 📁 Estructura del Módulo

```text
AI-evaluator/
├── prompts/                  # Definición del sistema y normativas UCR
│   ├── prompt_v2.0.md        # ⭐ Prompt ACTIVO del evaluador (rol, catálogo y tolerancias)
│   ├── SEP-RULES.md          # 📖 Guía de especificación normativa de referencia
│   └── archive/              # 📦 Versiones y borradores históricos archivados
│
├── generar_docs/             # Generador probabilístico de tesis sintéticas
│   ├── generar_docs.py       # Script principal de generación CLI
│   ├── render_pdf.py         # Motor de maquetación milimétrica ReportLab
│   ├── catalogo_fallas.py    # Inyector de 32 fallas normativas SEP
│   ├── cliente_llm.py        # Generador de contenido temático académico (Claude)
│   ├── verificador.py        # Validador físico independiente con PyMuPDF
│   ├── state.json            # Base de datos de estado (último ID generado)
│   └── ground_truth.csv      # Registro acumulativo de verdad fundamental
│
└── sep/                      # Motor de evaluación y auditoría con IA
    ├── evaluar_v2.py         # ⭐ Evaluador activo con Prompt Caching y métricas de costo
    ├── evaluar_tesis.py      # Evaluador estándar alternativo
    ├── .env                  # Credenciales de API y variables de entorno
    ├── corpus/               # Carpeta con PDFs de prueba o tesis generadas
    ├── out/                  # Resultados consolidados (YAML, JSON e individuales)
    └── out_v2/               # Salidas y métricas avanzadas (metricas.json)
```

---

## 🔄 Flujo de Trabajo (Pipeline)

```mermaid
flowchart LR
    A[generar_docs.py] -->|Genera tesis sintética| B[(PDFs + Ground Truth)]
    B --> C[sep/evaluar_v2.py]
    D[prompts/prompt_v2.0.md] --> C
    C -->|Tool Calling local| E[PyMuPDF / Python]
    E -->|Mediciones métricas| C
    C --> F[out_v2/output.yaml]
    C --> G[out_v2/metricas.json]
```

1. **Generación (`generar_docs`):** Crea documentos PDF realistas inyectando combinaciones controladas de fallas normativas y registrando la verdad fundamental en `ground_truth.csv`.
2. **Evaluación (`sep`):** Lee cada PDF, consulta el prompt normativo (`prompt_v2.0.md`) y utiliza a Claude Opus para emitir un veredicto (`PASS` o `FAIL`).
3. **Inspección Determinista (Tool Calling):** Si Claude tiene dudas sobre márgenes, folios o espaciado, genera código Python sobre la marcha (`ejecutar_script_python`) que se ejecuta localmente con `pymupdf` para medir distancias en centímetros exactos.
4. **Consolidación de Resultados:** Guarda un reporte consolidado en YAML/JSON según el contrato de verificación del proyecto y métricas de desempeño detalladas (`metricas.json`).

---

## 🛠️ Requisitos e Instalación

### 1. Entorno de Python
Se requiere **Python 3.10 o 3.11**. Instala las dependencias necesarias:

```bash
pip install pymupdf reportlab requests pyyaml python-dotenv
```

### 2. Configurar Variables de Entorno (`.env`)
Asegúrate de tener un archivo `.env` configurado dentro de `sep/` (y opcionalmente en `generar_docs/` si usas generación online):

```env
# AI-evaluator/sep/.env
ANTHROPIC_API_URL="https://api.anthropic.com/v1/messages"
ANTHROPIC_API_KEY="sk-ant-api03-tu-api-key-aqui"
ANTHROPIC_VERSION="2023-06-01"
ANTHROPIC_MODEL="claude-opus-5-5"
MAX_TOKENS=127000

# Rutas a prompts y reglas
PROMPT_PATH="../prompts/prompt_v2.0.md"
RULES_PATH="../prompts/SEP-RULES.md"

# Optimización de caché (1 = activado, 0 = desactivado)
USAR_CACHE=1
```

---

## 📖 Guía de Ejecución

### Módulo 1: Generación de Tesis Sintéticas (`generar_docs/`)

Navega a la carpeta del generador:
```bash
cd AI-evaluator/generar_docs
```

#### 1. Generación Offline (Recomendada, rápida y sin costo de API):
Usa la plantilla académica de posgrado predefinida sin consumir tokens del LLM:
```powershell
python generar_docs.py -n 5 --offline
```

#### 2. Generación Online (Contenido redactado dinámicamente por Claude):
```powershell
python generar_docs.py -n 1
```

#### 3. Controlar la cantidad de fallas por tesis:
```powershell
# Genera 5 tesis con entre 1 y 3 fallas cada una
python generar_docs.py -n 5 --k-min 1 --k-max 3 --offline

# Genera tesis con 30% de probabilidad de ser un caso limpio sin fallas (PASS)
python generar_docs.py -n 10 --pass-prob 0.30 --offline
```

> **Nota:** El generador incrementa automáticamente el correlativo `thesis_XXXX.pdf` en `state.json` y actualiza `ground_truth.csv`.

---

### Módulo 2: Evaluación de Tesis con IA (`sep/`)

Navega a la carpeta de evaluación:
```bash
cd AI-evaluator/sep
```

#### 1. Evaluar una carpeta completa de PDFs (Procesamiento por lote):
```powershell
python evaluar_v2.py corpus/
```
*Salida en consola limpia en tiempo real:*
```text
[1/9] Evaluando thesis_0010.pdf ... [FAIL] (28.4s, $0.1820)
[2/9] Evaluando thesis_0011.pdf ... [FAIL] (25.1s, $0.1650)
[3/9] Evaluando thesis_0012.pdf ... [PASS] (22.8s, $0.1410)

Proceso completado en 1m 16s. Costo estimado: $0.4880 USD
Resultados: out_v2/output.yaml y out_v2/output.json
Métricas de análisis: out_v2/metricas.json
```

#### 2. Evaluar un archivo PDF individual:
```powershell
python evaluar_v2.py corpus/thesis_0010.pdf
```

#### 3. Modo detallado / Verbose (`-v`):
Permite observar en consola el código Python que Claude genera y ejecuta en tiempo real para medir los márgenes:
```powershell
python evaluar_v2.py corpus/thesis_0010.pdf -v
```

#### 4. Cambiar la ruta de salida personalizada:
```powershell
python evaluar_v2.py corpus/ -o out_mi_experimento/
```

---

## 📊 Archivos de Salida Generados

Al ejecutar la evaluación, se generan automáticamente en `sep/out_v2/`:

1. **`output.yaml` / `output.json` (Consolidado oficial):**
   Cumple estrictamente con el **Verifier Output Contract**:
   ```yaml
   schema_version: '1.0'
   summary:
     total: 9
     passed: 1
     failed: 8
     uncertain: 0
   documents:
     - file: thesis_0010.pdf
       decision: FAIL
       violations:
         - rule: SEP-18-01
           violation_id: numbering.preliminary.wrong_position
           violation_numeric_id: 14
           message: "Los números de página están en la esquina superior derecha..."
           evidence:
             - page: 2
               description: "Folio en y=2.22cm del borde superior..."
   ```

2. **`metricas.json` (Reporte analítico y de costos):**
   * **Tiempos:** Inicio, fin, tiempo total y promedio por archivo.
   * **Decisiones:** Conteo de `passed`, `failed`, tasas de aprobación en porcentaje.
   * **Violaciones:** Conteo agregado por regla (`SEP-18-01`, etc.) y por tipo de falla.
   * **Tokens y Costos:** Tokens de entrada, tokens leídos/escritos en caché, llamadas a herramientas y costo total estimado en USD con el ahorro obtenido gracias a Prompt Caching.
   * **Detalle por archivo:** Páginas, tamaño en KB, tiempo individual y decisión.

3. **`<nombre_pdf>.json`:**
   Copia individual del reporte de cada tesis procesada para inspección rápida sin abrir el consolidado.

---

## 💡 Características Clave

* **Guardado Incremental en Tiempo Real:** Los resultados se persisten en disco inmediatamente después de procesar cada documento. Si interrumpes la ejecución con `Ctrl+C`, el progreso acumulado no se pierde.
* **Prompt Caching:** El *system prompt* y el documento PDF se marcan como efímeros en caché. En revisiones multi-turno con tool calling, el costo de tokens de entrada se reduce en hasta un **95%**.
* **Tolerancias Normativas Exactas:** El evaluador aplica las tolerancias del SEP UCR ($\pm 0.05$ cm en márgenes, distancia $\ge 2.0$ cm del borde para folios, exclusión de anexos en la auditoría métrica).
