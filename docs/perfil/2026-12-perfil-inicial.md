# Perfil de la fuente: SECOP II - Contratos Electrónicos

Dataset `jbjy-vk9h` · Medido el 2026-12-13 22:47 UTC

Generado con `secop perfil`. Solo contiene conteos, sin datos de personas.

## ¿Cuántos contratos hay en total?

| n |
|---|
| 5755554 |

```text
$select=count(*) as n
```

## ¿Cuántos contratos de 2026 hay por mes de firma, y cuántos tienen fecha de actualización?

| mes | n | con_actualizacion |
|---|---|---|
| 2026-01-01T00:00:00.000 | 487401 | 273086 |
| 2026-02-01T00:00:00.000 | 22252 | 12694 |
| 2026-03-01T00:00:00.000 | 17155 | 7646 |
| 2026-04-01T00:00:00.000 | 16137 | 7176 |
| 2026-05-01T00:00:00.000 | 15331 | 6566 |
| 2026-06-01T00:00:00.000 | 21199 | 8253 |
| 2026-07-01T00:00:00.000 | 103917 | 35874 |
| 2026-08-01T00:00:00.000 | 98077 | 27233 |
| 2026-09-01T00:00:00.000 | 88818 | 18788 |
| 2026-10-01T00:00:00.000 | 80502 | 13262 |
| 2026-11-01T00:00:00.000 | 63011 | 4400 |
| 2026-12-01T00:00:00.000 | 8153 | 113 |

```text
$select=date_trunc_ym(fecha_de_firma) as mes, count(*) as n, count(ultima_actualizacion) as con_actualizacion
$where=fecha_de_firma >= '2026-01-01T00:00:00.000'
$group=mes
$order=mes
```

## ¿En qué estado están los contratos de 2026, y cuántos tienen fecha de actualización?

| estado_contrato | n | con_actualizacion |
|---|---|---|
| En ejecución | 589004 | 10651 |
| Modificado | 310903 | 308526 |
| terminado | 51593 | 51341 |
| Cerrado | 34331 | 34257 |
| Aprobado | 25854 | 157 |
| cedido | 8573 | 8482 |
| Suspendido | 1695 | 1677 |

```text
$select=estado_contrato, count(*) as n, count(ultima_actualizacion) as con_actualizacion
$where=fecha_de_firma >= '2026-01-01T00:00:00.000'
$group=estado_contrato
$order=n desc
```

## ¿En qué estado están los contratos sin fecha de firma?

| estado_contrato | n |
|---|---|
| enviado Proveedor | 43690 |
| En aprobación | 22505 |
| Cancelado | 12 |
| Borrador | 6 |
| Aprobado | 2 |

```text
$select=estado_contrato, count(*) as n
$where=fecha_de_firma IS NULL
$group=estado_contrato
$order=n desc
```

## ¿Cuántos contratos de 2026 tienen valor cero?

| n |
|---|
| 3982 |

```text
$select=count(*) as n
$where=fecha_de_firma >= '2026-01-01T00:00:00.000' AND valor_del_contrato = 0
```

## ¿Cuántos contratos de 2026 tienen valor negativo?

| n |
|---|
| 0 |

```text
$select=count(*) as n
$where=fecha_de_firma >= '2026-01-01T00:00:00.000' AND valor_del_contrato < 0
```

## ¿Cuántos contratos de 2026 terminan antes de empezar?

| n |
|---|
| 110 |

```text
$select=count(*) as n
$where=fecha_de_firma >= '2026-01-01T00:00:00.000' AND fecha_de_fin_del_contrato < fecha_de_inicio_del_contrato
```

## ¿Cuántos contratos tienen fecha de firma posterior a 2026?

| n |
|---|
| 0 |

```text
$select=count(*) as n
$where=fecha_de_firma >= '2027-01-01T00:00:00.000'
```

## ¿Con qué documento se identifican los proveedores en 2026?

| tipodocproveedor | n |
|---|---|
| Cédula de Ciudadanía | 899439 |
| NIT | 117345 |
| No Definido | 1822 |
| Otro | 1576 |
| Cédula de Extranjería | 1144 |
| Permiso por Protección Temporal | 520 |
| Pasaporte | 42 |
| Tarjeta de Identidad | 39 |
| Permiso especial de permanencia | 22 |
| Registro Civil | 4 |

```text
$select=tipodocproveedor, count(*) as n
$where=fecha_de_firma >= '2026-01-01T00:00:00.000'
$group=tipodocproveedor
$order=n desc
$limit=20
```

## ¿Cómo se contrató en 2026?

| modalidad_de_contratacion | n |
|---|---|
| Contratación directa | 808579 |
| Contratación régimen especial | 135008 |
| Mínima cuantía | 44665 |
| Selección Abreviada de Menor Cuantía | 8612 |
| Contratación régimen especial (con ofertas) | 8419 |
| Selección abreviada subasta inversa | 6234 |
| Contratación Directa (con ofertas) | 5503 |
| Concurso de méritos abierto | 1929 |
| Licitación pública | 1621 |
| Licitación pública Obra Publica | 1116 |
| Licitación Pública Acuerdo Marco de Precios | 103 |
| Seleccion Abreviada Menor Cuantia Sin Manifestacion Interes | 64 |
| Enajenación de bienes con subasta | 56 |
| Enajenación de bienes con sobre cerrado | 40 |
| No Definido | 4 |

```text
$select=modalidad_de_contratacion, count(*) as n
$where=fecha_de_firma >= '2026-01-01T00:00:00.000'
$group=modalidad_de_contratacion
$order=n desc
$limit=20
```

## ¿Cómo viene escrita la duración en 2026? (20 valores más frecuentes)

| duraci_n_del_contrato | n |
|---|---|
| 6 Mes(es) | 103204 |
| 4 Mes(es) | 58559 |
| 3 Mes(es) | 54910 |
| 5 Mes(es) | 50351 |
| 2 Mes(es) | 40988 |
| 1 Mes(es) | 26608 |
| 11 Mes(es) | 26267 |
| 7 Mes(es) | 20336 |
| 8 Mes(es) | 20021 |
| 180 Dia(s) | 18308 |
| 120 Dia(s) | 17275 |
| 90 Dia(s) | 14277 |
| 10 Mes(es) | 13827 |
| 30 Dia(s) | 13566 |
| 9 Mes(es) | 13260 |
| 135 Dia(s) | 12738 |
| 12 Mes(es) | 12416 |
| 345 Dia(s) | 11843 |
| 150 Dia(s) | 11422 |
| 60 Dia(s) | 9549 |

```text
$select=duraci_n_del_contrato, count(*) as n
$where=fecha_de_firma >= '2026-01-01T00:00:00.000'
$group=duraci_n_del_contrato
$order=n desc
$limit=20
```
