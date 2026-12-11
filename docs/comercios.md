# Comercios reconocidos

Catálogo de `src/bond/ingest/merchants.py`. No distingue mayúsculas y gana el primer patrón que coincide.

| Canónico | Categoría | Ejemplo de descripción |
|---|---|---|
| Netflix | `streaming` | `NETFLIX.COM` |
| Spotify | `streaming` | `SPOTIFY P2A1B2C3` |
| Disney+ | `streaming` | `DISNEY PLUS` |
| HBO Max | `streaming` | `HBO MAX` |
| Amazon Prime | `streaming` | `AMAZON PRIME` |
| YouTube Premium | `streaming` | `GOOGLE *YOUTUBEPREMIUM` |
| Apple Music | `streaming` | `APPLE MUSIC` |
| iCloud | `software` | `APPLE.COM/BILL ICLOUD` |
| Apple | `software` | `APPLE.COM/BILL` |
| Microsoft 365 | `software` | `MICROSOFT*365 PERSONAL` |
| Microsoft | `software` | `MICROSOFT STORE` |
| Google | `software` | `GOOGLE ONE` |
| Adobe | `software` | `ADOBE CREATIVE CLOUD` |
| Canva | `software` | `CANVA* PRO ANNUAL` |
| Dropbox | `software` | `DROPBOX PLUS` |
| Zoom | `software` | `ZOOM.US` |
| Slack | `software` | `SLACK T0123` |
| Notion | `software` | `NOTION LABS` |
| GitHub | `software` | `GITHUB INC` |
| Shopify | `software` | `SHOPIFY BILL` |
| Wix | `software` | `WIX.COM` |
| Squarespace | `software` | `SQUARESPACE INC` |
| Mailchimp | `software` | `MAILCHIMP` |
| HubSpot | `software` | `HUBSPOT` |
| QuickBooks | `software` | `INTUIT QUICKBOOKS` |
| Alegra | `software` | `ALEGRA SUSCRIPCION` |
| Bind | `software` | `BIND ERP` |
| Contpaqi | `software` | `CONTPAQI NUBE` |
| Duolingo | `software` | `DUOLINGO PLUS` |
| AWS | `software` | `AWS EMEA USD 12.40` |
| Telcel | `telecom` | `TELCEL RECARGA` |
| AT&T | `telecom` | `AT&T PAGO` |
| Telmex | `telecom` | `TELMEX RECIBO` |
| Totalplay | `telecom` | `TOTALPLAY` |
| Izzi | `telecom` | `IZZI TELECOM` |
| Megacable | `telecom` | `MEGACABLE` |
| CFE | `utilities` | `CFE SUMINISTRO`, `CFE SUMINISTRADOR` |
| Smart Fit | `gym` | `SMART FIT ANUALIDAD` |
| Sports World | `gym` | `SPORTS WORLD MENSUALIDAD` |
| Uber One | `delivery` | `UBER ONE` |
| Uber Eats | `delivery` | `UBER EATS` |
| Uber | `transport` | `UBER TRIP` |
| Rappi Pro | `delivery` | `RAPPI PRO` |
| Rappi | `delivery` | `RAPPI RESTAURANTE` |
| DiDi Food | `delivery` | `DIDI FOOD` |
| DiDi | `transport` | `DIDI VIAJE` |
| Mercado Libre | `marketplace` | `MERCADO LIBRE` |
| Amazon | `marketplace` | `AMAZON MX` |
| OXXO Gas | `fuel` | `OXXO GAS` |
| Pemex | `fuel` | `PEMEX 1234` |
| Gasolinera | `fuel` | `GASOLINERA DEL NORTE` |
| Walmart | `groceries` | `WALMART SUPERCENTER` |
| Bodega Aurrera | `groceries` | `BODEGA AURRERA` |
| Soriana | `groceries` | `SORIANA HIPER` |
| Chedraui | `groceries` | `CHEDRAUI` |
| La Comer | `groceries` | `LA COMER` |
| Costco | `groceries` | `COSTCO` |
| OXXO | `groceries` | `OXXO TIENDA` |
| Starbucks | `food` | `STARBUCKS` |
| Domino's | `food` | `DOMINOS PIZZA` |
| Farmacia | `health` | `FARMACIA GUADALAJARA` |
| Nómina | `payroll` | `PAGO DE NOMINA`, `NOMINA ACME SA` |
| SPEI recibido | `income` | `SPEI RECIBIDO CLIENTE` |
| Comisión bancaria | `bank_fee` | `COMISION MANEJO DE CUENTA`, `ANUALIDAD TARJETA ORO`, `INTERESES MORATORIOS`, `COMISION POR DISPOSICION` |

Lo que no coincide queda sin comercio y con categoría `other`.

## Categorías

`streaming`, `telecom`, `gym`, `software`, `transport`, `delivery`, `utilities`, `marketplace`, `bank_fee`, `payroll`, `groceries`, `fuel`, `food`, `health`, `income`, `other`.

Son servicios de uso opcional (`OPTIONAL_CATEGORIES`): `streaming`, `gym`, `software`, `delivery`.

## Cómo agregar un comercio

1. En la lista `MERCHANTS` agrega `_entry(r"PATRON", "Nombre", "categoría")`.
2. El patrón es una expresión regular. `~` significa separador opcional (espacio, `*`, `.`, `_` o `-`): `SMART~FIT` reconoce `SMARTFIT` y `SMART*FIT`.
3. Usa `\b` en nombres cortos para no coincidir dentro de otra palabra (`\bUBER\b`).
4. Pon lo específico antes de lo genérico (`Uber One` antes de `Uber`). Las comisiones bancarias genéricas van al final.
5. Agrega el ejemplo a esta tabla y corre `pytest tests/test_ingest_merchants.py -q`.
