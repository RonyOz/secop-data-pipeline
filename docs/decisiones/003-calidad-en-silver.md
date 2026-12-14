# 003. Limpieza y calidad en silver

Fecha: 2026-12-13 · Estado: aceptada · Decidió: Claude, a partir del perfil de los datos

## Decisiones

**Apartar, no borrar ni detener.** Un contrato con un error grave va a `contratos_cuarentena` con el motivo. Detener todo por 126 contratos entre un millón no tendría sentido, y borrarlos ocultaría el problema.

**Dos severidades.** Es *error* lo que hace inservible el dato para sumar o medir tiempos. Es *advertencia* lo raro pero posible, como un valor cero en un préstamo gratuito.

**Valor máximo de 5 billones de pesos.** Los contratos creíbles llegan a 3,4 billones; el siguiente valor es de 8,9 billones y los demás son imposibles, como 577 billones a una persona que recibió 24 millones. El límite está en `dbt/dbt_project.yml`.

**Seudonimizar a las personas con HMAC.** Se usa una clave secreta porque las cédulas son pocas y un hash simple se revierte probándolas todas. Antes se normaliza el documento: `1.000.001`, `1000001.` y `1000001-9` son el mismo proveedor.

**Una tabla y dos vistas.** Solo `contratos_evaluados` guarda datos; `contratos_limpios` y `contratos_cuarentena` son vistas que la filtran.

## Resultado

| | Contratos | Valor total |
|---|---|---|
| Limpios | 1.088.042 | $156,8 billones |
| Cuarentena | 126 | $55.940 billones |

Entre los contratos firmados, apartar los errores baja el total de $1.212 billones a $131,5 billones.

## Límites

- Seudonimizar no es anonimizar: con el `id_contrato` se puede buscar a la persona en SECOP, y el objeto del contrato puede mencionar nombres. La base debe permanecer en el equipo.
- Una persona registrada con NIT se trata como empresa y conserva su nombre.
- Perder o cambiar la clave cambia todos los códigos de proveedor.
- "No aplica" y "No definido" pasan ambos a nulo. La diferencia solo queda en bronze.
- Un valor inflado por debajo del límite no se detecta.
