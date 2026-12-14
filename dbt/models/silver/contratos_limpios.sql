{{ config(materialized="view") }}

select * exclude (errores)
from {{ ref('contratos_evaluados') }}
where len(errores) = 0
