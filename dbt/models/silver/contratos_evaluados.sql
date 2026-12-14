-- Every contract with the quality rules it breaks. Errors go to quarantine; warnings do not.

{% set errores = {
    'valor_no_convertible': 'valor_contrato is null',
    'valor_negativo': 'valor_contrato < 0',
    'valor_fuera_de_rango': 'valor_contrato > ' ~ var('valor_maximo'),
    'fecha_no_convertible': 'tiene_fecha_ilegible',
    'fecha_fuera_de_rango': "least(fecha_firma, fecha_inicio, fecha_fin) < timestamp '2000-01-01'
        or greatest(fecha_firma, fecha_inicio, fecha_fin) >= timestamp '2101-01-01'",
    'fin_antes_de_inicio': 'fecha_fin < fecha_inicio',
} %}

{# sin_fecha_inicio: approved contracts have not started, so an empty date is expected. #}
{% set advertencias = {
    'valor_cero': 'valor_contrato = 0',
    'valor_muy_alto': 'valor_contrato between ' ~ var('valor_revision') ~ ' and ' ~ var('valor_maximo'),
    'servicios_de_persona_muy_altos': "es_persona and tipo_contrato = 'Prestación de servicios'
        and valor_contrato > " ~ var('valor_revision_persona'),
    'pagado_mayor_que_valor': 'valor_pagado > valor_contrato',
    'sin_firma': "fecha_firma is null
        and estado not in ('borrador', 'en aprobación', 'enviado proveedor', 'cancelado')",
    'proveedor_sin_documento': 'proveedor_id is null',
    'sin_fecha_inicio': "fecha_firma is not null and fecha_inicio is null and estado != 'aprobado'",
} %}

select
    * exclude (tiene_fecha_ilegible),
    {{ reglas_incumplidas(errores) }} as errores,
    {{ reglas_incumplidas(advertencias) }} as advertencias
from {{ ref('contratos_tipados') }}
