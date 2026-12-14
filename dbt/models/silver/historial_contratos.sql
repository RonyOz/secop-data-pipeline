-- SCD type 2: one row per version of a contract, built from every batch kept in bronze.
-- Dates say when this pipeline saw the change, not when the entity made it.

with observaciones as (
    select
        id_contrato,
        _ingested_at::timestamptz as visto_en,
        lower({{ texto('estado_contrato') }}) as estado,
        {{ monto('valor_del_contrato') }} as valor_contrato,
        {{ fecha('fecha_de_firma') }} as fecha_firma,
        {{ fecha('fecha_de_inicio_del_contrato') }} as fecha_inicio,
        {{ fecha('fecha_de_fin_del_contrato') }} as fecha_fin,
        hash(estado, valor_contrato, fecha_firma, fecha_inicio, fecha_fin) as huella
    from {{ source('bronze', 'contratos') }}
),

-- Keep an observation only if something tracked differs from the previous one.
versiones as (
    select *
    from observaciones
    qualify lag(huella) over (partition by id_contrato order by visto_en)
        is distinct from huella
)

select
    id_contrato,
    row_number() over contrato as version,
    estado,
    valor_contrato,
    fecha_firma,
    fecha_inicio,
    fecha_fin,
    visto_en as vigente_desde,
    lead(visto_en) over contrato as vigente_hasta,
    lead(visto_en) over contrato is null as es_actual
from versiones
window contrato as (partition by id_contrato order by visto_en)
