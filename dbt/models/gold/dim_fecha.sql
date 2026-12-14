-- One row per calendar day covered by the contracts.

with limites as (
    select
        date_trunc('year', min(least(fecha_firma, fecha_inicio, fecha_fin)))::date as desde,
        max(greatest(fecha_firma, fecha_inicio, fecha_fin))::date as hasta
    from {{ ref('contratos_limpios') }}
),

dias as (
    select unnest(generate_series(desde, hasta, interval 1 day))::date as fecha
    from limites
)

select
    fecha,
    year(fecha) as anio,
    quarter(fecha) as trimestre,
    month(fecha) as mes,
    [
        'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto',
        'septiembre', 'octubre', 'noviembre', 'diciembre'
    ][month(fecha)] as mes_nombre,
    isodow(fecha) as dia_semana,
    isodow(fecha) >= 6 as es_fin_de_semana
from dias
