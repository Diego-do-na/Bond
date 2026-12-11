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
