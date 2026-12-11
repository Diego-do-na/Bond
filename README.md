# Bond

Bond detecta fugas de dinero en estados de cuenta y ayuda a actuar sobre ellas sin chat, con privacidad local y agentes especializados.

**Para quién:** personas y PyMEs que quieren encontrar suscripciones, cargos duplicados y comisiones evitables, y sustituir software sencillo por una mini-app propia.

> **GIF o captura de la demo:** placeholder para `docs/capturas/bond-demo.gif` (pendiente de grabación).

## Cómo correrlo

Requisitos: macOS, Linux o WSL; Python 3.11 o superior; Node.js 20 y npm; Git.

1. Clona el proyecto:

   ```bash
   git clone https://github.com/Diego-do-na/Bond.git && cd Bond
   ```
2. Instala las dependencias de Python y web:

   ```bash
   make install && npm ci --prefix web
   ```
3. Crea la configuración local:

   ```bash
   cp .env.example .env
   ```
4. Inicia la demo:

   ```bash
   make demo
   ```
5. Abre la interfaz (el lanzador también intenta abrirla automáticamente):

   ```bash
   open http://localhost:5173
   ```

En la pantalla inicial, pulsa **Probar con datos de ejemplo** y sigue el
análisis hasta **Resumen**. Sin claves, la demo usa respuestas deterministas en
modo `dry`; no requiere Ollama, Claude ni un servidor `bond-host`. El
[lanzador](scripts/demo.sh) genera datos sintéticos si faltan y detiene sus
servicios con Ctrl+C. Consulta [requisitos y puertos](docs/demo.md).

## Cómo funciona por dentro

`bond-core` analiza los datos localmente, presenta fugas y acciones, y publica mini-apps en un runtime React local o en `bond-host`. El [diagrama y las decisiones de arquitectura](docs/arquitectura.md) detallan los componentes y los límites de datos.

## Cómo se usaron agentes de IA

Un coordinador organiza al Auditor (detecta fugas), al Negociador (recomienda acciones) y al Constructor (evalúa y propone mini-apps). Sus avances y decisiones se muestran en el panel. Las herramientas de negocio restringen las acciones; sin clave de Claude el modo `dry` sigue un flujo determinista. Consulta [Agentes](docs/agentes.md).

## Privacidad

Los estados de cuenta crudos no salen de la computadora: la cadena local
descarta encabezados, tacha patrones conocidos y verifica residuos; las
transacciones ya tachadas permanecen locales. La auditoría conserva hashes y
conteos, nunca la línea original. Solo texto que ya pasó por
`bond.privacy.pipeline` puede llegar a Claude; la publicación remota envía la
especificación y los datos de ejemplo de la mini-app, nunca las transacciones.
Sin Ollama local, Bond no garantiza detectar todos los nombres propios dentro
de conceptos. Detalles y límites exactos en [Privacidad](docs/privacidad.md).

## Limitaciones honestas

- CSV es la entrada principal; el soporte PDF es opcional y depende de que el parser reconozca su tabla.
- En modo `dry`, los correos se preparan en `outbox/`; el envío real requiere configurar proveedor, lista blanca y datos del usuario.
- Solo familias concretas de software pueden convertirse en mini-apps. La corrida sintética estándar no incluye necesariamente un comercio elegible y `/apps/propose` puede responder `422 not_replaceable`.
- Ollama refuerza el tachado de nombres, pero Bond continúa sin él y no promete 100 % de recall de nombres propios.
- La demo local publica en `localhost`; publicar en `bond-host` requiere desplegarlo y configurar sus credenciales.
- El corpus es ficticio y sirve para una demostración, no para medir resultados financieros reales.

## Equipo

Equipo Bond. **Integrantes:** completar con los nombres de las personas participantes antes de la entrega.

## Más información

- [API y colección REST Client](docs/api.md) · [Solicitudes listas para ejecutar](docs/bond.http)
- [Entrega para el Deskathon](docs/entrega.md)
- [Video y preparación de la demo](docs/video.md)
