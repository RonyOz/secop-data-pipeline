-- How much of each entity's signed spending goes to few providers.
-- Contracts with an unknown provider are left out: they cannot be attributed to anyone.

with por_proveedor as (
    select
        entidad_id,
        proveedor_id,
        count(*) as contratos,
        sum(valor_contrato) as valor,
        row_number() over (
            partition by entidad_id order by sum(valor_contrato) desc, proveedor_id
        ) as puesto
    from {{ ref('fct_contratos') }}
    where esta_firmado and proveedor_id != 'DESCONOCIDO'
    group by entidad_id, proveedor_id
)

select
    entidad_id,
    sum(contratos)::bigint as contratos,
    count(*) as proveedores,
    sum(valor)::decimal(38, 2) as valor_total,
    max(case when puesto = 1 then proveedor_id end) as proveedor_principal_id,
    max(case when puesto = 1 then valor end)::decimal(38, 2) as valor_proveedor_principal,
    valor_proveedor_principal::double / nullif(valor_total, 0)::double as participacion_principal,
    sum(case when puesto <= 5 then valor end)::double / nullif(valor_total, 0)::double
        as participacion_top_5
from por_proveedor
group by entidad_id
