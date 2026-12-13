# Etapas 1 y 2: exploración e ingesta histórica. Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Perfilar SECOP II y descargar los contratos de 2026 a una capa cruda en Parquet, reanudable y conciliada contra la fuente.

**Architecture:** Un cliente HTTP con reintentos alimenta dos comandos: `perfil`, que solo consulta agregados, y `backfill`, que descarga un bloque por mes de firma con paginación por clave. Cada bloque se escribe en una carpeta temporal y se publica con un renombrado atómico junto a su manifiesto.

**Tech Stack:** Python 3.13, uv, httpx, pyarrow, DuckDB, pytest, ruff, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-13-secop-pipeline-design.md`

## Alcance de este plan

Cubre las etapas 1 y 2 del spec. Las etapas 3 a 9 tendrán su propio plan al llegar, porque dependen de decisiones que el usuario tomará en cada una.

| Plan futuro | Etapas | Depende de |
|---|---|---|
| Incremental | 3 | Estrategia de detección de cambios |
| Calidad y modelado | 4, 5 | Reglas, severidades y grano |
| Orquestación y operación | 6, 7 | Todo lo anterior |
| Consumo y nube | 8, 9 | Métricas confiables; aprobación de costos |

Al instalar dbt, fijar `dbt-core>=1.12,<2` y `dbt-duckdb>=1.11`. Sin esos límites, el resolvedor elige `dbt-core 2.0.0a4` (alfa) y `dbt-duckdb 1.2.2`.

## Puertas de decisión

En cada **PUERTA** la ejecución se detiene. Se presenta el problema y las opciones, sin recomendación; el usuario elige y justifica; después se contrasta. Si elige algo distinto a lo planeado, se ajustan las tareas siguientes antes de continuar.

## Global Constraints

- Python 3.13 (`requires-python = ">=3.13,<3.14"`).
- Dataset `jbjy-vk9h`, base `https://www.datos.gov.co`.
- Alcance: `fecha_de_firma >= 2026-01-01`, más todos los contratos sin fecha de firma.
- Crudo guarda todo valor como texto o nulo, sin correcciones.
- Nunca se solicitan cuentas bancarias, domicilios, género ni datos de representantes, ordenadores o supervisores.
- `data/` y `.env` nunca se suben a git. Pruebas y documentos no contienen personas reales.
- Los logs no imprimen filas, nombres ni documentos.
- Las pruebas no llaman a la API real.
- `SOCRATA_APP_TOKEN` es opcional; si existe, se envía como `X-App-Token`.
- El README se actualiza al cerrar cada etapa: estado, pasos completados, cifras y comandos.
- Código en inglés, salvo nombres de columnas y de comandos. Documentación en español.

## Review Focus

1. Socrata omite del JSON los campos nulos: la fila debe conservar la columna con nulo, no fallar ni perderla. → Tarea 4
2. La fuente reemplaza la tabla durante la descarga: el bloque se repite y no se publica una mezcla. → Tarea 5
3. Respuesta 200 con JSON truncado o HTML: se trata como fallo transitorio. → Tarea 1
4. Contrato con fecha de firma posterior al mes actual: entra en el último bloque, no desaparece. → Tarea 3
5. Mes sin contratos: bloque válido con 0 filas, legible junto a los demás. → Tarea 4

## Estructura de archivos

| Archivo | Responsabilidad |
|---|---|
| `src/secop/client.py` | HTTP, reintentos, consultas SoQL y metadatos |
| `src/secop/profile.py` | Consultas agregadas y reporte de perfil |
| `src/secop/schema.py` | Columnas solicitadas y verificación del esquema |
| `src/secop/extract.py` | Bloques por mes y paginación por clave |
| `src/secop/raw.py` | Normalización a texto, hash, Parquet, manifiesto, publicación |
| `src/secop/backfill.py` | Coordinación, reanudación y conciliación |
| `src/secop/cli.py` | Comandos `perfil` y `backfill` |
| `docs/perfil/`, `docs/decisiones/` | Reporte de la fuente y decisiones del usuario |

---

## ETAPA 1: Explorar la fuente

### Task 1: Proyecto y cliente HTTP

**Files:**
- Create: `pyproject.toml`, `.python-version`, `.env.example`, `src/secop/__init__.py`, `src/secop/client.py`
- Test: `tests/test_client.py`

**Interfaces:**
- Produces:
  - `class SourceError(Exception)`
  - `SocrataClient(transport: httpx.BaseTransport | None = None, token: str | None = None, max_retries: int = 5, sleep: Callable[[float], None] = time.sleep)`
  - `.query(params: dict[str, str]) -> list[dict[str, Any]]`
  - `.metadata() -> SourceMetadata`
  - `SourceMetadata(columns: frozenset[str], rows_updated_at: int)`, dataclass congelada

- [ ] **Step 1: Crear el proyecto.** Paquete `secop` con layout `src`, script `secop = "secop.cli:main"`, dependencias `httpx`, `pyarrow`, `duckdb`; desarrollo `pytest`, `ruff`. Agregar al README existente cómo instalar y correr pruebas. Run: `uv sync` → Expected: termina sin error y crea `uv.lock`.

- [ ] **Step 2: Escribir pruebas que fallan**, con `httpx.MockTransport` y `sleep=delays.append`:

```python
def test_retries_503_then_succeeds():
    # respuestas: 503, 503, 200 [{"n": "1"}]
    assert client.query({"$limit": "1"}) == [{"n": "1"}]
    assert len(delays) == 2

def test_respects_retry_after():
    # respuestas: 429 con Retry-After: 7, luego 200 []
    client.query({})
    assert delays[0] >= 7

def test_retries_network_error():          # ReadTimeout y luego 200 []
    assert client.query({}) == []

def test_retries_truncated_json():         # 200 con '[{"n":' y luego 200 []
    assert client.query({}) == []

def test_does_not_retry_400():             # 400 {"message": "No such column: x"}
    with pytest.raises(SourceError, match="No such column"):
        client.query({})
    assert delays == []

def test_gives_up_after_max_retries():     # siempre 503, max_retries=2
    with pytest.raises(SourceError):
        client.query({})
    assert len(delays) == 2

def test_metadata_reads_columns_and_timestamp():
    # {"columns": [{"fieldName": "id_contrato"}], "rowsUpdatedAt": 1765566270}
    assert client.metadata() == SourceMetadata(frozenset({"id_contrato"}), 1765566270)
```

- [ ] **Step 3: Verificar que fallan.** Run: `uv run pytest tests/test_client.py -v` → Expected: FAIL por importación.

- [ ] **Step 4: Implementar `client.py`.** Consultas a `/resource/jbjy-vk9h.json`, metadatos a `/api/views/jbjy-vk9h.json`. Timeout de 120 s de lectura y 10 s de conexión. Se reintentan `httpx.TransportError`, 429, 5xx y JSON inválido. Espera: `max(retry_after, uniform(0, min(60, 2**intento)))`. `Retry-After` no numérico se ignora.

- [ ] **Step 5: Verificar.** Run: `uv run pytest -v && uv run ruff check .` → Expected: PASS, sin avisos.

- [ ] **Step 6: Commit.** `feat: add project setup and resilient Socrata client`

### Task 2: Perfil de la fuente

**Files:**
- Create: `src/secop/profile.py`, `src/secop/cli.py`, `docs/perfil/2026-12-perfil-inicial.md` (generado)
- Test: `tests/test_profile.py`

**Interfaces:**
- Consumes: `SocrataClient.query`
- Produces:
  - `ProfileCheck(name: str, question: str, params: dict[str, str])`, dataclass congelada
  - `CHECKS: tuple[ProfileCheck, ...]`
  - `run_profile(client: SocrataClient) -> dict[str, list[dict[str, Any]]]`
  - `render_markdown(results: dict[str, list[dict[str, Any]]], measured_at: datetime) -> str`
  - `main(argv: list[str] | None = None) -> int` en `cli.py`

- [ ] **Step 1: Escribir pruebas que fallan:**

```python
PERSONAL = {"documento_proveedor", "proveedor_adjudicado", "codigo_proveedor", "objeto_del_contrato"}

def test_checks_only_request_aggregates():
    for check in CHECKS:
        assert "count(" in check.params["$select"]
        assert not any(col in " ".join(check.params.values()) for col in PERSONAL)

def test_report_shows_question_and_values():
    md = render_markdown({"total": [{"n": "5755554"}]}, datetime(2026, 12, 13, tzinfo=UTC))
    assert "2026-12-13" in md and "5755554" in md
```

- [ ] **Step 2: Verificar que fallan.** Run: `uv run pytest tests/test_profile.py -v` → Expected: FAIL.

- [ ] **Step 3: Implementar.** Comprobaciones: total; contratos de 2026 por mes con y sin `ultima_actualizacion`; lo mismo por estado; sin firma por estado; valor 0; valor negativo; fin anterior al inicio; firma futura; distribución de `tipodocproveedor`, `modalidad_de_contratacion` y `duraci_n_del_contrato` (20 más frecuentes). Comando: `secop perfil --salida RUTA`.

- [ ] **Step 4: Verificar.** Run: `uv run pytest -v` → Expected: PASS.

- [ ] **Step 5: Generar el perfil real.** Run: `uv run secop perfil --salida docs/perfil/2026-12-perfil-inicial.md` → Expected: código 0, todas las comprobaciones con resultado y total cercano a 5,75 millones.

- [ ] **Step 6: Commit.** `feat: add source profiling command and initial report`

### PUERTA 1: ¿Qué traemos y qué dejamos fuera?

- [ ] Recorrer el perfil con el usuario, que interpreta los hallazgos antes de oír la explicación.
- [ ] Decisión: ¿todas las columnas o un subconjunto? Fidelidad del crudo, privacidad, costo y riesgo de necesitar luego algo no guardado.
- [ ] Simulacro de 4 a 6 preguntas: perfilado, requisitos, privacidad, ELT frente a ETL.
- [ ] Registrar en `docs/decisiones/001-alcance-y-columnas.md`: contexto, opciones, elección, razones del usuario y qué la haría cambiar. Commit.

---

## ETAPA 2: Ingesta histórica

### PUERTA 2: ¿Cómo descargar un millón de filas sin perder ninguna?

- [ ] Decisión: ¿`$offset` o paginación por clave? Contexto: la fuente reemplaza la tabla completa.
- [ ] Decisión: ¿JSON original o Parquet con todo como texto? Fidelidad, tamaño, lectura y cambios de esquema.
- [ ] Decisión: ¿qué se repite cuando algo falla: la página, el mes o todo?
- [ ] Registrar en `docs/decisiones/002-ingesta-historica.md`. Commit.

Las tareas 3 a 5 suponen paginación por clave, Parquet y reinicio por mes.

### Task 3: Esquema, bloques y paginación

**Files:**
- Create: `src/secop/schema.py`, `src/secop/extract.py`
- Test: `tests/test_schema.py`, `tests/test_extract.py`

**Interfaces:**
- Consumes: `SocrataClient.query`, `SourceMetadata`, `SourceError`
- Produces:
  - `COLUMNS: tuple[str, ...]`, `KNOWN_SOURCE_COLUMNS: frozenset[str]`
  - `check_schema(source: frozenset[str]) -> list[str]`: devuelve columnas nuevas; lanza `SourceError` si falta una solicitada
  - `Partition(key: str, where: str)`, dataclass congelada
  - `build_partitions(start: date, today: date) -> list[Partition]`
  - `iter_pages(client: SocrataClient, partition: Partition, page_size: int = 10_000) -> Iterator[list[dict[str, Any]]]`
  - `count_rows(client: SocrataClient, partition: Partition) -> int`

`COLUMNS`, ajustable según la puerta 1:

```text
id_contrato proceso_de_compra referencia_del_contrato nombre_entidad nit_entidad
codigo_entidad departamento ciudad orden sector rama entidad_centralizada
estado_contrato codigo_de_categoria_principal tipo_de_contrato
modalidad_de_contratacion justificacion_modalidad_de fecha_de_firma
fecha_de_inicio_del_contrato fecha_de_fin_del_contrato ultima_actualizacion
duraci_n_del_contrato dias_adicionados el_contrato_puede_ser_prorrogado
tipodocproveedor documento_proveedor proveedor_adjudicado codigo_proveedor
es_grupo es_pyme origen_de_los_recursos destino_gasto valor_del_contrato
valor_facturado valor_pagado valor_pendiente_de_pago valor_de_pago_adelantado
objeto_del_contrato
```

- [ ] **Step 1: Escribir pruebas que fallan:**

```python
def test_missing_requested_column_fails():
    with pytest.raises(SourceError, match="valor_del_contrato"):
        check_schema(KNOWN_SOURCE_COLUMNS - {"valor_del_contrato"})

def test_new_source_column_is_reported():
    assert check_schema(KNOWN_SOURCE_COLUMNS | {"nueva"}) == ["nueva"]

def test_forbidden_columns_are_never_requested():
    forbidden = ("banco", "cuenta", "domicilio", "g_nero", "representante", "supervisor", "ordenador")
    assert not [c for c in COLUMNS if any(f in c for f in forbidden)]

def test_partitions_cover_months_and_unsigned():
    parts = build_partitions(date(2026, 11, 1), date(2026, 12, 13))
    assert [p.key for p in parts] == ["2026-11", "2026-12", "sin-firma"]
    assert parts[0].where == ("fecha_de_firma >= '2026-11-01T00:00:00.000' "
                              "AND fecha_de_firma < '2026-12-01T00:00:00.000'")
    assert parts[2].where == "fecha_de_firma IS NULL"

def test_last_month_has_no_upper_bound():
    assert build_partitions(date(2026, 12, 1), date(2026, 12, 13))[0].where == (
        "fecha_de_firma >= '2026-12-01T00:00:00.000'")

def test_pages_continue_after_last_id():
    # MockTransport: página [A, B], página [C]; page_size=2
    assert [[r["id_contrato"] for r in p] for p in iter_pages(client, part, 2)] == [["A", "B"], ["C"]]
    assert "id_contrato > 'B'" in requests[1].url.params["$where"]
    assert requests[0].url.params["$order"] == "id_contrato"

def test_non_advancing_page_fails():
    # el servidor devuelve siempre [A, B]
    with pytest.raises(SourceError, match="no avanza"):
        list(iter_pages(client, part, 2))
```

- [ ] **Step 2: Verificar que fallan.** Run: `uv run pytest tests/test_schema.py tests/test_extract.py -v` → Expected: FAIL.

- [ ] **Step 3: Implementar.** `KNOWN_SOURCE_COLUMNS` son las 95 columnas actuales, tomadas de `metadata()`. La condición del bloque va entre paréntesis al combinarla con la clave; las comillas simples del id se duplican. Una página más corta que `page_size` termina el bloque. "No avanza" significa que el primer id de la página no es mayor que el último de la anterior.

- [ ] **Step 4: Verificar.** Run: `uv run pytest -v` → Expected: PASS.

- [ ] **Step 5: Commit.** `feat: add schema check, monthly partitions and keyset pagination`

### Task 4: Escritura cruda atómica

**Files:**
- Create: `src/secop/raw.py`
- Test: `tests/test_raw.py`

**Interfaces:**
- Consumes: `COLUMNS`
- Produces:
  - `row_hash(row: dict[str, Any]) -> str`
  - `Manifest(batch_id: str, partition: str, rows: int, source_updated_at: int, started_at: str, finished_at: str)`, dataclass congelada
  - `BatchWriter(root: Path, batch_id: str, partition: str, source_updated_at: int)`, con `.write_page(rows) -> None`, `.rows: int`, `.publish() -> Manifest`, `.discard() -> None`
  - `read_manifest(root: Path, batch_id: str) -> Manifest | None`

Rutas: temporal `root/_tmp/<batch_id>/`; publicado `root/contratos/batch=<batch_id>/` con `part-00000.parquet`, `part-00001.parquet`... y `_manifest.json`.

- [ ] **Step 1: Escribir pruebas que fallan**, usando `tmp_path` y leyendo con DuckDB:

```python
def test_omitted_fields_become_null_text_columns():
    # página: [{"id_contrato": "A"}]
    # cada columna de COLUMNS existe como VARCHAR; valor_del_contrato es NULL

def test_values_are_kept_verbatim():
    # "11 Mes(es)" y "No definido" se leen idénticos

def test_hash_ignores_key_order_but_detects_changes():
    assert row_hash({"id_contrato": "A", "ciudad": "X"}) == row_hash({"ciudad": "X", "id_contrato": "A"})
    assert row_hash({"id_contrato": "A"}) != row_hash({"id_contrato": "A", "ciudad": "X"})

def test_unpublished_batch_is_invisible():
    writer.write_page(rows)
    assert read_manifest(root, "b1") is None
    assert not list(root.glob("contratos/**/*.parquet"))

def test_new_writer_clears_leftovers_from_crash():
    # escribir una página sin publicar, crear otro writer igual, escribir 1 fila y publicar
    assert manifest.rows == 1

def test_empty_batch_is_readable():
    # publicar sin páginas: manifest.rows == 0 y un Parquet con todas las columnas y 0 filas

def test_publish_never_overwrites():
    with pytest.raises(FileExistsError):
        second_writer.publish()
```

- [ ] **Step 2: Verificar que fallan.** Run: `uv run pytest tests/test_raw.py -v` → Expected: FAIL.

- [ ] **Step 3: Implementar.** Columnas adicionales: `_batch_id`, `_ingested_at` (UTC, ISO 8601) y `_row_hash`, todas texto. Hash: SHA-256 del JSON canónico de `COLUMNS`, con nulos explícitos y sin metadatos. Un valor que no sea texto se guarda como su JSON. Parquet con compresión zstd. El manifiesto se escribe al final, antes de renombrar la carpeta.

- [ ] **Step 4: Verificar.** Run: `uv run pytest -v` → Expected: PASS.

- [ ] **Step 5: Commit.** `feat: add atomic raw Parquet writer with manifests`

### Task 5: Carga histórica reanudable

**Files:**
- Create: `src/secop/backfill.py`
- Modify: `src/secop/cli.py`
- Test: `tests/test_backfill.py`

**Interfaces:**
- Consumes: todo lo producido en las tareas 1, 3 y 4
- Produces: `run_backfill(client: SocrataClient, root: Path, run_id: str, start: date, today: date, page_size: int = 10_000) -> list[Manifest]`

- [ ] **Step 1: Escribir pruebas que fallan**, con un servidor simulado que atiende metadatos, conteos y páginas:

```python
def test_loads_every_partition():
    # 3 bloques con 2, 0 y 1 filas
    assert [m.rows for m in run_backfill(...)] == [2, 0, 1]

def test_resume_skips_published_partitions():
    # primera ejecución falla en el segundo bloque; la segunda usa el mismo run_id
    # el primer bloque no vuelve a pedirse; el total no tiene ids duplicados

def test_source_refresh_restarts_partition():
    # rowsUpdatedAt cambia durante el primer intento y luego es estable
    # se publica un solo lote, con source_updated_at igual al valor nuevo

def test_source_that_keeps_changing_fails():
    with pytest.raises(SourceError, match="cambió"):
        run_backfill(...)

def test_count_mismatch_is_not_published():
    # la fuente informa 3 filas y entrega 2
    with pytest.raises(SourceError, match="3.*2"):
        run_backfill(...)
    assert read_manifest(root, batch_id) is None
```

- [ ] **Step 2: Verificar que fallan.** Run: `uv run pytest tests/test_backfill.py -v` → Expected: FAIL.

- [ ] **Step 3: Implementar.** `batch_id = f"{run_id}__{partition.key}"`. Orden por bloque: metadatos, verificación de esquema, páginas, conteo, metadatos otra vez, publicación. Si `rows_updated_at` cambió, se descarta y repite una vez; al segundo cambio, falla. El cambio de fuente se evalúa antes que el conteo. Columnas nuevas generan un aviso. Un log por bloque: clave, filas y segundos. Comando: `secop backfill --run-id ID [--desde 2026-01-01] [--datos data/raw]`; un `SourceError` termina con código 1 y mensaje sin traza.

- [ ] **Step 4: Verificar.** Run: `uv run pytest -v && uv run ruff check .` → Expected: PASS.

- [ ] **Step 5: Commit.** `feat: add resumable backfill with source reconciliation`

### Task 6: CI, carga real y falla provocada

**Files:**
- Create: `.github/workflows/ci.yml`, `docs/ingesta.md`
- Modify: `README.md`

- [ ] **Step 1: Crear CI** para push y pull request: `uv sync --locked`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest`. Ejecutar los cuatro en local → Expected: PASS.

- [ ] **Step 2: Iniciar la carga real.** Run: `uv run secop backfill --run-id hist-2026` (~1,09 millones de filas).

- [ ] **Step 3: Falla provocada.** Interrumpir a mitad de un bloque. El usuario predice qué quedó en disco y qué ocurrirá al relanzar; luego se comprueba. Relanzar el mismo comando → Expected: omite lo publicado y termina con código 0.

- [ ] **Step 4: Conciliar con DuckDB.** Run:

```sql
SELECT count(*) AS filas, count(DISTINCT id_contrato) AS contratos
FROM read_parquet('data/raw/contratos/*/*.parquet');
```

Expected: `filas` igual a la suma de los manifiestos. Si `filas` supera a `contratos`, comprobar si un contrato cambió de bloque entre actualizaciones de la fuente y documentarlo; se resuelve al deduplicar en la etapa 4.

- [ ] **Step 5: Documentar** en `docs/ingesta.md`: flujo, reanudación, duración, tamaño JSON estimado frente a Parquet y límites conocidos. Enlazar desde el README. Run: `git status --short` → Expected: nada bajo `data/`.

- [ ] **Step 6: Commit.** `docs: document backfill results and add CI`

### Cierre de la etapa 2

- [ ] Recorrido del código con el usuario: qué hace cada módulo y por qué.
- [ ] Simulacro de 4 a 6 preguntas: idempotencia, reintentos, formatos, paginación, escritura atómica.
- [ ] Completar `docs/decisiones/002-ingesta-historica.md` con lo aprendido en la carga real. Commit.
- [ ] Escribir el plan de la etapa 3 a partir de este resultado.
