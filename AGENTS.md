# AGENTS.md: reglas para los agentes de código de Bond

Lee esto y `SPEC.md` (sección 4 y la de tu módulo) antes de tocar nada.

## Producto
Bond: plataforma cero-chat que detecta fugas de dinero en estados de cuenta, ejecuta bajas y reclamos, y reemplaza SaaS simples por mini-apps generadas. La fuente de verdad es `SPEC.md`.

## Reglas
1. Los contratos de `SPEC.md` sección 4 (`src/bond/core/models.py`) están congelados. Si necesitas cambiarlos, no lo hagas: déjalo en tu handoff.
2. Toca solo los archivos de tu `scope`. Si necesitas otro, explícalo en el handoff.
3. Los tests en `tests/` escritos al crear el tablero son la especificación: haz que pasen, no los edites para que pasen.
4. Modo `dry` siempre funciona sin red ni claves. Ningún test usa red.
5. Nunca escribas datos reales ni claves. `.env` no se sube. Solo datos sintéticos en `data/`.
6. Privacidad: nada sin tachar llega a `bond.core.llm`. Pasa `already_redacted=True` solo con texto que salió de `bond.privacy.pipeline`. Ningún log imprime descripciones de transacciones.
7. Texto al usuario en español de México; código, nombres y commits en inglés.
8. Montos `Decimal` con 2 decimales; positivo = cargo. Fechas ISO.
9. Antes de terminar: `pytest -q` (o al menos tus `test_paths`) en verde dentro de tu worktree, todo commiteado.
10. Deja `.cauce-handoff.md` con: funciones públicas (firma), decisiones tomadas, lo que falta, y una sección `## Lessons`.
11. Commits y PRs sin atribución a IA: nada de `Co-Authored-By`, enlaces de sesión, "Generated with" ni menciones a Claude o a cualquier asistente. Mensaje en inglés, formato `tipo(modulo): qué cambió`.

## Cómo correr
Desde la raíz del repo (o de tu worktree):

```bash
make install   # crea .venv e instala el paquete y las dependencias de desarrollo
make test      # .venv/bin/pytest -q
make check     # bash scripts/check_all.sh (pytest y builds web que existan)
make demo      # por ahora solo imprime 'pendiente'
```

## Estructura
Ver `SPEC.md` sección 3.
