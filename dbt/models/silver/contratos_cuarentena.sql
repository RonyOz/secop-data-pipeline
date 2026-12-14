{{ config(materialized="view") }}

select *
from {{ ref('contratos_evaluados') }}
where len(errores) > 0
