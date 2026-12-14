-- One row per detected change, with the values before and after.

with versiones as (
    select
        *,
        lag(estado) over contrato as estado_anterior,
        lag(valor_contrato) over contrato as valor_anterior,
        lag(fecha_fin) over contrato as fecha_fin_anterior
    from {{ ref('historial_contratos') }}
    window contrato as (partition by id_contrato order by version)
)

select
    id_contrato,
    version,
    vigente_desde as detectado_en,
    estado_anterior,
    estado as estado_nuevo,
    valor_anterior,
    valor_contrato as valor_nuevo,
    valor_contrato - valor_anterior as variacion_valor,
    fecha_fin_anterior::date as fecha_fin_anterior,
    fecha_fin::date as fecha_fin_nueva
from versiones
where version > 1
