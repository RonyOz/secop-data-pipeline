-- Joining the dimensions must not lose or duplicate contracts or money.
with silver as (
    select count(*) as contratos, sum(valor_contrato) as valor
    from {{ ref('contratos_limpios') }}
),

estrella as (
    select count(*) as contratos, sum(valor_contrato) as valor
    from {{ ref('fct_contratos') }}
    join {{ ref('dim_entidad') }} using (entidad_id)
    join {{ ref('dim_proveedor') }} using (proveedor_id)
)

select *
from silver, estrella
where silver.contratos != estrella.contratos or silver.valor != estrella.valor
