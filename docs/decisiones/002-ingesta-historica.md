# 002. Paginación por id y almacenamiento en Parquet

Fecha: 2026-12-13 · Estado: aceptada

## Contexto

Hay que descargar cerca de 1,09 millones de contratos por páginas. La fuente reemplaza su tabla completa periódicamente, y eso puede ocurrir durante la descarga.

## Decisiones

**Paginar por último id, no por posición.** Razón del usuario: las posiciones pueden variar con el cambio periódico de la tabla. Exige ordenar por `id_contrato`, que es único, y pedir las páginas en secuencia.

**Guardar en Parquet, no en JSON.** Razón del usuario: el pipeline necesita acceso eficiente y nadie va a leer el JSON a mano. Todos los valores se guardan como texto, para no perder ni interpretar nada en esta capa.

**Reiniciar por mes de firma.** Propuesta de Claude: si algo falla se repite solo ese mes. Reiniciar por página sería más fino, pero mezclaría versiones distintas de la fuente.

## Consecuencias

- Las páginas de un mismo mes no se pueden descargar en paralelo.
- Paginar por id evita saltos y repeticiones por posición, pero no garantiza por sí solo una foto consistente. Por eso se compara la fecha de actualización de la fuente antes y después de cada mes, y se concilian los conteos.
- Se pierde el JSON original. Una auditoría exacta de la respuesta exigiría conservarlo.

## Qué la haría cambiar

Una fuente que entregue archivos completos o un registro de cambios, o un requisito legal de conservar la respuesta original.
