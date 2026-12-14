# Pipeline de contratación pública (SECOP II): diseño

Fecha: 2026-12-13 · Estado: aprobado

> Este es el diseño inicial. Cambió durante la construcción: no hay simulacros ni pausas por etapa, la ejecución es manual y sin Dagster, y el historial se construye desde bronze. Lo vigente está en el [README](../../../README.md) y en las [decisiones](../../decisiones/).

Las decisiones marcadas con **[P]** son propuestas de Claude, no decisiones del usuario. Varias se reabren a propósito en su etapa para practicar el análisis.

## 1. Intención

Repasar y consolidar data engineering con un proyecto cercano a la vida real, enfocado a entrevistas de data engineer:

- Fundamentos generales de data engineering
- Programación y manipulación de datos
- Validación de datos y quality assurance
- Familiaridad con herramientas y plataformas

El tiempo no es una restricción.

**Éxito:** poder explicar cada decisión del pipeline, qué alternativas había, qué se sacrificó y cuándo se elegiría otra cosa.

## 2. Metodología

El usuario no escribe código. Decide, cuestiona y defiende; Claude implementa, explica y entrevista.

Cada etapa sigue el mismo ciclo:

1. **Problema:** situación concreta, con datos medidos en la fuente.
2. **Decisión:** opciones y tradeoffs. El usuario elige y justifica antes de ver la recomendación.
3. **Implementación:** Claude escribe código y tests en cambios pequeños.
4. **Recorrido:** qué hace cada parte y por qué.
5. **Falla provocada:** se rompe algo a propósito (caída a mitad de carga, columna renombrada) y se diagnostica en conjunto.
6. **Simulacro:** 4 a 6 preguntas de entrevista, una a la vez, con retroalimentación.
7. **Registro:** la decisión queda en `docs/decisiones/`, con el razonamiento del usuario.

Una etapa termina cuando el usuario puede defenderla, no cuando el código corre.

## 3. Objetivos y límites

**Objetivos**
- Pipeline diario, incremental, idempotente y reanudable.
- Calidad medible: cada fila descartada tiene un motivo y los totales concilian.
- Modelo analítico que responda las preguntas de negocio.
- Se levanta con un solo comando.

**Fuera de alcance:** streaming, Spark, machine learning, alta disponibilidad. Spark y streaming sí se discuten como tradeoffs de entrevista.

**Sería un fracaso si**
- Termina siendo un notebook de análisis.
- Hay código o herramientas que el usuario no puede justificar.
- Se presentan irregularidades en los datos como prueba de corrupción. Son señales de calidad o casos por revisar.

## 4. Preguntas de negocio

1. ¿Qué entidades concentran su gasto en pocos proveedores?
2. ¿Qué proporción se contrata directamente, en número y valor?
3. ¿Qué contratos cambiaron de valor, fecha o estado desde la primera carga?
4. ¿Qué entidades reportan peores datos?

## 5. La fuente

Dataset `jbjy-vk9h` de datos.gov.co (API Socrata), licencia CC BY-SA 4.0. Medido el 2026-12-13:

| Hecho | Valor | Consecuencia |
|---|---|---|
| Contratos | 5.755.554, `id_contrato` único | Clave natural confiable |
| Columnas | 95 | Seleccionar solo las necesarias |
| Contratos firmados en 2026 | 1.021.953 | Alcance inicial |
| Sin `ultima_actualizacion` | 2.024.509 (35%) | El filtro por fecha no basta |
| Cambios por día | ~700 a ~17.700 (25 nov a 9 dic) | Incremental liviano |
| 10.000 filas en JSON | 41 MB en ~3 s | Histórico completo: ~24 GB en JSON |
| Sin fecha de firma | 66.215 | Regla de calidad |
| Valor 0 | 44.117 | Regla de calidad |
| Fin anterior al inicio | 679 | Regla de calidad |
| Proveedores con cédula | 84% | Datos personales |

**Verificado al preparar el plan (2026-12-13):**
- De los contratos firmados en 2026, el 59% (606.862) no tiene `ultima_actualizacion`. Se concentra en los que no han cambiado: solo 10.651 de 589.004 `En ejecución` la tienen, frente a 308.526 de 310.903 `Modificado`. Todo indica que el campo registra modificaciones, no altas.
- `:updated_at` tiene el mismo valor en todas las filas: la fuente reemplaza la tabla completa. No sirve para detectar cambios.
- La paginación por `id_contrato` funciona, sin solapes entre las dos páginas probadas.

**Sin verificar todavía:** límites de tasa sin token y si hay cambios que no actualicen `ultima_actualizacion`.

## 6. Enfoques considerados

| Enfoque | A favor | En contra |
|---|---|---|
| **A. Python + DuckDB + dbt + Dagster, local (elegido)** | Liviano, gratis, ciclo rápido | No practica administración de servidor ni permisos |
| B. Python + PostgreSQL + dbt + Airflow | Airflow es muy pedido; servidor y roles | Más RAM y configuración; menos apto para análisis masivo |
| C. S3 + Glue + Athena con Terraform | Plataforma real, permisos y costos | Cuesta dinero; depurar es lento |

El usuario eligió A. C queda como etapa final opcional. Airflow se estudia por comparación con Dagster.

## 7. Arquitectura [P]

```text
API SECOP
   ↓  extractor Python: paginación, reintentos, lotes
CRUDO        Parquet, solo se agrega, una carpeta por lote
   ↓  dbt sobre DuckDB
LIMPIO ──→ CUARENTENA (fila + reglas incumplidas)
   ↓
HISTORIAL    versiones de cada contrato
   ↓
ANALÍTICO    hechos y dimensiones
   ↓
Dashboard + reporte de calidad

Dagster programa, reintenta y registra todo el flujo.
```

### 7.1 Ingesta
- **Alcance inicial:** contratos firmados desde 2026-01-01, más todos los que no tienen fecha de firma. Ampliar a años anteriores es cambiar un parámetro.
- **Histórico:** un bloque por mes de firma y uno para los que no tienen firma. Cada bloque se puede reanudar por separado.
- **Diario:** contratos con `ultima_actualizacion` **o `fecha_de_firma`** posterior a la última carga exitosa, con 3 días de solape para atrapar datos tardíos. Corregido el 2026-12-13: filtrar solo por `ultima_actualizacion` omitiría casi todos los contratos nuevos. La estrategia final se decide en la etapa 3, incluida la opción de comparar el alcance completo por hash.
- **Conciliación semanal:** vuelve a extraer los contratos sin `ultima_actualizacion`, los compara por hash y contrasta conteos por mes con la fuente. Detecta cambios silenciosos y contratos que desaparecieron, que se marcan y no se borran.
- **Paginación** por clave ordenada, no por desplazamiento: la fuente puede cambiar durante la descarga.
- **Reintentos** con backoff y jitter para 429, 5xx y errores de red. Otros 4xx fallan de inmediato.
- La marca de avance solo se actualiza cuando el lote quedó escrito y validado.

### 7.2 Crudo
- Copia fiel de las columnas solicitadas, con valores como texto, sin correcciones.
- Metadatos por fila: lote, momento de ingesta y hash del contenido.
- Escritura temporal y renombrado al final, para que un lote a medias nunca sea visible.
- Si aparece una columna nueva se avisa; si falta una obligatoria, el lote falla.

### 7.3 Limpieza y calidad
- Tipos correctos; `No definido`, `Sin Descripcion` y similares pasan a nulo; estados normalizados; duración separada en cantidad y unidad.
- Deduplicación: se conserva la versión más reciente de cada `id_contrato`.

| Severidad | Efecto | Ejemplos |
|---|---|---|
| Bloqueante | Detiene la ejecución | Falta columna clave, `id_contrato` nulo, lote vacío inesperado |
| Error | Fila a cuarentena | Fin anterior al inicio, valor negativo o no convertible |
| Advertencia | Fila pasa, marcada | Valor 0, sin firma en un contrato en ejecución |

Conciliación obligatoria en cada ejecución: contratos únicos en crudo = limpios + cuarentena. Una fila corregida en la fuente sale sola de cuarentena.

También se vigila frescura, volumen frente a días anteriores y proporción de nulos.

### 7.4 Modelo analítico
- `fct_contratos`: una fila por contrato, en su estado actual.
- `dim_entidad`, `dim_proveedor`, `dim_fecha`.
- `hist_contratos`: versiones de estado, valor y fechas (SCD tipo 2).
- `calidad_por_entidad`: resultados de reglas por entidad.

**Limitación:** el historial comienza con la primera carga. La fuente no publica versiones anteriores.

### 7.5 Datos personales
- Que los datos sean públicos no obliga a replicarlos. No se solicitan cuentas bancarias, domicilios, género ni datos de representantes y supervisores.
- El documento de personas naturales se reemplaza por un HMAC con clave secreta fuera del repositorio. Un hash simple no sirve: las cédulas son pocas y se pueden probar todas.
- El nombre de personas naturales no llega a la capa limpia. Las empresas se conservan identificadas.
- Crudo contiene documentos y nombres: es local, con acceso restringido y nunca se sube a git.
- Riesgo conocido: las descripciones pueden mencionar personas. No se publican en el dashboard.

### 7.6 Operación
- Dagster ejecuta a diario, con una sola escritura simultánea sobre DuckDB.
- El dashboard lee tablas exportadas a Parquet, sin competir por el archivo de la base.
- Registros estructurados por lote: filas leídas, escritas, en cuarentena y duración.
- Una falla conserva la última versión válida de las tablas analíticas.

## 8. Pruebas

- **Unidad:** paginación, reintentos, marca de avance, HMAC.
- **Integración:** API simulada con respuestas pequeñas y datos personales ficticios.
- **Datos:** pruebas de dbt sobre claves, relaciones, valores permitidos y conciliación.
- **Idempotencia:** procesar el mismo lote dos veces deja el mismo resultado.
- **Recuperación:** interrumpir una carga y reanudar sin pérdidas ni duplicados.

CI corre todo sin llamar a la API real.

## 9. Etapas

| # | Etapa | Decisión a defender | Tema de entrevista |
|---|---|---|---|
| 1 | Explorar la fuente | Alcance, columnas y reglas iniciales | Perfilado, requisitos, privacidad |
| 2 | Ingesta histórica | ¿Offset o clave? ¿JSON o Parquet? | Idempotencia, reintentos, formatos |
| 3 | Carga incremental | ¿Cómo detectar cambios sin fecha confiable? | Marcas de avance, datos tardíos, CDC |
| 4 | Limpieza y calidad | ¿Detener, apartar o advertir? | Calidad, contratos de datos |
| 5 | Modelado | ¿Estrella o tabla ancha? ¿Guardar historial? | Grano, SCD, SQL analítico |
| 6 | Orquestación | ¿Dagster, Airflow o cron? | DAGs, backfills, reintentos |
| 7 | Operación | ¿Qué merece una alerta? | Observabilidad, CI, incidentes |
| 8 | Consumo | ¿Qué métricas son confiables? | Comunicación con negocio |
| 9 | Nube (opcional) | ¿Cuándo vale la pena migrar? | Costos, permisos, Athena |

Cierre: simulacro completo de diseño de sistema, ejercicios de SQL sobre el modelo y un relato de 2 minutos del proyecto. El relato describe con honestidad el rol del usuario: dirigió decisiones y validación, con implementación asistida por IA.

## 10. A criterio de quien implementa

Estructura interna de módulos, librería HTTP, herramienta del dashboard, umbrales iniciales de volumen y versiones. Python se fija a una versión compatible con dbt y Dagster, que puede no ser la 3.14 del sistema.

La etapa 9 requiere aprobación aparte antes de crear recursos con costo.
