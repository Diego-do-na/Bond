# Formatos CSV de bancos mexicanos

**Aviso:** lo siguiente sale de conocimiento general, no de exportaciones reales ni de documentación oficial verificada. Los bancos cambian sus formatos y varían entre cuenta, tarjeta y portal. El parser debe detectar columnas por sinónimos, no asumir un banco. Las muestras en `data/samples/` son ficticias.

| Banco | Muestra | Codificación | Separador | Preámbulo | Fecha | Monto | Esquema |
|---|---|---|---|---|---|---|---|
| BBVA | `bbva.csv` | UTF-8 con BOM | `,` | 3 filas | `dd/mm/yyyy` | `"1,099.00"` | dos columnas `Cargo`/`Abono` |
| Banorte | `banorte.csv` | Latin-1 | `,` | no | `dd-mmm-yy` en español (`01-nov-26`) | `"$9,800.00"` | dos columnas `Retiros`/`Depósitos` |
| Santander | `santander.csv` | Latin-1 | `;` | no | `dd/mm/yyyy` | `-1,024.75` | una columna `Importe` con signo |
| Nu | `nu.csv` | UTF-8 | `,` | no | `yyyy-mm-dd` | `-312.50` | una columna `Monto` con signo |

## Columnas

- **BBVA:** `Fecha, Descripción, Cargo, Abono, Saldo`. A menudo se descarga como Excel y se guarda como CSV.
- **Banorte:** `Fecha Operación, Concepto, Referencia, Retiros, Depósitos, Saldo`.
- **Santander:** `Fecha; Descripción; Referencia; Importe; Saldo`.
- **Nu:** `Fecha, Descripción, Monto`, sin saldo.

## Signo

Bond usa **positivo = cargo**. En una columna con signo, estas muestras usan negativo = sale dinero, así que el parser invierte el signo. Algunas exportaciones de tarjeta de crédito usan la convención contraria (compras en positivo); con solo el CSV no siempre se puede distinguir.

## Sinónimos de columnas

Comparar sin acentos, sin distinguir mayúsculas y sin espacios sobrantes.

| Campo | Sinónimos |
|---|---|
| fecha | `fecha`, `date`, `fecha operacion`, `fecha de operacion` |
| descripción | `descripcion`, `concepto`, `detalle` |
| cargo | `cargo`, `cargos`, `retiro`, `retiros`, `debito` |
| abono | `abono`, `abonos`, `deposito`, `depositos`, `credito` |
| monto con signo | `monto`, `importe`, `amount` |
| saldo (ignorar) | `saldo`, `balance` |
| referencia (ignorar) | `referencia`, `folio` |

## Compatibilidad del parser (`bond.ingest.csv_parser`)

`parse_csv` carga las 4 muestras de `data/samples/` sin filas descartadas, con el número de transacciones, cargos y suma de cargos de `data/samples/README.md` (verificado en `tests/test_ingest_csv.py::test_bank_samples`).

| Muestra | Pasa | Codificación detectada | Separador | Fila de encabezado | Esquema detectado |
|---|---|---|---|---|---|
| `bbva.csv` | sí | `utf-8-sig` | `,` | 3 | `Cargo` − `Abono` |
| `banorte.csv` | sí | `latin-1` | `,` | 0 | `Retiros` − `Depósitos` |
| `santander.csv` | sí | `latin-1` | `;` | 0 | `Importe` con signo invertido |
| `nu.csv` | sí | `utf-8` | `,` | 0 | `Monto` con signo invertido |

Los 6 CSV de `data/synthetic/` también dan exactamente las transacciones de `expected.json`.
