# Revisión UX v2

## Checklist

| Revisión | Estado | Evidencia |
|---|---|---|
| Cinco estados por pantalla (vacío útil, cargando con presencia, datos, error con reintento y éxito) | ✅ | Pruebas de Inicio, Fugas, Dinero, Apps y pestañas de Agentes listadas abajo. El shell también ofrece reintento explícito para privacidad y contador de fugas. |
| Contraste AA en noche y claro | ✅ | Pares de texto y tono sobre sus superficies de tema medidos desde `globals.css`; el menor contraste de texto normal fue 5.55:1 (claro, texto secundario). |
| Foco visible por teclado | ✅ | `:focus-visible` global usa anillo de 2 px; pruebas de accesibilidad y navegación por teclado de Inicio, tablas, pestañas y paneles. |
| Barra lateral colapsada a 900 px | ✅ | Se colapsa automáticamente hasta 1023 px; prueba del cambio de ancho en `App.test.tsx`. |
| Sin errores de consola de la aplicación | ✅ | Las pruebas frontend concluyeron sin errores de aplicación. Hay avisos `act(...)` de React Testing Library en algunas pruebas; no son errores de ejecución del producto. |
| Ninguna sección queda vacía con los datos sintéticos de demostración | ✅ | Las pruebas de pantallas renderizan los fixtures con datos; `tests/test_e2e_v2.py` y `tests/test_api_v2_contract.py` pasan. |
| Periodo y cifras coherentes entre Inicio, Fugas y Dinero | ✅ | Los tres consumen la API v2 y el periodo global; Inicio ahora envía ese periodo también al Consultor. Los contratos v2 de backend pasan. No se comparan métricas distintas (por ejemplo, ahorro anual de Fugas contra gasto mensual de Dinero) como si fueran el mismo valor. |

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

## Validación ejecutada

- `npm --prefix web run test -- --run`: 23 archivos y 199 pruebas aprobadas.
- `npm --prefix web run build`: aprobado.
- `.venv/bin/pytest tests/test_api_v2_contract.py tests/test_e2e_v2.py -q`: 80 pruebas aprobadas.

El recorrido manual de `make demo-video` no se pudo completar en este entorno: el target siembra y modifica datos runtime fuera del alcance frontend y mantiene servidor interactivo; no había navegador disponible para obtener capturas. Las pruebas ejercitan la pantalla con fixtures sin red.
