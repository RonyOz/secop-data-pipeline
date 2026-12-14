-- One row per provider, plus one for contracts whose provider is unknown.

with ultimo as (
    select
        proveedor_id,
        proveedor_nombre as nombre,
        case when es_empresa then 'empresa' when es_persona then 'persona' else 'sin clasificar' end
            as tipo,
        proveedor_tipo_documento as tipo_documento,
        es_pyme,
        es_grupo
    from {{ ref('contratos_limpios') }}
    where proveedor_id is not null
    qualify row_number() over (
        partition by proveedor_id order by fecha_firma desc nulls last, id_contrato desc
    ) = 1
)

select * from ultimo
union all
select 'DESCONOCIDO', null, 'desconocido', null, null, null
