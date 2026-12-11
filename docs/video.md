# Guion de video — Bond

Duración objetivo: 1:50 de locución (máximo 1:50). Grabación total: 2:00.

## Secuencia

| Tiempo | Toma y clic exactos | Voz en off (es-MX, máx. 35 palabras por bloque) | Texto en pantalla |
|---|---|---|---|
| 0:00–0:15 | Pantalla de **Subir** a 1280 px. Mostrar el encabezado de Bond y el aviso inferior. Sin clic. | Bond encuentra fugas de dinero que pasan desapercibidas y reemplaza SaaS innecesarios por mini-apps propias. Todo inicia con un estado de cuenta: sin chat y sin envíos manuales. | “Tus datos se tachan en tu compu antes de salir a internet” |
| 0:15–0:35 | Continuar en **Subir**. Cargar los seis CSV sintéticos con el selector de archivos y pulsar **Analizar**. Cuando avance, mostrar **Tachado** y pulsar **Ver muestra** si está disponible. | Los estados se generan con datos ficticios. Primero se tachan nombres, cuentas y contactos. Las líneas originales quedan fuera de la nube. | “147 movimientos · 14 nombres · 3 cuentas · 2 correos tachados” |
| 0:35–0:55 | Pantalla **Agentes trabajando**. Mantener visibles las tarjetas del coordinador, Auditor, Negociador y Constructor; dejar correr los eventos SSE. | El coordinador reparte el trabajo: el Auditor detecta cargos, el Negociador decide cómo actuar y el Constructor propone reemplazos. Cada decisión muestra su herramienta y su resultado. | “Auditor: detecta · Negociador: decide · Constructor: reemplaza” |
| 0:55–1:05 | Permitir el avance automático a **Reporte de fugas**. Señalar el ahorro anual y una tarjeta por fuga. | Se presentan fugas con evidencia, confianza y ahorro mensual y anual. No hace falta interpretar tablas ni enviar mensajes. | “Ahorro anual estimado” + tres tarjetas visibles |
| 1:05–1:20 | Pantalla **Acciones**. Pulsar **Enviar baja** en una acción elegible de Sports World o Disney+. Confirmar una vez si aparece el diálogo. | Bond redacta la baja y la envía por el adaptador configurado. En el demo, el modo seguro deja el correo preparado y muestra la confirmación. | “Enviado a [servicio]” + hora |
| 1:20–1:30 | Mantener **Acciones** y mostrar el resumen de acciones. Cambiar a la pestaña previamente abierta del correo receptor; detenerla en el mensaje de baja recién preparado. | La bandeja receptora prueba el cierre real: asunto en español, cuerpo formal y datos mínimos. Después volvemos al flujo de Bond. | “Confirmación por escrito” |
| 1:30–1:45 | Volver a Bond, pantalla **Mini-app**. Pulsar **Publicar** y abrir el enlace generado. En el celular, escribir “agrega campo de descuento” y enviar. | El Constructor publica un cotizador propio. Desde el celular se cambia con una instrucción; la versión agrega el campo y conserva los datos existentes. | “Cotizador publicado” + “Versión actualizada” |
| 1:45–2:00 | Pantalla **Resumen**. Mostrar ahorro anual, acciones ejecutadas y apps creadas. Luego mostrar una imagen final de arquitectura describiendo si no existe `docs/arquitectura.png`. | Todo funciona en una sola línea: datos locales privados, agentes de decisión y una app publicada. Bond reemplaza suscripciones sin volver a una caja de chat. | “Ahorro anual · 1 acción ejecutada · 1 mini-app publicada” |

## Locución total

La locución anterior suma 192 palabras: a 140 palabras por minuto dura aproximadamente 1:22, por debajo del límite de 1:50.

## Preparación previa

- Ejecutar `python scripts/gen_synthetic.py --months 6 --seed 42 --out data/synthetic/ --start 2026-06` y confirmar que existen los seis CSV.
- Abrir Bond en `http://localhost:5173` y cargar el ejemplo desde **Subir**.
- Tener abierta una pestaña de la bandeja receptora del equipo, sin información real.
- Tener el celular conectado a la misma red y con el enlace de publicación listo en el navegador.
- Tener Ollama disponible con `qwen3.5:9b`, o seleccionar el modo `dry` con respuestas deterministas y sin claves.
- Preparar una captura reciente de **Agentes trabajando**, una del **Reporte**, una de **Acciones** y una de **Resumen**.
- Configurar solo destinatarios sintéticos incluidos en la lista blanca y usar `EMAIL_PROVIDER=dry` por defecto.
- Tener `docs/arquitectura.png` listo si se genera; si no, usar la toma final con un diagrama legible basado en el bloque de arquitectura siguiente.

## Toma final de arquitectura

Si existe `docs/arquitectura.png`, mostrar esa imagen completa durante los últimos 10 segundos.

Si no existe, mostrar un diagrama estático con estos bloques y flechas:

```text
[Usuario móvil/escritorio]
          |
          v
[Estados CSV] --> [bond-core local]
                       |
       ingest -> privacidad -> fugas -> agentes
                       |
      Ollama local / Claude con texto tachado
                       |
       acciones SMTP/Resend --> [Bandeja]
                       |
       publicación de especificación --> [bond-host]
                                             |
                                   [Postgres + mini-app]
```

Destacar: “los datos crudos nunca salen”; “solo texto tachado llega a la nube”; “mini-app publicada sin generar código”.

## Plan B

- **Ollama o red falla:** continuar en modo `dry`; las decisiones, el reporte y el enlace siguen siendo reproducibles.
- **El correo no se envía:** mostrar el `.eml` generado en `outbox/` y comentar que el demo usa confirmación segura, sin fingir entrega.
- **La publicación falla:** mostrar la especificación del cotizador y una captura de la mini-app ya publicada; no improvisar una pantalla.
- **El enlace móvil no abre:** mantener la versión móvil abierta en otra pestaña y hacer la edición en esa vista.
- **SSE se queda congelado:** mostrar la captura preparada de los agentes y avanzar manualmente a Reporte.
- **Falla una pantalla:** detener, volver a una captura válida con el mismo título, reanudar con la siguiente toma y conservar el cierre de 10 segundos.
