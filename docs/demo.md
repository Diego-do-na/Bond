# Correr la demo

Requisitos: Python 3.11, Node.js 20 y npm. Desde la raíz del repositorio, instala
las dependencias una vez:

```bash
make install
npm ci --prefix web
```

Inicia Bond con:

```bash
make demo
```

El script crea `.env` desde `.env.example` si hace falta; sin claves, Bond corre
en modo `dry`. También genera los seis estados de cuenta ficticios en
`data/synthetic/` si aún no existen. Abre `http://localhost:5173` y mantiene
activos los servicios hasta que presiones Ctrl+C.

| Servicio | URL | Puerto |
|---|---|---:|
| Interfaz web (Vite) | `http://localhost:5173` | 5173 |
| API de Bond (FastAPI) | `http://localhost:8000` | 8000 |

Con `BOND_HOST_URL` vacío, Bond usa el publicador local integrado en core; no se
requiere iniciar otro servidor. Si se configura `BOND_HOST_URL`, core usa ese
host externo. La demo no inicia `bond-host`.

Para borrar la base local predeterminada y los correos de prueba generados:

```bash
bash scripts/demo_reset.sh
```

Este reset elimina `bond.db` y `outbox/`; no toca los estados sintéticos ni
ninguna base indicada por una URL personalizada.

## Bandeja (carpeta vigilada)

Al iniciar la API, Bond vigila la carpeta `BOND_WATCH_DIR` (por defecto `./bandeja`, se crea sola).
Cada 2 segundos revisa si hay archivos `.csv` o `.pdf`. Cuando un archivo ya no cambia de tamaño
entre dos revisiones (es decir, terminó de copiarse), Bond crea una corrida igual que `POST /runs`
y mueve el archivo a `bandeja/procesados/`. Si falla, va a `bandeja/con_error/`.

1. Inicia la demo con `make demo`.
2. Copia un estado de cuenta (por ejemplo `data/synthetic/2026-06.csv`) a `bandeja/`.
3. En unos 4 segundos aparece en `bandeja/procesados/` y sus datos se suman al workspace.

Además, cada `BOND_REANALYZE_MINUTES` minutos (por defecto 30) Bond reanaliza el workspace completo.
Para apagar la bandeja y el reanálisis, deja `BOND_WATCH_DIR=` vacío en `.env`.

## Demo viva (para el video)

### Preparación

```bash
make demo-video      # BOND_DEMO=1: siembra el historial y levanta API + web
```

`scripts/seed_demo.py` borra todo el estado local y deja, con datos sintéticos y sin red:

- Historial de cinco meses (2026-06 a 2026-10) como corridas `demo-AAAA-MM`.
- `data/demo_drop/2026-11.csv`: el estado de cuenta que se suelta en la bandeja durante el video.
- Tres widgets fijados: gasto en comida este mes, suscripciones del trimestre e ingresos vs gastos.
- El agente propio «Uber > $1,500», el cotizador publicado y dos conversaciones de ejemplo.
- Sports World como `resolved_verified`, con su verificación de ahorro.
- Propuestas de «Bond notó» ya generadas.

`scripts/demo.sh` crea la bandeja (`./bandeja`) y exporta `BOND_WATCH_DIR` para que la API la vigile.
Solo siembra, sin levantar nada: `BOND_DEMO=1 .venv/bin/python scripts/seed_demo.py`.

**Reinicio en un clic** (entre tomas, con la API corriendo con `BOND_DEMO=1`):

```bash
curl -X POST http://localhost:8000/v2/demo/reset
```

Es idempotente: responde `{"status": "ok", "seeded": {…}}` y deja la demo como al inicio. Sin
`BOND_DEMO=1` responde `403 demo_disabled`. Recarga la web después del reinicio.

### Guion paso a paso

1. **Inicio.** Muestra el panel: dinero detectado al año, el ahorro ya confirmado de Sports World y los
   tres widgets fijados. Di: «Bond ya lleva cinco meses de historial».
2. **Fugas.** Abre Sports World: aparece como ahorro verificado (el cargo desapareció). Abre otra fuga
   (Netflix o Spotify) para enseñar cómo se ve una por resolver.
3. **Soltar el estado de cuenta.** Arrastra `data/demo_drop/2026-11.csv` a la carpeta `bandeja/`. En unos
   4 segundos pasa a `bandeja/procesados/` y Bond lo analiza solo, sin botones.
4. **Ver el efecto.** Regresa a Inicio: los widgets «este mes» saltan a noviembre y aparecen propuestas
   nuevas en «Bond notó».
5. **Preguntar al Consultor.** Pregunta «¿Cuánto gasté en comida este mes?» y luego «¿Y el mes pasado?».
   Muestra «¿Cómo lo calculé?» y fija la respuesta como widget.
6. **Agente propio.** En Agentes enseña «Uber > $1,500»: avisa cuando los cargos de Uber pasan de $1,500
   al mes. Pulsa «Probar con mi historial» para ver cuándo habría saltado.
7. **Reemplazar un SaaS.** En Apps abre el cotizador ya publicado y agrega un registro.
8. **Cierre.** Privacidad: muestra qué salió de tu equipo (nada sin tachar) y el modo avión.
9. **Repetir.** `POST /v2/demo/reset` y vuelve a empezar; el archivo de noviembre queda de nuevo en
   `data/demo_drop/`.
