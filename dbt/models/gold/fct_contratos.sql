-- Grain: one row per contract, in its current state.

select
    id_contrato,

    entidad_id,
    coalesce(proveedor_id, 'DESCONOCIDO') as proveedor_id,
    fecha_firma::date as fecha_firma,
    fecha_inicio::date as fecha_inicio,
    fecha_fin::date as fecha_fin,

    estado,
    tipo_contrato,
    modalidad,
    fecha_firma is not null as esta_firmado,
    coalesce(lower(modalidad) like 'contratación directa%', false) as es_contratacion_directa,

    valor_contrato,
    valor_facturado,
    valor_pagado,
    valor_pendiente_pago,
    date_diff('day', fecha_inicio::date, fecha_fin::date) as duracion_dias,
    dias_adicionados,

    advertencias
from {{ ref('contratos_limpios') }}
