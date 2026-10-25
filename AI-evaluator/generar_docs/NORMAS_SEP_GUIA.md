# Guía Oficial de Normas SEP (Artículos 16 y 18) y Catálogo de Auditoría

Este documento compila de forma exhaustiva las reglas normativas del Sistema de Estudios de Posgrado (SEP) de la Universidad de Costa Rica evaluadas en este proyecto, su traducción métrica y el catálogo de 32 violaciones formales.

---

## 1. Alcance Normativo

Las reglas evaluadas corresponden a la versión **SEP-v2.0** para los Artículos 16 (Estructura) y 18 (Formato):
- **Habilitadas:** `SEP-16-01`, `SEP-16-02`, `SEP-16-03`, `SEP-16-04`, `SEP-18-01`, `SEP-18-02`, `SEP-18-03`, `SEP-18-04`, `SEP-18-05`.
- **Exclusiones:** `SEP-17-01` (redacción) no se evalúa. Los **Anexos y Apéndices** están totalmente excluidos de auditoría de márgenes e interlineado (son reimpresiones de artículos con formato propio).

---

## 2. Detalle de Reglas

### SEP-16-01: Macroestructura
- **Descripción:** La tesis consta obligatoriamente de tres macropartes en este orden estricto:
  1. Presentación (Preliminares)
  2. Cuerpo del Trabajo
  3. Parte Final
- **Códigos de violación:**
  - `structure.order.wrong` (`17`): Partes fuera de orden.
  - Falta una macroparte completa: violación sin código (`null`, FAIL).

### SEP-16-02: Elementos de la Presentación
- **Descripción:** La Presentación debe incluir, en este orden riguroso:
  1. Hoja de título (Portada oficial SEP/UCR)
  2. Dedicatoria y agradecimientos
  3. Hoja de aprobación oficial (leyenda reglamentaria del SEP y 6 líneas para comisiones/tribunal)
  4. Índice general (Tabla de contenidos)
  5. Resumen en español
  6. Lista de tablas
  7. Lista de figuras e ilustraciones
  8. Lista de abreviaturas
- **Excepciones:** Hoja en blanco es opcional. Resumen en otro idioma es opcional.
- **Códigos de violación:**
  - `structure.presentation.order.wrong` (`18`): Elementos desordenados.
  - `structure.presentation.title_page.missing` (`19`): Falta portada.
  - `structure.presentation.dedication_acknowledgments.missing` (`20`): Falta dedicatoria/agradecimientos.
  - `structure.presentation.approval_page.missing` (`21`): Falta hoja de aprobación.
  - `structure.presentation.table_of_contents.missing` (`22`): Falta índice general.
  - `structure.presentation.spanish_abstract.missing` (`23`): Falta resumen en español.
  - `structure.presentation.list_of_tables.missing` (`24`): Falta lista de tablas.
  - `structure.presentation.list_of_figures.missing` (`25`): Falta lista de figuras.
  - `structure.presentation.list_of_abbreviations.missing` (`26`): Falta lista de abreviaturas.

### SEP-16-03: Cuerpo del Trabajo
- **Descripción:** El Cuerpo debe incluir obligatoriamente:
  1. Introducción
  2. Desarrollo del tema (Capítulos de marco teórico, metodología, resultados)
  3. Conclusiones
- **Códigos de violación:**
  - `structure.body.order.wrong` (`27`): Secciones fuera de orden.
  - `structure.body.introduction.missing` (`28`): Falta introducción.
  - `structure.body.development.missing` (`29`): Falta desarrollo.
  - `structure.body.conclusions.missing` (`30`): Faltan conclusiones.

### SEP-16-04: Parte Final
- **Descripción:** Debe incluir obligatoriamente la Bibliografía.
- **Excepciones:** Anexos y apéndices son opcionales.
- **Códigos de violación:**
  - `structure.final.order.wrong` (`31`): Orden incorrecto.
  - `structure.final.bibliography.missing` (`32`): Falta bibliografía.

---

### SEP-18-01: Foliación de la Presentación (Preliminares)
- **Norma:**
  - Estilo: Números romanos en minúscula (`ii`, `iii`, `iv`, `v`, ...).
  - Posición: Centrados horizontalmente a $\ge 2.0\text{ cm}$ del borde inferior.
  - Portada (Hoja de título): Cuenta como la página `i`, pero **NO debe mostrar ningún número visible**.
- **Códigos de violación:**
  - `numbering.title.visible` (`12`): La portada muestra número.
  - `numbering.preliminary.wrong_style` (`13`): Uso de arábigos (`2`, `3`) u otro estilo en lugar de romanos minúscula.
  - `numbering.preliminary.wrong_position` (`14`): No centrado o a menos de 2 cm del borde inferior.

### SEP-18-02: Foliación del Cuerpo y Parte Final
- **Norma:**
  - Estilo: Números arábigos (`1`, `2`, `3`, ...), iniciando en `1` en la primera página de la Introducción.
  - Posición: Ángulo superior derecho, a $\ge 2.0\text{ cm}$ tanto del borde superior como del borde derecho.
- **Códigos de violación:**
  - `numbering.main.wrong_style` (`16`): Uso de romanos u otro formato no arábigo.
  - `numbering.main.wrong_position` (`15`): Posicionado abajo, centrado, o a $< 2.0\text{ cm}$ de los bordes.

### SEP-18-03: Márgenes de Página
- **Norma:**
  - Margen interno (izquierdo en encuadernación a una cara): **3.50 cm** (con tolerancia estricta de 0.05 cm, se acepta hasta 3.45 cm).
  - Márgenes externos, superior e inferior: **2.50 a 3.00 cm** (con tolerancia de 0.05 cm, se acepta hasta 2.45 cm y hasta 3.55 cm máximo).
  - Ámbito: Aplica a Presentación, Cuerpo y Bibliografía. No aplica a anexos.
- **Códigos de violación:**
  - `margin.inner.too_small` (`2`): Margen interno $< 3.45\text{ cm}$.
  - `margin.inner.too_large` (`3`): Margen interno $> 3.55\text{ cm}$.
  - `margin.outer.too_small` (`4`): Margen externo $< 2.45\text{ cm}$.
  - `margin.outer.too_large` (`5`): Margen externo $> 3.55\text{ cm}$.
  - `margin.top.too_small` (`6`): Margen superior $< 2.45\text{ cm}$.
  - `margin.top.too_large` (`7`): Margen superior $> 3.55\text{ cm}$.
  - `margin.bottom.too_small` (`8`): Margen inferior $< 2.45\text{ cm}$.
  - `margin.bottom.too_large` (`9`): Margen inferior $> 3.55\text{ cm}$.

### SEP-18-04: Interlineado
- **Norma:** Texto corrido del cuerpo a **1.5 o 2.0 líneas**, constante en todo el cuerpo.
- **Códigos de violación:**
  - `line_spacing.too_small` (`10`): Espacio simple o apretado ($\approx 1.0$ a $1.3$).
  - `line_spacing.too_large` (`11`): Espacio excesivo ($\ge 2.2$).
  - Mezcla inconsistente: violación sin código (`null`).

### SEP-18-05: Tamaño del Papel
- **Norma:** Tamaño **Carta estándar (Letter)**: $21.59 \times 27.94\text{ cm}$ ($8.5 \times 11\text{ in}$).
- **Códigos de violación:**
  - `page_size.not_letter` (`1`): Tamaño A4 ($21.00 \times 29.70\text{ cm}$) o cualquier otra dimensión.

---

## 3. Catálogo Completo de 32 Códigos

| violation_id | violation_numeric_id | Regla | Descripción |
| :--- | :---: | :---: | :--- |
| `page_size.not_letter` | 1 | SEP-18-05 | Tamaño de hoja fuera del estándar Carta |
| `margin.inner.too_small` | 2 | SEP-18-03 | Margen interno/izquierdo < 3.45 cm |
| `margin.inner.too_large` | 3 | SEP-18-03 | Margen interno/izquierdo > 3.55 cm |
| `margin.outer.too_small` | 4 | SEP-18-03 | Margen externo/derecho < 2.45 cm |
| `margin.outer.too_large` | 5 | SEP-18-03 | Margen externo/derecho > 3.55 cm |
| `margin.top.too_small` | 6 | SEP-18-03 | Margen superior < 2.45 cm |
| `margin.top.too_large` | 7 | SEP-18-03 | Margen superior > 3.55 cm |
| `margin.bottom.too_small` | 8 | SEP-18-03 | Margen inferior < 2.45 cm |
| `margin.bottom.too_large` | 9 | SEP-18-03 | Margen inferior > 3.55 cm |
| `line_spacing.too_small` | 10 | SEP-18-04 | Interlineado menor a 1.5 líneas |
| `line_spacing.too_large` | 11 | SEP-18-04 | Interlineado mayor a 2.0 líneas |
| `numbering.title.visible` | 12 | SEP-18-01 | Portada muestra folio visible |
| `numbering.preliminary.wrong_style` | 13 | SEP-18-01 | Folio preliminar en arábigos o no romano |
| `numbering.preliminary.wrong_position` | 14 | SEP-18-01 | Folio preliminar no centrado o < 2 cm borde inf |
| `numbering.main.wrong_position` | 15 | SEP-18-02 | Folio cuerpo no en ángulo sup der o < 2 cm |
| `numbering.main.wrong_style` | 16 | SEP-18-02 | Folio cuerpo en romanos o no arábigo |
| `structure.order.wrong` | 17 | SEP-16-01 | Macropartes desordenadas |
| `structure.presentation.order.wrong` | 18 | SEP-16-02 | Preliminares desordenados |
| `structure.presentation.title_page.missing` | 19 | SEP-16-02 | Falta portada |
| `structure.presentation.dedication_acknowledgments.missing` | 20 | SEP-16-02 | Falta dedicatoria y agradecimientos |
| `structure.presentation.approval_page.missing` | 21 | SEP-16-02 | Falta hoja de aprobación con 6 firmas |
| `structure.presentation.table_of_contents.missing` | 22 | SEP-16-02 | Falta índice general |
| `structure.presentation.spanish_abstract.missing` | 23 | SEP-16-02 | Falta resumen en español |
| `structure.presentation.list_of_tables.missing` | 24 | SEP-16-02 | Falta lista de tablas |
| `structure.presentation.list_of_figures.missing` | 25 | SEP-16-02 | Falta lista de figuras |
| `structure.presentation.list_of_abbreviations.missing` | 26 | SEP-16-02 | Falta lista de abreviaturas |
| `structure.body.order.wrong` | 27 | SEP-16-03 | Secciones del cuerpo desordenadas |
| `structure.body.introduction.missing` | 28 | SEP-16-03 | Falta introducción |
| `structure.body.development.missing` | 29 | SEP-16-03 | Falta desarrollo |
| `structure.body.conclusions.missing` | 30 | SEP-16-03 | Faltan conclusiones |
| `structure.final.order.wrong` | 31 | SEP-16-04 | Secciones finales desordenadas |
| `structure.final.bibliography.missing` | 32 | SEP-16-04 | Falta bibliografía |
