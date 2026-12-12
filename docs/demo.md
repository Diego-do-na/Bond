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
