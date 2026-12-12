# Revisión UX v2

## Checklist

| Revisión | Estado | Evidencia |
|---|---|---|
| Cinco estados por pantalla (vacío útil, carga, datos, error y éxito) | Cubierto por pruebas existentes | Casos por sección listados abajo; esta integración ejecutó solo los archivos indicados en “Validación”. |
| Contraste AA en noche y claro | Parcial | Tokens de texto y superficies en `globals.css`; `a11y.test.tsx` comprueba pares principales. No se hizo medición exhaustiva por componente. |
| Foco visible por teclado | Cubierto por tokens globales y pruebas | `:focus-visible` global usa anillo de 2 px; se conservan roles y selectores. |
| Barra lateral colapsada a 900 px | Cumple | El shell colapsa al bajar de 1024 px; 900 px queda dentro del estado colapsado. |
| Encabezados y ritmo entre secciones | Normalizado | Títulos de Fugas, Dinero, Apps y Agentes usan escala 32–44 px; separación de encabezado de 24 px y ritmo vertical de 24–64 px. Inicio conserva su hero dominante. |
| Radios cero y paleta verde-bosque heredada | Parcial por scope | No quedan colores verde-bosque en `web/src`. Sigue un `border-radius: 0` en `components/ui/Input.module.css`, excluido del scope. |
| Movimiento continuo y preferencia reducida | Cubierto en las escenas auditadas | Los pulsos de presencia y privacidad son finitos; Equipo comparte su control de pausa con el fondo WebGPU. Presentación y constelaciones conservan controles accesibles. |
| Revisión visual en navegador | Pendiente | No se contó con navegador para inspeccionar noche/claro en escritorio y móvil; se comprobará el servidor Vite con mock y una solicitud HTTP local. |

### Estados cubiertos por pruebas

| Sección | Pruebas |
|---|---|
| Inicio | `web/src/screens/home/HomeScreen.test.tsx`: pregunta y respuesta, widgets, estado inicial/análisis, fallo con reintento, historial y propuestas. |
| Fugas | `web/src/screens/fugas/FugasScreen.test.tsx`: espera, error/reintento, vacío, lista, filtros, drawer y cambios de estado. |
| Dinero | `web/src/screens/dinero/DineroScreen.test.tsx`: KPIs y gráficas, carga, error/reintento, periodo sin datos y Fuentes. |
| Apps | `web/src/screens/apps/AppsScreen.test.tsx`: carga, error/reintento, catálogo vacío, galería, plantillas y ruta no encontrada. |
| Agentes | `TeamTab.test.tsx`, `ActivityTab.test.tsx`, `CreateTab.test.tsx`, `PrivacyTab.test.tsx` y `ConnectTab.test.tsx`: cada pestaña cubre carga, error/reintento, vacío útil y datos/éxito. |

### Descripciones de capturas

Estas descripciones sirven como guía de captura para el recorrido con el seed sintético; no se adjuntan imágenes binarias ni se hizo una revisión visual en navegador.

1. **Inicio (`#/inicio`)**: modo noche, periodo global visible, saludo y caja de pregunta; debajo, propuestas “Bond notó” y widgets fijados con cifras. En primera ejecución, la misma zona ofrece soltar archivos o iniciar el análisis de ejemplo.
2. **Fugas (`#/fugas`)**: KPIs de ahorro, pestañas por estado y tabla densa; al abrir una fila, drawer con timeline, explicación, confianza y acciones disponibles.
3. **Dinero (`#/dinero`)**: ingresos, gastos y balance en KPIs, categorías y tendencia con pronóstico; la pestaña Fuentes presenta estados cargados y carpeta vigilada.
4. **Apps (`#/apps`)**: galería de apps y catálogo de plantillas; al abrir una app, detalle con versiones y diff antes de aplicar cambios.
5. **Agentes (`#/agentes/equipo`)**: mapa de equipo conectado, tarjetas de agentes y estado; las pestañas restantes muestran actividad, creación, privacidad y conexión MCP.
6. **Accesibilidad/responsivo**: las mismas pantallas en modo claro y a 900 px, con anillo de foco visible y barra lateral colapsada.

## Validación de esta integración

- `npm --prefix web run build`: aprobado (Vite mantiene el aviso existente de chunk mayor a 500 kB).
- Pruebas enfocadas de Fugas, Dinero, Apps, Equipo de Agentes, Inicio, accesibilidad, paleta, presentación y vGPU: 9 archivos, 74 pruebas aprobadas. `App.test.tsx` se ejecutó por separado y falla en el caso de almacenamiento bloqueado, que conserva la preferencia guardada dentro de la misma prueba.
- `VITE_BOND_MOCK=1 npm --prefix web run dev -- --host 127.0.0.1`: el servidor responde HTTP 200. No se recorrió la navegación ni se inspeccionaron capturas con navegador.
- No se ejecutaron el conjunto completo de `web/` ni pruebas backend; la política de trabajo paralelo limita la verificación a los casos pertinentes.
