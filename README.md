# Pipeline de contratos públicos (SECOP II)

Pipeline diario que toma los contratos públicos firmados en 2026 en SECOP II, valida su calidad y registra cómo cambian desde la primera carga, para analizar en qué y con quién contrata el Estado colombiano.

> **Estado:** etapa 2 terminada. Los 1.088.168 contratos del alcance inicial se [descargan y concilian](docs/ingesta.md) con la fuente; todavía no están limpios ni modelados.

## Para qué sirve

La fuente publica casi 6 millones de contratos que cambian a diario, traen errores y solo muestran su estado actual. Este proyecto busca dejar tablas confiables para responder:

1. ¿Qué entidades concentran su gasto en pocos proveedores?
2. ¿Qué proporción se contrata directamente, en número y en valor?
3. ¿Qué contratos cambiaron de valor, fecha o estado, y cuándo?
4. ¿Qué entidades reportan peores datos?

Es también un proyecto de práctica de data engineering: ingesta, modelado, calidad de datos y orquestación.

## Dataset

| | |
|---|---|
| Nombre | SECOP II - Contratos Electrónicos |
| Publica | Colombia Compra Eficiente, en datos.gov.co |
| Identificador | `jbjy-vk9h` |
| API | `https://www.datos.gov.co/resource/jbjy-vk9h.json` (Socrata, consultas SoQL) |
| Licencia | CC BY-SA 4.0 |
| Grano | Una fila por contrato (`id_contrato`) |
| Alcance del proyecto | Firmados desde 2026-01-01, más los que no tienen fecha de firma |

Medido el 2026-12-13:

| Medida | Valor |
|---|---|
| Contratos en total | 5.755.554 |
| Columnas | 95 |
| Firmados en 2026 | 1.021.953 |
| De 2026, sin fecha de última actualización | 606.862 (59%) |
| Sin fecha de firma | 66.215 |
| Con valor cero | 44.117 |
| Terminan antes de empezar | 679 |

Ejemplo de consulta: cuántos contratos tienen valor cero.

```bash
curl -G 'https://www.datos.gov.co/resource/jbjy-vk9h.json' \
  --data-urlencode '$select=count(*) as n' \
  --data-urlencode '$where=valor_del_contrato = 0'
```

## Cómo funcionará

```text
API SECOP
   ↓  descarga lo nuevo y lo que cambió
CRUDO        copia sin correcciones de las columnas elegidas
   ↓  limpia y valida
LIMPIO ──→ CUARENTENA   filas con errores graves y su motivo
   ↓
HISTORIAL    versiones de cada contrato
   ↓
ANALÍTICO    tablas para responder las preguntas
```

Herramientas: Python, DuckDB, dbt y Dagster, en local.

## Ejecutar y experimentar en local

Requisitos: [uv](https://docs.astral.sh/uv/) e internet. No hace falta cuenta ni clave.

```bash
uv sync                                        # instala Python 3.13 y dependencias
uv run pytest                                  # pruebas, sin llamar a la API real
uv run secop perfil --salida data/perfil.md    # consulta la API y escribe el reporte
```

`data/` está fuera de git, así que sirve para experimentar sin ensuciar el repositorio.

**Descargar contratos.** Para probar, solo diciembre y los contratos sin firma (~74.000 filas, cerca de un minuto):

```bash
uv run secop backfill --run-id prueba --desde 2026-12-01 --datos data/prueba
```

Carga completa de 2026 (~1,09 millones de filas, unos 16 minutos y 185 MB):

```bash
uv run secop backfill --run-id hist-2026
```

Se puede interrumpir con Ctrl+C. Al repetir el mismo comando se omiten los meses ya publicados. Los archivos contienen datos personales: no los compartas ni los saques de `data/`.

**Consultar lo descargado.** Abre Python con `uv run python` y pega:

```python
import duckdb

duckdb.sql("""
    SELECT tipo_de_contrato, count(*) AS contratos
    FROM read_parquet('data/prueba/contratos/*/*.parquet')
    GROUP BY 1 ORDER BY 2 DESC LIMIT 5
""")
```

**Hacer tus propias preguntas a la API.** Abre Python con `uv run python` y pega:

```python
from secop.client import SocrataClient

client = SocrataClient()

client.query({
    "$select": "departamento, count(*) as n",
    "$where": "fecha_de_firma >= '2026-01-01'",
    "$group": "departamento",
    "$order": "n desc",
    "$limit": "5",
})
```

| Parámetro | Equivale en SQL a |
|---|---|
| `$select` | `SELECT` |
| `$where` | `WHERE` |
| `$group` | `GROUP BY` |
| `$order` | `ORDER BY` |
| `$limit` | `LIMIT` |

Un campo nulo no aparece en la respuesta: la API omite la clave en vez de devolver `null`.

Si la API limita las consultas, se puede usar un token de Socrata: copia `.env.example` a `.env`, complétalo y ejecuta `uv run --env-file .env secop perfil --salida data/perfil.md`.

## Pasos

- [x] 1. **Explorar la fuente:** medir cómo vienen los datos y elegir qué columnas traer
- [x] 2. **Ingesta histórica:** descargar los contratos del alcance inicial
- [ ] 3. **Carga incremental:** traer cada día lo nuevo y lo modificado
- [ ] 4. **Limpieza y calidad:** corregir tipos, aplicar reglas y apartar errores
- [ ] 5. **Modelado:** construir las tablas analíticas y el historial
- [ ] 6. **Orquestación:** ejecutar todo a diario, con reintentos
- [ ] 7. **Operación:** pruebas automáticas, registros y alertas
- [ ] 8. **Consumo:** dashboard y reporte de calidad
- [ ] 9. **Nube (opcional):** llevar los datos a AWS

## Limitaciones

- El historial de cambios empieza con la primera carga. El dataset solo muestra el estado actual de cada contrato.
- Un dato inconsistente es un problema de calidad o un caso por revisar, no una prueba de irregularidad.

## Datos personales

La mayoría de los proveedores son personas naturales. No se descargan cuentas bancarias, domicilios ni datos de representantes, y las cédulas se reemplazarán por un código antes de la capa limpia. Los datos descargados no se suben al repositorio.

## Documentación

- [Perfil inicial de la fuente](docs/perfil/2026-12-perfil-inicial.md)
- [Ingesta histórica](docs/ingesta.md)
- [Decisiones](docs/decisiones/)
- [Diseño](docs/superpowers/specs/2026-12-13-secop-pipeline-design.md)
- [Plan de las etapas 1 y 2](docs/superpowers/plans/2026-12-13-etapas-1-2-exploracion-e-ingesta.md)
