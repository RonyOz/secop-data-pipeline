# 001. Descargar solo las columnas necesarias

Fecha: 2026-12-13 · Estado: aceptada

## Contexto

Cada contrato trae 95 columnas. Incluyen datos personales (cédulas, domicilios, cuentas bancarias, género) y campos sin relación con las preguntas del proyecto. La mayoría de los proveedores son personas naturales.

## Opciones

| Opción | A favor | En contra |
|---|---|---|
| A. Todas | Nunca falta un dato | Más peso; se guardan datos personales sin uso |
| **B. Solo las necesarias (elegida)** | Liviano; menor exposición de datos personales | Agregar una columna exige volver a descargar |
| C. Todas menos las sensibles | Flexible | Muchas columnas sin uso |

## Decisión

Opción B, elegida por el usuario: 38 columnas sobre contrato, entidad, proveedor, fechas y valores. La lista está en el plan de las etapas 1 y 2.

## Consecuencias

- El crudo no es una copia completa de la fuente, sino una copia fiel de las columnas elegidas.
- Si se agrega una columna después, se obtiene su valor actual, pero no sus valores anteriores.
- El documento y el nombre del proveedor sí se descargan: hacen falta para medir concentración del gasto. La cédula se reemplaza por un código antes de la capa limpia.

## Qué la haría cambiar

Una pregunta nueva que dependa de columnas no guardadas, o la necesidad de auditar el registro original completo.
