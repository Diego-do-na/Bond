# Texto para la entrega del Deskathon

## Problema

Personas y pequeñas empresas pierden dinero entre suscripciones olvidadas, aumentos de precio, cobros duplicados y comisiones que no detectan en sus estados de cuenta. Revisar movimientos, contactar proveedores y buscar un reemplazo sencillo consume tiempo y expone información financiera. Bond propone una alternativa cero-chat: analiza los movimientos en la computadora del usuario, explica cada fuga con evidencia y prepara una acción o una mini-app cuando corresponde.

## Cómo se usa

Se inicia la demo local, se cargan estados de cuenta CSV (o los seis archivos sintéticos incluidos) y Bond muestra el tachado de privacidad, el trabajo de sus agentes, las fugas y sus ahorros estimados. La persona revisa la evidencia y confirma cada acción; en modo `dry`, los correos quedan preparados en `outbox/`. Para software de familias compatibles, el Constructor puede proponer una especificación de mini-app, publicarla en el runtime local o en `bond-host` y permitir ediciones en lenguaje natural. Sin claves, el modo `dry` mantiene el flujo determinista. La demo y sus cifras usan datos ficticios.

## Cómo se usaron agentes

Dentro del producto, un coordinador reparte el análisis entre el Auditor, que detecta y explica fugas; el Negociador, que recomienda cancelar, reclamar, reemplazar o ignorar; y el Constructor, que evalúa y propone mini-apps. Cada especialista usa herramientas tipadas y sus eventos y decisiones se muestran en pantalla. El modo `dry` permite una ejecución reproducible sin llamar a servicios externos; en modo `live`, Claude se usa mediante un adaptador único y recibe únicamente texto ya tachado. Ollama es local y solo refuerza la detección de nombres.

Cauce (orchestration/) fue nuestra herramienta de trabajo para coordinar agentes de código durante el evento; no forma parte del producto
