# Desplegar bond-host

bond-host corre en un contenedor (`host/Dockerfile`) con Postgres. Aquí están los pasos para probarlo local, para Render y para Fly. Después de cualquiera de los tres, configura bond-core (sección final).

La imagen:

- Compila el runtime React (`host/web`) si tiene `package.json`; si no, se publica sin él y la API funciona igual.
- Acepta `DATABASE_URL` como `postgres://…` o `postgresql://…` (lo convierte a `postgresql+psycopg://`). Sin `DATABASE_URL` usa SQLite en `/data`, que **no persiste** en los planes gratuitos.
- Toma `PUBLIC_URL` de `RENDER_EXTERNAL_URL` (Render) o `https://$FLY_APP_NAME.fly.dev` (Fly) si no la defines.
- Escucha en `$PORT` (8080 por defecto) y expone `/health` para los health checks.

## 1. Local con Docker

Desde la raíz del repo (Docker Desktop encendido):

```bash
docker build -t bond-host -f host/Dockerfile .
docker run --rm -p 8080:8080 -e BOND_HOST_TOKEN=token-local -e DATABASE_URL=sqlite:////tmp/bond_host.db bond-host
curl http://localhost:8080/health      # {"status":"ok"}
```

Con Postgres local:

```bash
docker run --rm -d --name bond-pg -e POSTGRES_PASSWORD=bond -p 5432:5432 postgres:16
docker run --rm -p 8080:8080 -e BOND_HOST_TOKEN=token-local \
  -e DATABASE_URL=postgresql://postgres:bond@host.docker.internal:5432/postgres bond-host
```

Opcional: `cp host/.dockerignore host/Dockerfile.dockerignore` para no mandar `.venv`, `node_modules` ni `.env` al contexto de build.

## 2. Render (Blueprint)

1. Sube el repo a GitHub (ya está).
2. En <https://dashboard.render.com>: **New → Blueprint** → elige el repo.
3. En **Blueprint Path** escribe `host/render.yaml` → **Apply**. Render crea:
   - `bond-host-db`: Postgres gratuito (Render lo borra a los 30 días en el plan gratuito; para la demo alcanza).
   - `bond-host`: servicio web Docker con `DATABASE_URL` ligado a la base, `BOND_HOST_TOKEN` generado y health check en `/health`.
4. Te pedirá `ANTHROPIC_API_KEY` (opcional; déjalo vacío para usar las reglas de edición sin red).
5. Espera a que el deploy diga **Live**. La URL pública está arriba en la página del servicio: `https://bond-host-XXXX.onrender.com`. Pruébala: `curl https://bond-host-XXXX.onrender.com/health`.
6. Copia el token: servicio **bond-host → Environment → BOND_HOST_TOKEN → (ojo) copiar**.

Notas: el plan gratuito duerme el servicio tras 15 min sin tráfico; la primera petición tarda ~1 min. Abre `/health` unos minutos antes de la demo.

## 3. Fly.io

Requiere `flyctl` (`iwr https://fly.io/install.ps1 -useb | iex` en PowerShell, o <https://fly.io/docs/flyctl/install/>) y `fly auth login`.

1. Cambia `app = "bond-host"` en `host/fly.toml` por un nombre único (por ejemplo `bond-host-equipo`).
2. Crea la app sin desplegar, desde la raíz del repo:

   ```bash
   fly launch --no-deploy --copy-config --config host/fly.toml --dockerfile host/Dockerfile
   ```

3. Base de datos. Cualquier Postgres sirve; pon su URL como secreto:

   ```bash
   fly secrets set DATABASE_URL="postgres://usuario:clave@host:5432/base" --config host/fly.toml
   ```

   Si usas Postgres de Fly, `fly postgres attach <nombre-del-cluster> --config host/fly.toml` define `DATABASE_URL` por ti. Neon o Supabase (plan gratuito) también funcionan con su cadena de conexión.
4. Token de servicio (genera uno largo y guárdalo para bond-core):

   ```bash
   fly secrets set BOND_HOST_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')" --config host/fly.toml
   ```

   Opcional: `fly secrets set ANTHROPIC_API_KEY=... --config host/fly.toml`.
5. Despliega:

   ```bash
   fly deploy . --config host/fly.toml --dockerfile host/Dockerfile
   ```

6. URL pública: `https://<app>.fly.dev` (también con `fly status --config host/fly.toml`). Prueba `curl https://<app>.fly.dev/health`.

Las máquinas se apagan sin tráfico (`auto_stop_machines`) y arrancan con la primera petición en unos segundos.

## 4. Conectar bond-core

En el `.env` de bond-core (la compu del usuario):

```
BOND_HOST_URL=https://bond-host-XXXX.onrender.com   # o https://<app>.fly.dev
BOND_HOST_TOKEN=<el mismo token del host>
```

Con eso, `POST /apps/{spec_id}/publish` publica en el host y devuelve `https://…/a/{id}`. Si el host no responde, bond-core publica en modo local (`http://localhost:8000/a/{id}`).

Comprobación rápida desde la raíz del repo:

```bash
curl -X POST "$BOND_HOST_URL/apps" -H "X-Bond-Token: $BOND_HOST_TOKEN" -H "Content-Type: application/json" \
  -d "{\"spec\": $(python -c "from bond.replace.examples.cotizador import COTIZADOR; print(COTIZADOR.model_dump_json())")}"
# {"id":"cotizador","app_id":"cotizador","version":1,"url":"https://…/a/cotizador"}
```
