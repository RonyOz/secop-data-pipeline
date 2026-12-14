# 004. Modelo estrella en gold

Fecha: 2026-12-13 · Estado: aceptada · Decidió: Claude

```text
                 dim_fecha
                     │
dim_entidad ── fct_contratos ── dim_proveedor
```

## Decisiones

**Grano: un contrato en su estado actual.** Cualquier suma sobre `fct_contratos` cuenta cada contrato una sola vez.

**Estrella y no snowflake.** Las dimensiones son pequeñas y las consultas quedan con menos joins.

**Claves naturales.** Se usan el código de entidad y el id de proveedor, que ya son únicos. Harían falta claves artificiales si las dimensiones guardaran versiones o se unieran varias fuentes.

**Una fila por entidad y por proveedor, con el nombre más reciente.** 17 entidades y 924 proveedores aparecen con varios nombres; sin esta regla, el join duplicaría su gasto.

**Proveedor `DESCONOCIDO` en vez de nulo.** Así un join normal no pierde contratos.

**Los contratos sin firma se conservan, marcados.** Para medir gasto hay que filtrar por `esta_firmado`. Las tablas de métricas ya lo hacen.

**Tres tipos de proveedor.** Empresa, persona y sin clasificar. Cuando el tipo de documento no es claro, el proveedor se protege como persona pero no se le llama persona: ahí hay consorcios y empresas extranjeras.

## Límites

- El valor es lo contratado, no lo pagado.
- Un valor inflado que no supera los límites de calidad distorsiona la concentración de su entidad. Antes de citar un caso hay que revisar sus advertencias.
- La concentración alta no indica irregularidad: puede deberse a un solo contrato grande y legítimo.
- Régimen especial no se cuenta como contratación directa.
- Todavía no hay historial de cambios. Depende de la carga diaria.
