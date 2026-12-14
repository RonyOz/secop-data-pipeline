-- Which entities report worse data. Includes quarantined contracts.

select
    entidad_id,
    count(*) as contratos,
    count(*) filter (len(errores) > 0) as con_errores,
    count(*) filter (len(advertencias) > 0) as con_advertencias,
    (count(*) filter (len(errores) > 0 or len(advertencias) > 0))::double / count(*)
        as proporcion_con_problemas
from {{ ref('contratos_evaluados') }}
group by entidad_id
