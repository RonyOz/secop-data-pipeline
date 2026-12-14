-- Share of signed contracts awarded directly, by number and by value.
-- "Régimen especial" follows its own rules and is not counted as direct contracting.

select
    entidad_id,
    count(*) as contratos,
    count(*) filter (es_contratacion_directa) as contratos_directos,
    sum(valor_contrato)::decimal(38, 2) as valor_total,
    coalesce(sum(valor_contrato) filter (es_contratacion_directa), 0)::decimal(38, 2)
        as valor_directo,
    contratos_directos::double / contratos as proporcion_contratos,
    valor_directo::double / nullif(valor_total, 0)::double as proporcion_valor
from {{ ref('fct_contratos') }}
where esta_firmado
group by entidad_id
