# Corpus sintético

Todo es inventado. Se genera con:

```bash
python scripts/gen_synthetic.py --months 6 --seed 42 --out data/synthetic/ --start 2026-06
```

## Archivos

`2026-06.csv` a `2026-11.csv` (UTF-8, separador `,`). Cada uno tiene 4 filas de encabezado bancario (titular, domicilio, número de cliente, línea vacía) y las columnas `Fecha,Concepto,Cargo,Abono,Saldo`, con fechas `dd/mm/yyyy` y montos `1,234.56`.

Cada mes trae: 2 abonos de nómina (12,500.00), 8 suscripciones, la comisión por manejo de cuenta, 10 a 14 gastos variables (Walmart, Soriana, Pemex, OXXO) y los movimientos con PII que le tocan.

| Archivo | Transacciones |
|---|---|
| `2026-06.csv` | 22 |
| `2026-07.csv` | 27 |
| `2026-08.csv` | 24 |
| `2026-09.csv` | 23 |
| `2026-10.csv` | 26 |
| `2026-11.csv` | 25 |
| **Total** | **147** |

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

`--verify` extrae la tabla con pdfplumber y exige el mismo número de filas de movimientos que el CSV (22 en junio). Requiere `pdfplumber` (en `requirements.txt`) y `reportlab`, que **no** está en los requirements del proyecto: hay que instalarlo aparte.

El PDF se construye desde el mismo CSV, así que hereda sus conceptos tal cual. Si se usa para medir tachado, revisa primero si los valores de PII de `expected.json` aparecen en los conceptos.
