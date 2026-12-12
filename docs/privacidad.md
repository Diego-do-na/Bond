# Privacidad

Bond tacha los datos personales de los estados de cuenta en tu compu, antes de que cualquier texto llegue a un modelo en la nube. La cadena es fija:

`header_strip` → `regex_redact` → `llm_redact` (opcional) → `verify` → `audit`

## Regex

`bond.privacy.regex_redact.redact(text)` reemplaza los datos con formato fijo por un sustituto y devuelve cuántos tachó de cada tipo (nunca los valores). Los patrones se aplican en este orden y están expuestos en `PATTERNS` para que `verify` los vuelva a revisar.

Todos los ejemplos son ficticios.

| Orden | Patrón | Sustituto | Ejemplo ficticio | Resultado |
|---|---|---|---|---|
| 1 | IBAN: 2 letras, 2 dígitos de control y 11 a 30 caracteres, juntos o en grupos de 4 | `[IBAN]` | `IBAN DE89370400440532013000` | `IBAN [IBAN]` |
| 2 | CLABE: exactamente 18 dígitos | `[CLABE]` | `SPEI A CLABE 012180001234567897` | `SPEI A CLABE [CLABE]` |
| 3 | Tarjeta: 13 a 19 dígitos, juntos o en grupos de 4 con espacio o guion; se tacha si pasa Luhn, y siempre si son 16 dígitos | `[TARJETA]` | `PAGO TDC 4152 3134 1234 5678` | `PAGO TDC [TARJETA]` |
| 4 | Cuenta: 10 u 11 dígitos después de `CTA`, `CUENTA` o `NO.`, o 11 dígitos solos | `[CUENTA]` | `CTA 0012345678` | `CTA [CUENTA]` |
| 5 | Teléfono MX: 10 dígitos, con `+52` o `52` opcional y separadores espacio, punto o guion | `[TEL]` | `TEL +52 33 1234 5678` | `TEL [TEL]` |
| 6 | Correo | `[EMAIL]` | `REF maria.gomez@example.com` | `REF [EMAIL]` |
| 7 | RFC: persona moral (3 letras) o física (4 letras), fecha AAMMDD válida y homoclave de 3 | `[RFC]` | `RFC GORM900101AB3` | `RFC [RFC]` |
| 8 | CURP: 4 letras, fecha AAMMDD válida, sexo `H`/`M`/`X`, 5 letras, 1 carácter y 1 dígito | `[CURP]` | `CURP GORM900101MJCMZR09` | `CURP [CURP]` |

La palabra clave que antecede a una cuenta (`CTA`, `CUENTA`, `NO.`) se conserva; solo se tacha el número.

### Lo que no se toca

- Montos: `219.00`, `$1,234.56`, `1234567890.00`.
- Fechas: `05/06/2026`, `2026-06-05`.
- Referencias de 1 a 9 dígitos: `REF 123456`.
- Folios cortos de letras y dígitos: `FOLIO AB1234`, `SPOTIFY P2A1B2C3`.

### Falsos positivos conocidos

- **10 dígitos solos se toman como teléfono.** Sin `CTA` o `CUENTA` antes no hay forma de distinguir una cuenta de 10 dígitos de un teléfono; se tacha como `[TEL]`. El dato desaparece igual, solo cambia el conteo.
- **Cualquier número de 16 dígitos se tacha como tarjeta**, aunque no pase Luhn (por ejemplo, una referencia larga de pago).
- **11 dígitos solos se toman como cuenta**, aunque sean otra cosa (un folio largo).
- **Palabras con forma de RFC.** Una secuencia de 3 o 4 letras, una fecha AAMMDD válida y 3 caracteres (por ejemplo, un código de producto `ABC240101X12`) se tacha como `[RFC]`.

### Lo que regex deja pasar (y atrapa `verify`)

- Números largos que no encajan en ningún formato: 12, 13, 14, 15, 17 o 19 dígitos que no pasan Luhn, o un teléfono con lada de otro país. `verify` reemplaza la descripción completa por `[DESCRIPCION_TACHADA]` si queda una secuencia de 10 o más dígitos.
- Nombres de personas (`SPEI A MARIA GOMEZ RUIZ`): no tienen formato fijo. Los atiende `llm_redact` con el modelo local.

## Cadena completa

`bond.privacy.pipeline.redact_transactions(transactions, *, use_llm=True)` ejecuta toda la cadena de privacidad de forma **100 % local** en la máquina del usuario antes de que cualquier descripción pueda salir hacia Claude (`bond.core.llm`).

```text
  [Transacciones crudas (local)]
                |
                v
  +-----------------------------+
  | 1. header_strip             |  Descarta filas con etiquetas de encabezado
  |    strip_transactions()     |  (TITULAR, DOMICILIO, NO. DE CLIENTE, SALDO...)
  +-----------------------------+
                |
                v
  +-----------------------------+
  | 2. regex_redact             |  Tachado determinista de formato fijo:
  |    redact()                 |  [IBAN], [CLABE], [TARJETA], [CUENTA],
  +-----------------------------+  [TEL], [EMAIL], [RFC], [CURP]
                |
                v  (solo líneas con needs_llm() == True y use_llm == True)
  +-----------------------------+
  | 3. llm_redact (Ollama local)|  Tacha nombres ([NOMBRE]) y direcciones
  |    redact_batch()           |  ([DIRECCION]) por lotes <= 12; si falla o
  +-----------------------------+  altera dígitos/$, conserva el texto post-regex
                |
                v
  +-----------------------------+
  | 4. verify                   |  Barrera final: si sobrevive algún patrón
  |    assert_clean()           |  regex, 10+ dígitos seguidos o '@', reemplaza
  +-----------------------------+  toda la descripción por [DESCRIPCION_TACHADA]
                |
                v
  +-----------------------------+
  | 5. audit + marca _redacted  |  AuditLog guarda solo conteos por run_id
  |    AuditLog.record()        |  (jamás valores); cada Transaction sale con
  +-----------------------------+  _redacted = True y muestra <= 3 pares seguros
                |
                v
  [PrivacyResult: transactions, counts, sample, llm_used]
```

### Garantía exacta que ofrece Bond

- **Lo que Bond garantiza siempre (con o sin Ollama):**
  1. **Ningún estado de cuenta crudo sale de tu computadora.** Toda la cadena corre localmente; la línea original solo se usa para calcular `raw_hash` (SHA-256) y nunca se persiste ni se envía.
  2. **Ninguna descripción que salga de `privacy.pipeline` contiene datos de formato fijo ni residuos detectables por `verify`:** ni IBAN, ni CLABE, ni tarjeta, ni cuenta (10–11 dígitos), ni teléfono MX, ni correo (`@`), ni RFC, ni CURP, ni secuencias de 10 o más dígitos seguidos. Si algo escapa al tachado por regex, `verify` sustituye la descripción completa por `[DESCRIPCION_TACHADA]`.
  3. **Los encabezados del estado de cuenta se descartan** (titular, domicilio, número de cliente, RFC del cliente, periodo, saldos).
  4. **La auditoría y la muestra para la UI jamás exponen texto crudo:** `AuditLog` solo acepta etiquetas de token (`[CLABE]`, `[NOMBRE]`, etc.) y conteos enteros; `sample` entrega a lo sumo 3 pares `(después_de_regex, final)` ya verificados, nunca la línea original.
  5. **Doble red de seguridad hacia la nube:** `bond.core.llm` bloquea por defecto cualquier texto con 10+ dígitos, `@`, RFC o CURP (`PIIGuardError`) y solo se desactiva con `already_redacted=True` para transacciones marcadas por `bond.privacy.pipeline`.

- **Límite explícito de la garantía (nombres dentro de conceptos):**
  - Los nombres de personas dentro de una descripción (por ejemplo `SPEI A MARIA GOMEZ RUIZ`) no tienen formato fijo y dependen del modelo local (`llm_redact` con Ollama). Si Ollama no está disponible o el modelo local omite un nombre, Bond sigue funcionando y conserva la descripción ya limpia de datos de formato fijo, por lo que **no garantiza 100 % de recall en nombres propios sin modelo local**. Puedes medir el recall actual sobre el corpus sintético con `python scripts/privacy_bench.py`.

## Monitor de salida

Toda llamada live a Claude deja una fila en `outbound_log` (`bond.privacy.outbound.record`). La fila guarda el agente, el destino (`claude` o `mcp_client`), el número de caracteres enviados y una vista previa de 120 caracteres que pasa por `regex_redact` y `verify.enforce`. **Nunca se guarda el texto completo.**

- `GET /v2/privacy/outbound?limit=` lista las salidas, la más reciente primero.
- `GET /v2/privacy/summary` devuelve los conteos de tachado del workspace, una muestra antes/después de 3 líneas (sintéticas, con el "antes" parcialmente enmascarado), `llm_used`, `airplane` y `pii_leaked`.
- `pii_leaked` cuenta las vistas previas que no pasan `privacy.verify`. La UI muestra "datos personales que salieron: 0" cuando vale 0.

## Modo avión

Se activa con `BOND_AIRPLANE=1` o desde `POST /v2/privacy/airplane {"enabled": true}`. El toggle vive en memoria y se guarda en `agent_config` (fila `_airplane`). Con el modo avión activo, `llm.complete` responde como dry, emite un aviso en el log y nunca llama a la red, aunque haya `ANTHROPIC_API_KEY`. Esas llamadas no generan filas en `outbound_log`, porque no salió nada.

## Borrar todo

`DELETE /v2/data?confirm=BORRAR` vacía todas las tablas de la base, la carpeta `outbox/` y la bandeja procesada (`BOND_WATCH_DIR/procesados`), y limpia el `AuditLog` en memoria. Devuelve un recibo con los conteos borrados por tabla, `outbox` y `bandeja_procesada`. Sin `confirm=BORRAR` responde `400 confirm_required`. Si el modo avión estaba activo, se mantiene en memoria, pero no se escribe nada en la base.
