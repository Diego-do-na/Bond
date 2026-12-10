# Bond: cómo trabajamos con Cauce

Bond trae a Cauce adentro, en la carpeta `orchestration/`. Cauce reparte las tareas del proyecto entre nuestros agentes de código (Claude Code, Antigravity, Copilot, Cursor) para que trabajen en paralelo sin pisarse. Cada tarea se hace en su propia carpeta y su propia rama. Cuando una tarea termina, Cauce corre sus tests y la mergea a `main`. Todos vemos el mismo tablero, porque vive en este mismo repo.

## 1. Requisitos

1. macOS, Linux o WSL.
2. Python 3.10 o mayor, y git.
3. Al menos un agente instalado y con sesión iniciada: `claude`, `agy`, `copilot` o `cursor-agent`. No hace falta tenerlos todos.
4. Acceso de escritura (push) a este repo.

## 2. Instalación (una vez por compu, 5 minutos)

```bash
git clone https://github.com/Diego-do-na/Bond.git
cd Bond
./orchestration/cauce init
./orchestration/cauce install
```

`cauce init` crea el entorno de Python y te pregunta:

1. **Tu nombre.**
2. **Qué agentes usar en esta compu.** Solo te ofrece los que tienes instalados. Di que no a los que no tengas sesión o cuota.
3. **Agente ayudante**, el que hace revisiones y resúmenes. Si tienes `claude`, elige `claude`.
4. **Revisión automática, tarjetas de handoff y reanudar sesión:** responde que sí a las tres.
5. **Repo a trabajar:** **déjalo vacío** y presiona Enter. Cauce ya vive dentro de Bond.

`cauce install` deja el comando `cauce` disponible en cualquier carpeta. Si después de eso `cauce` no se encuentra, agrega esta línea a tu `~/.zshrc` y abre otra terminal:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

Para verificar que todo esté en verde:

```bash
cauce doctor
cauce caps
```

> Ojo en zsh: no pegues comandos que tengan comentarios con `#` al final de la línea. zsh los toma como parte del comando.

## 3. Cómo funciona

1. **El tablero** es la lista de tareas. Vive en `orchestration/tasks.yaml` y viaja con git, así que todos lo ven igual. Nunca se edita a mano.
2. **Cada tarea** tiene un scope (los archivos que puede tocar), dependencias (qué tareas deben terminar antes) y, a veces, tests.
3. **El router** decide qué tarea toma cada agente. Primero van las que desbloquean más trabajo y después las que mejor le quedan a ese agente. También escoge el modelo según la dificultad, y si una tarea falla, el siguiente intento usa uno más fuerte.
4. **Cada agente trabaja** en su propia carpeta, junto al repo (por ejemplo `../task-T005`), y en su propia rama (`task/T005`). Nunca toca `main` directo.
5. **Los agentes se pasan contexto.** Al terminar, cada agente deja un handoff: qué hizo, qué funciones expone y qué lecciones aprendió. Las tareas que dependen de esa lo reciben en su prompt, junto con un mapa del código y la lista de qué archivos están ocupando otros agentes.
6. **Al terminar una tarea,** Cauce revisa que no se haya salido de su scope, corre sus tests, la mergea a `main`, hace push y desbloquea las siguientes.

## 4. El día del hackathon

**Una sola persona arma el tablero** (Diego):

```bash
cauce plan SPEC.md
cauce plan SPEC.md --apply
```

El primer comando genera un borrador de tareas a partir del spec. El segundo lo agrega al tablero.

**Todos los demás:**

```bash
cauce status
cauce fleet
cauce dash
```

`status` muestra cómo va el tablero y qué tomaría cada agente. `fleet` abre una ventana por cada uno de tus agentes y los pone a trabajar. `dash` abre el dashboard en http://localhost:8000.

Cada ventana de `fleet` lanza su agente con la tarea ya cargada. Tú apruebas sus acciones como siempre. Cuando el agente termina, ves un resumen de la sesión y eliges:

| Tecla | Qué hace |
|---|---|
| `f` | Terminar: tests, merge a main y pasar a la siguiente tarea |
| `r` | Reabrir el mismo agente, con su misma sesión |
| `e` | Reabrir con un modelo más fuerte |
| `c` | Resumir la sesión y abrir una nueva limpia, para cuando el agente ya está lento o confundido |
| `l` | Soltar la tarea para que la tome otro agente; su trabajo se conserva |
| `q` | Salir; la tarea queda tuya |

Antes de presionar `f`, revisa que el resumen no diga **OUTSIDE SCOPE** ni **UNCOMMITTED**.

## 5. Comandos útiles

```bash
cauce summary T005
cauce review T005
cauce release T005
cauce note T005 "usa la API de /health"
cauce remember "los tests corren con pytest -q"
cauce tokens
cauce help
```

En orden:

1. `summary`: qué pasó en la sesión de esa tarea.
2. `review`: revisión del diff hecha por el agente ayudante.
3. `release`: suelta una tarea atorada para que la tome otro agente.
4. `note`: agrega una nota a la tarea, que les llega a las tareas que dependen de ella.
5. `remember`: guarda una lección que recibirán todos los agentes.
6. `tokens`: cuántos tokens lleva cada agente.
7. `help`: todos los demás comandos.

## 6. Reglas del equipo

1. No edites `orchestration/tasks.yaml` a mano. Usa `cauce`.
2. **No programes en la carpeta principal de Bond.** Cauce hace `pull` y commits del tablero ahí en cada claim. El código se escribe en las carpetas de las tareas.
3. Si necesitas cambiar algo fuera de una tarea, créala con `cauce add` o pídesela a Diego.
4. Pídele a tu agente que deje su `.cauce-handoff.md` antes de terminar. Es lo que les ayuda a los demás.
5. Antes de `f`, el trabajo tiene que estar commiteado dentro de la carpeta de la tarea.

## 7. Si algo falla

| Problema | Solución |
|---|---|
| `cauce: command not found` | Agrega `~/.local/bin` al PATH (sección 2) o usa `./orchestration/cauce` |
| Un agente no aparece | Revisa que esté instalado y con sesión, y vuelve a correr `cauce init` |
| Error de `git pull` al reclamar | Tienes cambios sin commit en la carpeta principal de Bond: haz `git stash` ahí |
| El agente se atoró o se salió del scope | Presiona `l` para soltar la tarea, o corre `cauce release T005` |
| El reparto se ve raro | `CAUCE_ROUTER=fifo cauce fleet` usa el orden simple del tablero |
| "push rejected" o una carrera con otro claim | Es normal: Cauce reintenta solo. Si persiste, corre `git pull` en la carpeta principal |
