-- How many contracts break each rule.

with reglas as (
    select 'error' as severidad, unnest(errores) as regla, valor_contrato
    from {{ ref('contratos_evaluados') }}
    union all
    select 'advertencia', unnest(advertencias), valor_contrato
    from {{ ref('contratos_evaluados') }}
)

select severidad, regla, count(*) as contratos, sum(valor_contrato) as valor_total
from reglas
group by severidad, regla
