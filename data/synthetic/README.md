# Corpus sintético

Todo es inventado. Se genera con:

```bash
python scripts/gen_synthetic.py --months 6 --seed 42 --out data/synthetic/ --start 2026-06
```

## Archivos

`2026-06.csv` a `2026-11.csv` (UTF-8, separador `,`). Cada uno tiene 4 filas de encabezado bancario (titular, domicilio, número de cliente, línea vacía) y las columnas `Fecha,Concepto,Cargo,Abono,Saldo`, con fechas `dd/mm/yyyy` y montos `1,234.56`.

Cada mes trae: 2 abonos de nómina (12,500.00), 2 de `NOMINA ACME SA` (18,500.00), 8 suscripciones, los casos v2 de abajo, la comisión por manejo de cuenta, 10 a 14 gastos variables (Walmart, Soriana, Pemex, OXXO) y los movimientos con PII que le tocan.

| Archivo | Transacciones |
|---|---|
| `2026-06.csv` | 37 |
| `2026-07.csv` | 43 |
| `2026-08.csv` | 38 |
| `2026-09.csv` | 40 |
| `2026-10.csv` | 43 |
| `2026-11.csv` | 42 |
| **Total** | **243** |

`expected.json` tiene las transacciones, cargos y abonos exactos por archivo, las fugas esperadas y la PII plantada.

## Fugas plantadas

| kind | comercio | mensual | anual | detalle |
|---|---|---|---|---|
| ghost_subscription | Sports World | 1099.00 | 13188.00 | |
| ghost_subscription | Disney+ | 159.00 | 1908.00 | |
| ghost_subscription | Canva | 149.00 | 1788.00 | |
| price_increase | Spotify | 14.00 | 168.00 | 115 → 129 desde septiembre |
| duplicate_charge | Telcel | 499.00 | 499.00 | dos cargos el 20/10/2026; único, no se anualiza |
| avoidable_fee | Comisión bancaria | 120.00 | 1440.00 | manejo de cuenta, mensual |
| avoidable_fee | Comisión bancaria | 79.17 | 950.00 | anualidad de tarjeta, 21/07/2026 |

### Otros que la regla de SPEC 5.4 también marca

SPEC 5.11 declara 3 suscripciones fantasma, pero la regla de 5.4 (servicio opcional con ≥ 3 meses) también alcanza a Netflix (219.00), Spotify (129.00), HBO Max (149.00) y Microsoft 365 (129.00). Están en `rule_candidates` de `expected.json`. Falta decidir en el equipo cuál de los dos criterios manda.

## Casos plantados v2

Se generan con un RNG aparte (semilla `"<seed>:v2"`), así que las fugas v1 y sus montos no cambian. Todo está en la clave `expected_v2` de `expected.json`.

| caso | concepto | qué hay en los CSV | fuga o señal esperada | quién debería detectarlo |
|---|---|---|---|---|
| Alegra | `ALEGRA SUSCRIPCION` | 699.00 el día 6, los 6 meses | `ghost_subscription`, 699.00/mes (8,388.00/año), software, familia cotizaciones: reemplazable, dispara al Constructor | Auditor (fantasma) y Constructor |
| Prueba gratis | `DUOLINGO PLUS` | 1.00 el 09/06/2026; 229.00 el 23/06 (14 días después) y cada día 23 | `free_trial_converted`, 229.00/mes (2,748.00/año) | Auditor |
| USD con comisión | `AWS EMEA USD 12.40` y `COMISION POR CONVERSION DIVISAS` | sep, oct y nov, día 12: cargo en MXN (214.52, 216.38, 218.24) y 8.90 de comisión el mismo día | `fx_fee`, 8.90 × 3 (4.45/mes, 53.40/año sobre 6 meses) | Auditor |
| Música duplicada | `APPLE MUSIC` junto a `SPOTIFY PREMIUM` | Apple Music 129.00 el día 10, los 6 meses | `overlapping_service`, 129.00/mes (1,548.00/año) | Auditor |
| Nómina quincenal | `NOMINA ACME SA` | abono 18,500.00 los días 15 y último, todos los meses | ingresos por mes en `income_per_month` | Agente de dinero (`money/summary`) |
| Ingreso freelance | `SPEI RECIBIDO CLIENTE` | 8,500.00 el 10/07/2026 y 12,300.00 el 21/10/2026 | ingreso irregular, 2 en total | Agente de dinero |
| Anomalía | `CFE SUMINISTRADOR` | bimestral: 478.20 (jul), 484.70 (sep), 1,350.00 (nov, día 18) | `anomaly`: pico de CFE, típico 481.45 | Agente de dinero (`money/anomalies`) |
| Cuerpo de categorías | Starbucks, Domino's, Farmacia Guadalajara, Uber Trip, Chedraui, La Comer | 9 gastos variables al mes, montos únicos | categorías food, health, transport, groceries | Categorización |

Notas:
- `NOMINA ACME SA` se suma a `NOMINA QUINCENAL`, no la reemplaza: `test_synthetic_gen` exige 2 de esta última por mes.
- `leaks.fees` también ve la comisión por divisas como comisión genérica (8.90 × 3). Está en `v1_rules_only` de `expected_v2`: lo reporta `bond.leaks.report`, que solo corre las reglas v1. El Auditor la sustituye por la fuga `fx_fee`.
- `rule_candidates` de `expected_v2` lista Duolingo, Apple Music y AWS (218.24, el último cargo), que la regla de SPEC 5.4 también marca como fantasma.
- La prueba gratis es de 1.00 y no de 0.00 porque el generador omite los montos en cero.

## PII plantada (cada valor aparece una sola vez)

| tipo | cantidad |
|---|---|
| nombre | 3 |
| CLABE | 1 |
| tarjeta | 1 |
| correo | 1 |
| teléfono | 1 |
| RFC | 1 |

Los valores ficticios están en `pii_values` de `expected.json`. El titular y domicilio del encabezado no cuentan: el encabezado se descarta completo.

## PDF

`pdf/estado_2026-06.pdf` es el estado de cuenta de junio en PDF, generado desde `2026-06.csv` con `scripts/gen_synthetic_pdf.py` (reportlab). Tiene encabezado con titular y domicilio ficticios, la tabla de movimientos (Fecha, Concepto, Cargo, Abono, Saldo) y un pie con saldo inicial, total de cargos y abonos, y saldo final. Es determinista: `invariant=1` evita fechas e IDs aleatorios.

```bash
python scripts/gen_synthetic_pdf.py                      # 2026-06 (default)
python scripts/gen_synthetic_pdf.py --all                # los 6 meses
python scripts/gen_synthetic_pdf.py --months 2026-06 --verify   # comprueba con pdfplumber
```

`--verify` extrae la tabla con pdfplumber y exige el mismo número de filas de movimientos que el CSV (37 en junio). Requiere `pdfplumber` (en `requirements.txt`) y `reportlab`, que **no** está en los requirements del proyecto: hay que instalarlo aparte.

El PDF se construye desde el mismo CSV, así que hereda sus conceptos tal cual. Si se usa para medir tachado, revisa primero si los valores de PII de `expected.json` aparecen en los conceptos.
