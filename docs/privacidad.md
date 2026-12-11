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
