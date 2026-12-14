# 005. Carga diaria e historial de cambios

Fecha: 2026-12-13 · Estado: aceptada

## Decisiones

**Comando manual, sin programación automática.** Decisión del usuario. `secop diario` se ejecuta a mano, así que Dagster sale del alcance. Si se quisiera automatizar, bastaría con llamar el mismo comando desde cron o un orquestador.

**Pedir desde la última fecha presente en los datos, menos 10 días.** No desde ayer: SECOP publica con retraso. El 2026-12-13 casi no había firmas posteriores al 3 de diciembre. Si el comando no se ejecuta durante semanas, la siguiente carga recupera todo el periodo.

**Pedir por fecha de firma o de actualización.** Los contratos nuevos no tienen fecha de actualización. Los que no tienen firma se comparan siempre.

**Guardar solo lo nuevo y lo distinto.** Cada contrato se compara por hash con su última versión guardada. El margen de 10 días no engorda bronze.

**Construir el historial desde bronze, no con snapshots de dbt.** Bronze conserva todas las versiones, así que el historial se puede borrar y reconstruir. Un snapshot sería la única copia de ese pasado.

## Límites

- El historial empieza el 2026-12-13. Sus fechas indican cuándo lo vio el pipeline, no cuándo ocurrió el cambio.
- Si un contrato cambia dos veces entre dos ejecuciones, solo se ve el último estado.
- Un cambio que no actualice `ultima_actualizacion` no se detecta. Para encontrarlo se hace un backfill con otro `--run-id` (unos 16 minutos y 185 MB).
- Un contrato que desaparece de SECOP se conserva. El comando avisa si los totales no coinciden.
