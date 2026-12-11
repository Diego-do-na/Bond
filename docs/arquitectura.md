# Arquitectura de Bond

`bond-core` corre en la computadora de la persona usuaria. La frontera de
privacidad separa el procesamiento de los estados originales de las llamadas a
servicios externos: hacia Claude solo puede salir texto ya tachado; hacia
`bond-host`, la especificación y el seed de ejemplo de una mini-app, no los
movimientos bancarios.

## Componentes y frontera de privacidad

Fuente Mermaid del diagrama de componentes: [arquitectura.mmd](arquitectura.mmd).

El diagrama es una fuente Mermaid enlazada (GitHub renderiza bloques Mermaid
integrados en Markdown, pero no muestra automáticamente un archivo `.mmd` como
imagen). La sintaxis de ambos diagramas pasó el parser Mermaid. El intento de render con
`npx @mermaid-js/mermaid-cli` quedó bloqueado por la ausencia de
`chrome-headless-shell`; no se generó `docs/arquitectura.png`.
Para exportar cuando haya un navegador compatible: `mmdc -i
docs/arquitectura.mmd -o docs/arquitectura.png`.

## Secuencia de un run

```mermaid
sequenceDiagram
    autonumber
    actor U as Persona usuaria
    participant W as React web local
    participant C as bond-core local
    participant P as Privacy pipeline local
    participant O as Ollama local via Tailscale
    participant A as API de Claude
    participant K as Coordinador
    participant S as Especialistas
    participant H as bond-host y Postgres
    participant R as Runtime React

    U->>W: Selecciona CSV(s) o corpus demo
    W->>C: POST /runs
    rect rgb(233, 244, 255)
        Note over C,P: Frontera local: los estados crudos permanecen en la computadora
        C->>P: Ingesta, normaliza y envía movimientos
        P->>P: Descarta encabezados, redacta regex, verifica y audita
        opt Refuerzo opcional para nombres
            P->>O: Solo texto post-regex
            O-->>P: Texto redactado o sin respuesta
        end
        P-->>C: Transacciones tachadas, conteos y muestra segura
    end
    opt Modo live con clave y texto ya redactado
        C->>A: Prompt seguro por adaptador LLM
        A-->>C: Salida del modelo
    end
    C->>K: Ejecuta auditoría y política por fuga
    K->>S: Auditor detecta, Negociador decide
    opt Software compatible
        K->>S: Constructor evalúa y propone MiniAppSpec
    end
    S-->>K: Reporte, acciones propuestas y spec opcional
    K-->>C: Persiste resultados y eventos
    C-->>W: SSE, reporte y acciones para revisión
    U->>W: Confirma una acción
    W->>C: POST /actions/{action_id}/confirm
    C-->>W: Estado de la acción
    opt Mini-app confirmada y guardada
        W->>C: POST /apps/{spec_id}/publish
        alt bond-host configurado
            C->>H: Spec y seed (sin transacciones)
            H->>H: Guarda spec/datos en Postgres
            H-->>C: URL y versión
            H->>R: Sirve runtime React
        else Publicación local
            C->>C: Materializa spec y seed en la DB local
            C-->>W: URL /a/{app_id}
        end
        U->>R: Abre y edita la mini-app
    end
```

## Decisiones D1–D17

| ID | Decisión resumida | Por qué |
|---|---|---|
| D1 | Backend Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2 y pytest. | API tipada, persistencia y pruebas en el mismo stack. |
| D2 | React 18, Vite y TypeScript; una interfaz adaptable a móvil y escritorio. | Una sola UI para la demo completa. |
| D3 | Claude API detrás de `bond.core.llm`; claves locales por desarrollador y límite de gasto para demo. | Concentrar proveedor, costos y guardas en un adaptador. |
| D4 | Ollama local (preferencia vía Tailscale; respaldo local), solo como refuerzo de tachado de nombres. | Privacidad y continuidad si el modelo local no responde. |
| D5 | `bond-core` local; solo texto ya redactado llega a Claude y solo spec/seed de app a `bond-host`. | Los estados crudos no dejan el equipo. |
| D6 | SMTP o Resend con confirmación, lista blanca y `dry` como proveedor predeterminado. | Evitar envíos accidentales durante desarrollo y demo. |
| D7 | Mini-apps declarativas: spec, motor de datos y runtime React genérico; las ediciones son diffs y migraciones, no código generado. | Controlar el alcance y preservar datos en actualizaciones. |
| D8 | Caso de demo: cotizador con clientes, productos, partidas e IVA de 16 %. | Enseñar CRUD, fórmulas, vistas y edición con un caso simple. |
| D9 | `bond-host` con FastAPI/Postgres; `bond-core` no se aloja. | Mantener local el procesamiento financiero y separar el hosting de apps. |
| D10 | Fugas prioritarias: suscripción fantasma, aumento de precio y duplicado; comisiones después. | Priorizar patrones demostrables en estados de cuenta. |
| D11 | CSV es obligatorio/prioritario; PDF es opcional. | Reducir incertidumbre de parsing para entregar un flujo útil. |
| D12 | Si falta tiempo se recorta PDF, comisiones y extras; se conserva el hilo mínimo CSV→privacidad→fugas→acción→mini-app. | Proteger el flujo punta a punta. |
| D13 | No construir el extra de Deska salvo que el flujo principal ya esté listo. | Evitar desviar esfuerzo del producto central. |
| D14 | Congelar código el viernes por la noche, grabar el sábado y entregar antes del mediodía. | Reservar tiempo para validar y presentar. |
| D15 | Cauce es herramienta de coordinación de desarrollo, no componente del producto entregado. | Separar proceso de construcción de la arquitectura de Bond. |
| D16 | Dividir el trabajo en cuatro rebanadas humanas: ingest/privacidad; fugas/agentes; replace/host; web/actions/demo/documentación. | Permitir trabajo paralelo con límites de archivos. |
| D17 | Interfaz, correos y textos al usuario en español de México; código y commits en inglés. | Consistencia para las personas usuarias y el equipo. |

## Componentes y límites

- **React web local (`web/`):** carga archivos, muestra progreso SSE, privacidad,
  reporte, acciones y resumen. No contiene el estado crudo una vez enviado a
  `bond-core`.
- **`bond-core` local:** API, ingesta, privacidad, detección, coordinación,
  acciones y motor local de mini-apps.
- **Ollama:** opcional y local o accesible por Tailscale; ayuda a tachar nombres
  que regex no identifica. La garantía de nombres propios es menor si no está
  disponible.
- **Claude API:** solo modo `live`, mediante `bond.core.llm` con datos de run ya
  redactados; sin clave se usa modo `dry`.
- **`bond-host` y Postgres:** alojan la spec y los datos propios de la
  mini-app, no los estados de cuenta.
- **Runtime React:** renderiza vistas genéricas de la spec; puede servirse desde
  el host o desde el runtime local integrado en `bond-core`.

Más detalles: [privacidad](privacidad.md), [agentes](agentes.md),
[mini-apps](miniapps.md) y [bond-host](host.md).
