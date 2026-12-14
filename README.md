# SECOP II Data Pipeline

> Pipeline ELT que descarga los contratos públicos de Colombia, valida su calidad, protege los datos personales y los deja en un modelo estrella listo para análisis.

[![CI](https://github.com/RonyOz/secop-data-pipeline/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/RonyOz/secop-data-pipeline/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.13-3776AB.svg)](https://www.python.org/)
[![dbt](https://img.shields.io/badge/dbt-1.12-FF694B.svg)](https://www.getdbt.com/)
[![DuckDB](https://img.shields.io/badge/DuckDB-warehouse-FFF000.svg)](https://duckdb.org/)

---

## Descripción

SECOP II publica millones de contratos que cambian a diario, traen errores y solo muestran su estado actual. Este pipeline procesa los firmados desde 2026 (cerca de 1,09 millones) para responder:

- ¿Qué entidades concentran su gasto en pocos proveedores?
- ¿Cuánto se contrata directamente, en número y en valor?
- ¿Qué contratos cambiaron de valor, fechas o estado?
- ¿Qué entidades reportan peores datos?

**Fuente:** [SECOP II - Contratos Electrónicos](https://www.datos.gov.co/d/jbjy-vk9h), de Colombia Compra Eficiente (CC BY-SA 4.0).

---

## Arquitectura

![Arquitectura del pipeline](docs/diagramas/arquitectura.png)

| Capa | Contenido |
|:---|:---|
| **Bronze** | Contratos crudos en Parquet. Nunca se modifican |
| **Silver** | `contratos_limpios`, `contratos_cuarentena`, `calidad_reglas`, `historial_contratos` |
| **Gold** | `fct_contratos` con `dim_entidad`, `dim_proveedor` y `dim_fecha`, más las métricas `concentracion_proveedores`, `contratacion_directa`, `calidad_por_entidad` y `cambios_contratos` |

```
src/secop/        # Ingesta: cliente de la API, particiones, escritura en Parquet y CLI
dbt/models/       # Transformaciones de silver y gold
dbt/tests/        # Conciliación de totales entre capas
dashboard/        # Dashboard de Streamlit sobre gold
tests/            # Pruebas unitarias y de los modelos
docs/decisiones/  # Decisiones de diseño
```

---

## Dashboard

![Dashboard de contratos](docs/dashboard.png)

---

## Ficha técnica

| Componente | Tecnología | Por qué |
|:---|:---|:---|
| **Ingesta** | Python 3.13, httpx, PyArrow | Control propio de reintentos, paginación y conciliación con la fuente |
| **Data lake** | Parquet (zstd) | Columnar y comprimido: la carga completa ocupa 185 MB |
| **Data warehouse** | DuckDB | Motor analítico local, sin servidor que administrar |
| **Transformación** | dbt | SQL versionado, con dependencias y pruebas de datos |
| **Dashboard** | Streamlit | Python puro, lee DuckDB directamente y corre en local |
| **Calidad de código** | pytest, Ruff, GitHub Actions | Pruebas y estilo en cada push |
| **Entorno** | uv | Dependencias fijadas e instalación reproducible |

---

## Cómo ejecutarlo

Requiere [uv](https://docs.astral.sh/uv/). La API no pide cuenta ni clave.

```bash
git clone https://github.com/RonyOz/secop-data-pipeline.git
cd secop-data-pipeline
uv sync

# Clave que seudonimiza a los proveedores. Se crea una sola vez: si cambia, cambian los códigos
[ -e .env ] || echo "SECOP_HMAC_KEY=$(openssl rand -hex 32)" > .env

uv run secop backfill --run-id hist-2026    # carga completa, unos 16 minutos
(cd dbt && uv run dbt build)                # construye y prueba silver y gold
uv run streamlit run dashboard/app.py       # abre el dashboard en http://localhost:8501
```

| Comando | Acción |
|:---|:---|
| `uv run secop diario` | Trae lo nuevo y lo modificado, y reconstruye silver y gold |
| `uv run secop backfill --run-id <id>` | Carga histórica. Si se interrumpe, continúa donde quedó |
| `uv run secop perfil --salida data/perfil.md` | Mide la calidad de la fuente |
| `uv run pytest` | Corre las pruebas, sin llamar a la API |

Consulta de ejemplo, desde `uv run python`:

```python
import duckdb

db = duckdb.connect("data/secop.duckdb", read_only=True)
db.sql("""
    SELECT e.sector, count(*) AS contratos, round(sum(f.valor_contrato) / 1e12, 1) AS billones
    FROM gold.fct_contratos f
    JOIN gold.dim_entidad e USING (entidad_id)
    WHERE f.esta_firmado
    GROUP BY e.sector
    ORDER BY billones DESC
    LIMIT 5
""")
```

---

## Decisiones de diseño

- **Paginar por id, no por posición.** La fuente reemplaza su tabla durante el día y las posiciones cambian. [Detalle](docs/decisiones/002-ingesta-historica.md)
- **Cuarentena en vez de borrar.** 126 contratos con errores graves sumaban $55.940 billones, frente a $156,8 billones de los demás. [Detalle](docs/decisiones/003-calidad-en-silver.md)
- **Estrella y no snowflake.** Las dimensiones son pequeñas y las consultas quedan con menos joins. [Detalle](docs/decisiones/004-modelo-estrella-en-gold.md)
- **Historial construido desde bronze.** Se puede borrar y reconstruir, a diferencia de un snapshot. [Detalle](docs/decisiones/005-carga-diaria-e-historial.md)

---

## Datos personales

Muchos proveedores son personas naturales. Sus cédulas y nombres se reemplazan por un código en silver, pero siguen en bronze, así que `data/` y `.env` no se suben al repositorio. Es seudonimización, no anonimización.

Un dato inconsistente es un problema de calidad, no una prueba de irregularidad.
