# Ingesta histórica

`secop backfill` descarga los contratos firmados desde 2026-01-01 y los que no tienen fecha de firma.

## Flujo

1. Divide el alcance en bloques: uno por mes de firma y uno para los contratos sin firma.
2. Lee cada bloque en páginas de 10.000, continuando después del último `id_contrato`.
3. Escribe las páginas en `data/raw/_tmp/`, donde ninguna consulta las ve.
4. Comprueba que la fuente no cambió durante la descarga y que el conteo coincide.
5. Publica el bloque moviendo su carpeta a `data/raw/contratos/batch=<carga>__<bloque>/`, junto con `_manifest.json`.

## Si se interrumpe

Se repite el mismo comando. Los bloques publicados se omiten y el que quedó a medias se descarta y se descarga de nuevo. No quedan duplicados ni bloques incompletos a la vista.

## Resultado de la carga `hist-2026`

Ejecutada el 2026-12-13 (hora de Colombia).

| Medida | Valor |
|---|---|
| Filas descargadas | 1.088.168 |
| Filas según la fuente | 1.088.168 |
| `id_contrato` repetidos o nulos | 0 |
| Bloques | 13, todos de la misma versión de la fuente |
| Duración | 16 minutos y 26 segundos |
| Tamaño en Parquet | 185 MB |
| Tamaño estimado en JSON | ~1,8 GB (proyectado desde 10.000 filas) |

Los conteos de contratos con valor cero (3.982), con fin anterior al inicio (110) y sin `ultima_actualizacion` (606.862) coinciden con los que la API informó en el perfil.

## Límites conocidos

- El crudo refleja la fuente en el momento de la carga. Los cambios posteriores los traerá la carga diaria.
- Si una carga se interrumpe y se retoma días después, sus bloques pueden venir de versiones distintas de la fuente. El manifiesto registra cuál.
- Retomar una carga en un mes posterior puede repetir contratos, porque el último mes se descarga sin fecha límite. La deduplicación se hace en la limpieza.
- Los archivos contienen nombres y documentos de personas. Deben permanecer en el equipo, fuera de git.
