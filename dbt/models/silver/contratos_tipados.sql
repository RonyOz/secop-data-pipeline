{{ config(materialized="ephemeral") }}

-- One row per contract, with real types and without personal data.

with ultima_version as (
    select *
    from {{ source('bronze', 'contratos') }}
    qualify row_number() over (partition by id_contrato order by _ingested_at desc) = 1
),

proveedor as (
    select
        *,
        tipodocproveedor = 'NIT' as es_empresa,
        -- Same document, many spellings: "1.000.001", "1000001.", "900000001-9" (check digit).
        regexp_replace(
            regexp_replace(upper({{ texto('documento_proveedor') }}), '-[0-9]$', ''),
            '[^0-9A-Z]', '', 'g'
        ) as documento_normalizado,
        -- "000000" is a filler; keeping it would merge unrelated providers into one.
        case when regexp_matches(documento_normalizado, '[^0]') then documento_normalizado end
            as documento
    from ultima_version
)

select
    id_contrato,
    proceso_de_compra as proceso_id,
    referencia_del_contrato as referencia,

    codigo_entidad as entidad_id,
    nit_entidad as entidad_nit,
    {{ texto('nombre_entidad') }} as entidad_nombre,
    {{ texto('departamento') }} as departamento,
    {{ texto('ciudad') }} as ciudad,
    {{ texto('orden') }} as orden,
    {{ texto('sector') }} as sector,
    {{ texto('rama') }} as rama,

    -- Anything that is not clearly a company is protected as if it were a person.
    case
        when documento is null then null
        when es_empresa then 'NIT-' || documento
        else 'P-' || seudonimo(documento)
    end as proveedor_id,
    case when es_empresa then {{ texto('proveedor_adjudicado') }} end as proveedor_nombre,
    {{ texto('tipodocproveedor') }} as proveedor_tipo_documento,
    es_empresa,
    tipodocproveedor not in ('NIT', 'Otro', 'No Definido') as es_persona,
    {{ si_no('es_pyme') }} as es_pyme,
    {{ si_no('es_grupo') }} as es_grupo,

    lower({{ texto('estado_contrato') }}) as estado,
    {{ texto('tipo_de_contrato') }} as tipo_contrato,
    {{ texto('modalidad_de_contratacion') }} as modalidad,
    {{ texto('justificacion_modalidad_de') }} as justificacion_modalidad,
    codigo_de_categoria_principal as categoria_codigo,
    {{ texto('origen_de_los_recursos') }} as origen_recursos,
    {{ texto('destino_gasto') }} as destino_gasto,
    objeto_del_contrato as objeto,

    {{ fecha('fecha_de_firma') }} as fecha_firma,
    {{ fecha('fecha_de_inicio_del_contrato') }} as fecha_inicio,
    {{ fecha('fecha_de_fin_del_contrato') }} as fecha_fin,
    {{ fecha('ultima_actualizacion') }} as fecha_actualizacion,
    try_cast(regexp_extract(duraci_n_del_contrato, '^([0-9]+) ', 1) as integer)
        as duracion_cantidad,
    case when regexp_matches(duraci_n_del_contrato, '^[0-9]+ ')
        then lower(regexp_extract(duraci_n_del_contrato, '^[0-9]+ ([^(]+)', 1))
    end as duracion_unidad,
    try_cast(dias_adicionados as integer) as dias_adicionados,
    {{ si_no('el_contrato_puede_ser_prorrogado') }} as es_prorrogable,

    {{ monto('valor_del_contrato') }} as valor_contrato,
    {{ monto('valor_facturado') }} as valor_facturado,
    {{ monto('valor_pagado') }} as valor_pagado,
    {{ monto('valor_pendiente_de_pago') }} as valor_pendiente_pago,
    {{ monto('valor_de_pago_adelantado') }} as valor_pago_adelantado,

    -- A failed cast gives null; keep the difference between "was empty" and "was unreadable".
    (fecha_de_firma is not null and {{ fecha('fecha_de_firma') }} is null)
    or (fecha_de_inicio_del_contrato is not null
        and {{ fecha('fecha_de_inicio_del_contrato') }} is null)
    or (fecha_de_fin_del_contrato is not null
        and {{ fecha('fecha_de_fin_del_contrato') }} is null) as tiene_fecha_ilegible,

    _batch_id as lote_id,
    _ingested_at::timestamptz as ingerido_en
from proveedor
