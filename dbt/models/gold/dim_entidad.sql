-- One row per public entity. If its name changed, the most recent contract wins.
-- Quarantined contracts count here: an entity may have nothing else.

select
    entidad_id,
    entidad_nit as nit,
    entidad_nombre as nombre,
    departamento,
    ciudad,
    orden,
    sector,
    rama
from {{ ref('contratos_evaluados') }}
qualify row_number() over (
    partition by entidad_id order by fecha_firma desc nulls last, id_contrato desc
) = 1
