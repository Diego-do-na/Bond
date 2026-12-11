# Lista de verificación UX y accesibilidad

## Alcance revisado

- [x] Terminos es-MX definidos: `fuga`, `baja`, `reclamo`, `mini-app`.
- [x] Contraste AA comprobado para los pares principales de texto y botones.
- [x] Foco visible definido por el sistema global con `:focus-visible`.
- [x] Tamaño objetivo mínimo definido en `md` y `lg`: 44 px y 52 px.
- [x] Navegación por teclado cubierta por el test de accesibilidad.
- [x] Etiquetas de controles comprobadas con roles y nombres accesibles.
- [x] Catálogo `web/src/i18n/es.ts` creado para centralizar los textos.
- [ ] Reemplazo completo de literales en todas las pantallas; depende de ampliar el alcance de archivos.
- [ ] Captura visual verificada a 375×667 y 1280 px en navegador real.
- [ ] Ejecución de axe-core sobre las siete pantallas en navegador real.

## Pendiente

- Ejecutar la prueba manual en 375×667 y 1280 px.
- Ejecutar axe-core o Playwright con axe cuando esté disponible en las dependencias del proyecto.
- Corregir cualquier desborde, control menor de 44 px o nombre accesible detectado fuera de este alcance.
