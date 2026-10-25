# Rule Registry — Sistema de Estudios de Posgrado (SEP)
Version: SEP-v2.0
Scope: Artículos 16 y 18 (Normativa de Presentación y Formato)

---

## SEP-16-01
- **category**: structure
- **source**: Articulo 16
- **description**: La tesis debe constar de tres partes fundamentales: Presentacion, Cuerpo del Trabajo y Parte Final.
- **exceptions**: Ninguna. La macroestructura de tres partes es obligatoria.
- **allowed_values**: PASS, FAIL, UNCERTAIN

---

## SEP-16-02
- **category**: structure
- **source**: Articulo 16, inciso a
- **description**: Requisitos de la Presentacion (front matter). Debe contener en orden: Hoja de titulo, Dedicatoria y agradecimientos, Hoja de aprobacion (con leyenda oficial y seis lineas de firmas), Indice, Resumen en espanol, Lista de tablas, Lista de ilustraciones y figuras, y Lista de abreviaturas.
- **exceptions**:
  1. Hoja en blanco: Es estrictamente OPCIONAL (no afecta la conformidad si no esta presente).
  2. Hoja de titulo: El nombre del candidato es valido con cualquier nombre propio; el ano puede expresarse como ano completo de 4 digitos (ej. 1999, 2021) o con formato siglo (19__).
  3. Resumen en otra lengua: Es estrictamente OPCIONAL (solo se exige si el Comite Asesor lo recomendo).
- **allowed_values**: PASS, FAIL, UNCERTAIN

---

## SEP-16-03
- **category**: structure
- **source**: Articulo 16, inciso b
- **description**: El Cuerpo del Trabajo debe incluir obligatoriamente las tres divisiones principales: Introduccion, Desarrollo del tema y Conclusiones.
- **exceptions**: Ninguna.
- **allowed_values**: PASS, FAIL, UNCERTAIN

---

## SEP-16-04
- **category**: structure
- **source**: Articulo 16, inciso c
- **description**: La Parte Final debe incluir la Bibliografia.
- **exceptions**:
  1. Apendice o anexos: Son estrictamente OPCIONALES (su ausencia no constituye FAIL).
  2. Hoja en blanco final: Es estrictamente OPCIONAL.
- **allowed_values**: PASS, FAIL, UNCERTAIN

---

## SEP-18-01
- **category**: pagination
- **source**: Articulo 18
- **description**: Las paginas de la Presentacion llevan numeros romanos en minuscula centrados a dos centimetros por lo menos del borde inferior. La pagina de titulo no lleva numero visible pero cuenta como la pagina i.
- **exceptions**: Ninguna.
- **allowed_values**: PASS, FAIL, UNCERTAIN

---

## SEP-18-02
- **category**: pagination
- **source**: Articulo 18
- **description**: Para el Cuerpo del Trabajo y la Parte Final se emplean numeros arabigos situados en el angulo superior derecho, a dos centimetros por lo menos de ambos bordes.
- **exceptions**: Ninguna.
- **allowed_values**: PASS, FAIL, UNCERTAIN

---

## SEP-18-03
- **category**: formatting
- **source**: Articulo 18
- **description**: Margenes de pagina. En formato fisico/encuadernado el margen interno es de 3.5 cm y los demas margenes de 2.5 a 3.0 cm. En tesis de una sola cara el margen interno es el izquierdo; en doble cara alterna entre izquierda y derecha.
- **exceptions**:
  1. Tesis digitales (evaluacion sobre PDF): Se admiten margenes simetricos e iguales en todos sus bordes (entre 2.5 y 3.5 cm) debido a la naturaleza digital del documento.
- **allowed_values**: PASS, FAIL, UNCERTAIN

---

## SEP-18-04
- **category**: formatting
- **source**: Articulo 18
- **description**: Interlineado y espaciado del texto. El texto general debe mantener un espaciado consistente a 1.5 lineas (espacio y medio) o a 2.0 lineas (doble espacio).
- **exceptions**:
  1. Ambos valores (1.5 o 2.0) son plenamente validos, pero debe mantenerse unicamente uno de ellos de forma consistente a lo largo del cuerpo del trabajo (no combinarlos de forma erratica).
- **allowed_values**: PASS, FAIL, UNCERTAIN

---

## SEP-18-05
- **category**: formatting
- **source**: Articulo 18
- **description**: Dimensiones del papel. El tamano de pagina debe corresponder al estandar Carta (Letter / 8.5 x 11 pulgadas).
- **exceptions**:
  1. Calidad del papel: El requisito reglamentario de "calidad de conservacion y no papel periodico" aplica exclusivamente a copias fisicas impresas; por ende se ignora por completo en la evaluacion digital.
  2. Dimensiones: La referencia reglamentaria de 21 x 28 cm se interpreta de forma equivalente al tamano Carta comercial estandar.
- **allowed_values**: PASS, FAIL, UNCERTAIN
