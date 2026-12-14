-- No contract may disappear or be counted twice between bronze and silver.
select *
from (
    select
        (select count(distinct id_contrato) from {{ source('bronze', 'contratos') }}) as crudo,
        (select count(*) from {{ ref('contratos_limpios') }}) as limpios,
        (select count(*) from {{ ref('contratos_cuarentena') }}) as cuarentena
)
where crudo != limpios + cuarentena
