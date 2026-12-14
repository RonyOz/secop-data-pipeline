{# List the names of the rules whose condition is true for a row. #}
{% macro reglas_incumplidas(reglas) %}
    list_filter(
        [
            {% for nombre, condicion in reglas.items() %}
            case when {{ condicion }} then '{{ nombre }}' end{{ ',' if not loop.last }}
            {% endfor %}
        ],
        lambda regla: regla is not null
    )
{% endmacro %}
