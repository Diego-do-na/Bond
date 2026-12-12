# Acciones: plantillas de correo

`bond.actions.templates` arma los correos formales que Bond propone para cancelar una suscripción o reclamar un cargo. Las dos funciones devuelven un `Email` con `subject`, `body_text`, `body_html`, `to` (siempre `None`: el destinatario lo pone quien arma la acción) y `missing_fields`.

## Datos que faltan

Bond nunca deduce los últimos 4 dígitos de la tarjeta: en los estados de cuenta ya vienen tachados. Si no los tiene, el correo lleva el marcador y la pantalla de acciones se los pide al usuario antes de enviar.

| Dato | Marcador en el correo | Valor en `missing_fields` |
|---|---|---|
| Últimos 4 dígitos | `[ÚLTIMOS 4 DÍGITOS]` | `last4` |
| Nombre del usuario | `[TU NOMBRE]` | `user_name` |

Solo se aceptan exactamente 4 dígitos. Si llega un número más largo (por ejemplo, una tarjeta completa), no se recorta: se trata como faltante y el correo no lo incluye.

## Cancelación

`render_cancel(merchant, user_name, last4, effective_date, reference)`

Ejemplo con datos ficticios: `render_cancel("Netflix", "Ana Torres", "4417", date(2026, 12, 31), reference="CLIENTE-88231")`

**Asunto:** Solicitud de cancelación de suscripción - Netflix

```text
Estimado equipo de atención a clientes de Netflix:

Por medio del presente, yo, Ana Torres, titular del servicio pagado con la tarjeta con terminación 4417, solicito la cancelación definitiva de mi suscripción a Netflix y de cualquier cargo recurrente asociado a ella.

- Titular: Ana Torres
- Tarjeta con terminación: 4417
- Fecha efectiva de la cancelación: 31 de diciembre de 2026
- Número de cliente o referencia: CLIENTE-88231

Les pido que la cancelación surta efecto a más tardar el 31 de diciembre de 2026 y que a partir de esa fecha no se realice ningún otro cargo a mi tarjeta.

Asimismo, les solicito que me envíen una confirmación por escrito de la cancelación, con su número de folio, en respuesta a este correo.

Agradezco de antemano su atención.

Atentamente,
Ana Torres
```

`missing_fields`: `[]`. Sin `reference`, la línea "Número de cliente o referencia" no aparece.

## Reclamo

`render_claim(merchant, charges, account_last4, reference, *, user_name=None)`

Con 2 o más cargos, el primero se reconoce como válido y se reclaman los demás como duplicados. Con un solo cargo, se reclama completo como cargo no reconocido.

Ejemplo con datos ficticios: `render_claim("Telcel", [(date(2026, 10, 3), Decimal("499.00")), (date(2026, 10, 3), Decimal("499.00"))], account_last4="8801", reference="REF123", user_name="Ana Torres")`

**Asunto:** Reclamo por cargo duplicado - Telcel

```text
Estimado equipo de atención a clientes de Telcel:

Me dirijo a ustedes para presentar un reclamo por cargos duplicados de Telcel aplicados a mi tarjeta con terminación 8801.

En mi estado de cuenta aparecen los siguientes cargos:

- 03/10/2026: $499.00 MXN
- 03/10/2026: $499.00 MXN

Referencia de la operación: REF123

Reconozco como válido solo uno de estos cargos. Solicito el reverso de los cargos duplicados por un total de $499.00 MXN.

Conforme a las disposiciones de la CONDUSEF, les pido que el reverso se aplique en un plazo no mayor a 10 días hábiles a partir de la recepción de este mensaje.

Les solicito también que me confirmen por escrito la resolución de este reclamo, con su número de folio, en respuesta a este correo.

Agradezco de antemano su atención.

Atentamente,
Ana Torres
```

`missing_fields`: `[]`. Sin `user_name`, la firma queda como `[TU NOMBRE]` y `missing_fields` incluye `user_name`.

## Reclamos formales (UNE y PROFECO)

> **Advertencia legal:** los escritos generados por Bond son borradores informativos de uso local para facilitar tu gestión. **No constituyen asesoría legal** ni sustituyen la orientación de un abogado ni de la autoridad competente. Bond **jamás** envía reclamos formales por ti.

`bond.actions.formal_claim` genera borradores formales en español de México para dos instancias cuando se detecta un cargo duplicado (`duplicate_charge`) o una comisión bancaria no reconocida/evitable (`avoidable_fee`):

1. **UNE (Unidad Especializada de Atención a Usuarios)** de tu institución bancaria, con referencia a la CONDUSEF.
2. **PROFECO** (Procuraduría Federal del Consumidor / Concilianet).

### Funciones principales

- `render_une_claim(merchant, charges, account_last4, reference=None, *, user_name=None, bank_name=None, leak_kind=LeakKind.duplicate_charge, issue_date=None)`
- `render_profeco_claim(merchant, charges, account_last4, reference=None, *, user_name=None, leak_kind=LeakKind.duplicate_charge, issue_date=None)`
- `build_formal_claim(leak, user=None, *, transactions=None, reference=None, bank_name=None, issue_date=None, write_file=True, outbox_dir=None)`
- `explain_formal_claim(leak)`

### Salida local y garantías de solo `dry`

- Cada borrador se guarda únicamente como archivo Markdown local en `outbox/formal/{comercio}_{leak_id}.md` con ambos escritos (UNE y PROFECO), los datos del cargo y los pasos para presentarlo manualmente.
- El payload nunca incluye destinatario de correo (`to`), marca `dry_only: true` y `sendable: false`, y no existe ruta de envío en el ejecutor (`executor` rechaza cualquier intento de envío).
- Al igual que las plantillas de correo, si faltan datos del perfil se conservan los marcadores `[TU NOMBRE]`, `[ÚLTIMOS 4 DÍGITOS]` y `[NOMBRE DE TU BANCO]`. Nunca se recortan números de tarjeta completos.

