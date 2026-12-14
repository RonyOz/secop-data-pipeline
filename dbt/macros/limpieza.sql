{# The source writes "unknown" in several ways instead of leaving the field empty. #}
{% macro texto(columna) -%}
    case
        when lower(trim({{ columna }})) in (
            '', 'no definido', 'sin descripcion', 'no aplica', 'no aplica/no pertenece'
        ) then null
        else trim({{ columna }})
    end
{%- endmacro %}

{% macro monto(columna) -%}
    try_cast({{ columna }} as decimal(20, 2))
{%- endmacro %}

{% macro fecha(columna) -%}
    try_cast({{ columna }} as timestamp)
{%- endmacro %}

{% macro si_no(columna) -%}
    case lower({{ columna }}) when 'si' then true when 'no' then false end
{%- endmacro %}
