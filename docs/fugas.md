# Detección de fugas (`bond.leaks`)

El módulo `bond.leaks` analiza transacciones ya normalizadas y tachadas para identificar fugas de dinero recurrentes o puntuales, calcular el ahorro mensual y anual sin doble conteo y ordenarlas por impacto.

## Flujo del reporte (`bond.leaks.report`)

1. `find_recurring(transactions)` agrupa cargos positivos con comercio conocido y detecta series mensuales o anuales.
2. Se ejecutan los cuatro detectores: `detect_ghost`, `detect_price_increase`, `detect_duplicates` y `detect_fees`.
3. `detect_all(transactions)` asigna a cada fuga un `Leak.id` determinista de 12 caracteres hexadecimales:
   `sha1(f"{kind}|{merchant}|{since}")[:12]` (donde `since` es la fecha ISO de inicio del aumento, la fecha del cargo repetido o la fecha más temprana de la evidencia).
4. `savings.compute_totals(leaks)` suma ahorros aplicando la regla de no doble conteo.
5. `savings.rank(leaks)` ordena por `annual_amount` descendente y después por `confidence` descendente.
6. `build_report(run_id, transactions)` devuelve un `Report` con `period_start` y `period_end` derivados de las transacciones.

Los agentes pueden llamar directamente a `detect_all(transactions)` cuando solo necesitan la lista de fugas con IDs estables.

---

## Base de recurrencia (`bond.leaks.recurrence`)

Solo considera cargos (`amount > 0`) con `merchant` conocido, agrupados por mes calendario.

| Constante | Valor actual | Significado |
|---|---|---|
| `MONTHLY_DAYS` | `(25, 35)` | Ventana de días entre meses consecutivos para cadencia mensual |
| `MONTHLY_GAP_DAYS` | `(50, 70)` | Ventana para tolerar un mes faltante (máximo una vez por serie) |
| `MONTHLY_MIN_OCCURRENCES` | `3` | Meses mínimos para clasificar como mensual |
| `ANNUAL_DAYS` | `(350, 380)` | Ventana de días entre cargos anuales |
| `ANNUAL_MIN_OCCURRENCES` | `2` | Ocurrencias mínimas para cadencia anual |

**Cómo ajustarlo:** modifica las constantes en `src/bond/leaks/recurrence.py`. Si un banco desfasa cargos de fin de semana más de 5 días, amplía `MONTHLY_DAYS` (por ejemplo a `(24, 37)`).

---

## Detectores, umbrales y cómo ajustarlos

### 1. Suscripciones fantasma (`bond.leaks.ghost`)

Marca cargos recurrentes mensuales de categorías opcionales (`streaming`, `gym`, `software`, `delivery` según `bond.ingest.merchants.is_optional`) que aparecen en al menos 3 meses. Omite comercios con 2 o más cargos en más de la mitad de sus meses (compras frecuentes como pedidos o tiendas de apps).

| Constante | Valor actual | Significado |
|---|---|---|
| `MIN_MONTHS` | `3` | Meses mínimos observados |
| `BASE_CONFIDENCE` | `0.60` | Confianza base |
| `SAME_CATEGORY_BONUS` | `0.20` | Bono si existe otro cargo recurrente en la misma categoría |
| `STABLE_AMOUNT_BONUS` | `0.10` | Bono si el monto mensual fue idéntico en todos los meses |
| `MAX_CONFIDENCE` | `0.95` | Tope de confianza |

- **Ahorro:** `monthly_amount` = último monto mensual; `annual_amount = monthly_amount * 12`.
- **Cómo ajustarlo:** cambia los umbrales en `src/bond/leaks/ghost.py`. Para incluir o excluir categorías consideradas opcionales, edita `OPTIONAL_CATEGORIES` en `src/bond/ingest/merchants.py`.

### 2. Aumentos de precio sostenidos (`bond.leaks.price_increase`)

Detecta cargos recurrentes mensuales cuyo precio más reciente subió al menos 5 % respecto a la mediana (`median_low`) de los meses previos y se mantuvo durante al menos 2 periodos. Ignora picos de un solo mes y comercios con compras frecuentes (gasolina, súper).

| Constante | Valor actual | Significado |
|---|---|---|
| `MIN_OCCURRENCES` | `4` | Meses mínimos totales en la serie |
| `MIN_NEW_PERIODS` | `2` | Meses mínimos consecutivos al nuevo precio |
| `MIN_INCREASE_PCT` | `Decimal(5)` | Incremento porcentual mínimo (5 %) |
| `SAME_PRICE_TOLERANCE` | `Decimal("0.01")` | Tolerancia (1 %) para considerar que dos meses tienen el mismo precio |
| `BASE_CONFIDENCE` | `0.70` | Confianza con 2 meses al nuevo precio |
| `LONG_RUN_CONFIDENCE` | `0.90` | Confianza a partir de `LONG_RUN_PERIODS` meses |
| `LONG_RUN_PERIODS` | `3` | Meses al nuevo precio para subir a confianza alta |

- **Ahorro:** `monthly_amount = new_price - old_price`; `annual_amount = monthly_amount * 12`.
- **Cómo ajustarlo:** modifica las constantes en `src/bond/leaks/price_increase.py`. Para detectar aumentos más pequeños (por ejemplo 3 %) o exigir más historia, ajusta `MIN_INCREASE_PCT` o `MIN_OCCURRENCES`.

### 3. Cargos duplicados (`bond.leaks.duplicates`)

Compara únicamente cargos positivos con distinto `Transaction.id` y monto exacto. Aplica dos reglas en orden (un cargo marcado por la regla 1 no se vuelve a evaluar en la regla 2):

1. **Ventana corta:** mismo comercio (o misma descripción si no hay comercio) y mismo monto en `<= WINDOW_DAYS` días calendario.
2. **Doble cargo mensual recurrente:** comercio recurrente con 2 o más cargos iguales en el mismo mes calendario (omite comercios con 2+ cargos en más de la mitad de sus meses).

| Constante | Valor actual | Significado |
|---|---|---|
| `WINDOW_DAYS` | `3` | Días calendario máximos para la regla 1 |
| `RULE_CONFIDENCE` | `{1: 0.9, 2: 0.75}` | Confianza por regla |

- **Ahorro:** `monthly_amount = annual_amount` = monto repetido (pérdida única, **no** se multiplica por 12).
- **Cómo ajustarlo:** edita `WINDOW_DAYS` y `RULE_CONFIDENCE` en `src/bond/leaks/duplicates.py`. Si un banco tarda hasta 5 días en reflejar cargos duplicados, sube `WINDOW_DAYS` a `5`.

### 4. Comisiones bancarias (`bond.leaks.fees`)

Detecta cargos con `category == "bank_fee"` o cuya descripción (normalizada sin acentos y en mayúsculas) coincida con `_FEE_PATTERNS`. Agrupa por `fee_type` y promedia el total observado entre los meses distintos presentes en las transacciones.

| `fee_type` | Etiqueta (`merchant`) | Evitable (`_AVOIDABLE`) |
|---|---|---|
| `anualidad` | `Comisión bancaria: Anualidad` | Sí |
| `manejo_de_cuenta` | `Comisión bancaria: Manejo de cuenta` | Sí |
| `intereses_moratorios` | `Comisión bancaria: Intereses moratorios` | Sí |
| `sobregiro` | `Comisión bancaria: Sobregiro` | Sí |
| `cargo_por_disposicion` | `Comisión bancaria: Cargo por disposición` | No (estructural) |
| `comision` | `Comisión bancaria: Comisión bancaria` | No (estructural) |

- **Confianza:** fija en `0.8`.
- **Ahorro:** `monthly_amount = total_observado / meses_observados`; `annual_amount = monthly_amount * 12`.
- **Cómo ajustarlo:** agrega expresiones regulares en `_FEE_PATTERNS`, actualiza `_AVOIDABLE` y `_FEE_LABELS` en `src/bond/leaks/fees.py`.

---

## Regla de totales sin doble conteo (`bond.leaks.savings`)

- Si un mismo comercio tiene simultáneamente `ghost_subscription` y `price_increase`, cancelar la suscripción ya ahorra el precio nuevo completo. Por ello:
  - `ghost_subscription` suma íntegro a `total_monthly` y `total_annual`.
  - `price_increase` **se conserva** en `Report.leaks` para visibilidad, recibe `details["superseded_by"] = <id de la ghost_subscription>` y **no** suma a los totales.
- `duplicate_charge` suma su monto una sola vez (tanto a `total_monthly` como a `total_annual`, sin anualizar).

---

## Fugas esperadas del corpus sintético (`data/synthetic/`)

Sobre los 6 CSV de `data/synthetic/` (`2026-06.csv` a `2026-11.csv`, 147 transacciones cargadas y tachadas con `redact_transactions(..., use_llm=False)`), `build_report` detecta **11 fugas** que coinciden exactamente con `data/synthetic/expected.json` (`leaks` + `rule_candidates`), con 0 falsos positivos.

### Fugas plantadas (`expected.json -> leaks`)

| `kind` | Comercio (`expected.json`) | Comercio en reporte | Mensual (MXN) | Anual (MXN) | Notas |
|---|---|---|---|---|---|
| `ghost_subscription` | Sports World | Sports World | 1,099.00 | 13,188.00 | Gimnasio, 6 meses, confianza `0.70` |
| `ghost_subscription` | Disney+ | Disney+ | 159.00 | 1,908.00 | Streaming, 6 meses, confianza `0.90` |
| `ghost_subscription` | Canva | Canva | 149.00 | 1,788.00 | Software, 6 meses, confianza `0.90` |
| `price_increase` | Spotify | Spotify | 14.00 | 168.00 | $115.00 → $129.00 desde `2026-09-05` (`superseded_by` Spotify ghost) |
| `duplicate_charge` | Telcel | Telcel | 499.00 | 499.00 | Dos cargos el `2026-10-20` (regla 1, único) |
| `avoidable_fee` | Comisión bancaria (`account_maintenance`) | Comisión bancaria: Manejo de cuenta | 120.00 | 1,440.00 | 6 cargos de $120.00 en 6 meses |
| `avoidable_fee` | Comisión bancaria (`annual_fee`) | Comisión bancaria: Anualidad | 158.33* | 1,899.96* | 1 cargo de $950.00 el `2026-07-21` promediado en 6 meses observados |

\* En `expected.json` la anualidad figura como `$79.17 / $950.00` (prorrateada a 12 meses), mientras que `detect_fees` promedia sobre los meses observados en el estado de cuenta (`$950 / 6 = $158.33`, × 12 = `$1,899.96`).

### Candidatas adicionales por regla SPEC 5.4 (`expected.json -> rule_candidates`)

La regla de `ghost` (servicio opcional mensual con ≥ 3 meses) también marca las otras 4 suscripciones opcionales del corpus, indistinguibles de las fantasma solo con el estado de cuenta:

| `kind` | Comercio | Mensual (MXN) | Anual (MXN) | Confianza |
|---|---|---|---|---|
| `ghost_subscription` | Netflix | 219.00 | 2,628.00 | `0.90` |
| `ghost_subscription` | HBO Max | 149.00 | 1,788.00 | `0.90` |
| `ghost_subscription` | Microsoft 365 | 129.00 | 1,548.00 | `0.90` |
| `ghost_subscription` | Spotify | 129.00 | 1,548.00 | `0.80` |

---

## Fugas v2

Se detectan en `bond.agents.auditor` (`detect_with_v2`) además de las de v1; `build_report` no las incluye. Los ids son `sha1(kind|merchant|since)[:12]`.

### `free_trial_converted` (prueba gratis convertida)

- **Regla** (`bond.leaks.trials`): primer cargo de un comercio opcional de $0 a $10 y, de 6 a 31 días después, un cargo mayor a $10 del mismo comercio.
- **Confianza**: `0.85`. **Mensual**: el cargo completo; **anual**: × 12.
- **Ejemplo**: Duolingo, $1.00 el `2026-06-09` y $229.00 el `2026-06-23`: $229.00 al mes, $2,748.00 al año.

### `fx_fee` (comisión por divisas)

- **Regla** (`bond.leaks.fx_fees`): línea de comisión por conversión; se une al cargo en USD del mismo día (`currency == USD` o `USD` en la descripción) y se agrupa por su comercio. Sin cargo en USD ese día, el comercio es "Comisión por conversión de divisas".
- **Confianza**: `0.8`. **Mensual**: suma de comisiones entre los meses observados; **anual**: × 12.
- **Ejemplo**: AWS, comisión de $8.90 los días 12 de sep, oct y nov: $4.45 al mes, $53.40 al año.
- La línea de comisión no se cuenta además como `avoidable_fee` de v1.

### `overlapping_service` (servicios duplicados)

- **Regla** (`bond.leaks.overlap`): 2 o más recurrentes mensuales activos (último cargo a ≤ 45 días de la última transacción) del mismo grupo: música (Spotify, Apple Music, ...), video (solo catálogos que se repiten: HBO Max/Max, Disney+/Star+) o nube (iCloud, Dropbox, Google One, OneDrive). La fuga es el más barato; en empate, el que empezó después.
- **Confianza**: `0.75`.
- **Ejemplo**: Spotify y Apple Music a $129.00: la fuga es Apple Music, $1,548.00 al año.

### Sin doble conteo

Si el comercio de una `free_trial_converted` u `overlapping_service` ya es `ghost_subscription`, esa fuga se queda en la lista con `details["superseded_by"]` y no suma a los totales.

---

## Ahorro verificado

Cierra el ciclo cuando el cargo de una fuga cancelada de verdad desaparece. Vive en `bond.product.verify_savings` y corre al final de cada run (`agents/runs.py`, junto al hook de agentes propios); un fallo nunca rompe el run.

- **Qué revisa**: fugas en `sent` o `resolved`, de comercio mensual con nombre normalizado (sin acentos ni mayúsculas) y solo cargos positivos.
- **Fecha esperada**: último cargo de los runs anteriores + 1 mes (se ajusta al fin de mes).
- **Tolerancia**: ±5 días (`TOLERANCE_DAYS`). Si el periodo nuevo todavía no cubre la fecha esperada + 5 días, no se concluye nada.
- **Cargo ausente**: se guarda una fila en `savings_verification` (periodo `YYYY-MM`, monto anual, run, ids de evidencia) y la fuga pasa a `resolved_verified` (solo el sistema puede hacerlo). La explicación queda en la nota del estado: *"Sports World no te cobró en diciembre: ahorro confirmado de $13,188 al año"*.
- **Cargo presente**: se crea una propuesta "La baja de X no se aplicó" (tipo `upcoming_charge`, llave `cancel_failed:<fuga>:<fecha esperada>`, sin duplicados) con ruta a la fuga; la fuga se queda en su estado.
- Es idempotente: una fuga ya verificada no se vuelve a revisar.
- API: `verify(run_id=None, *, now=None) -> {"verified": [ids], "failed": [ids]}` y `on_run_finished(run_id)`.
