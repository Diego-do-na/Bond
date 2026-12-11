# Revisión de secretos

El hook revisa los archivos preparados para commit y bloquea claves de Anthropic, tokens `re_` y claves AWS `AKIA`, asignaciones de contraseñas, archivos llamados `.env`, CLABE de 18 dígitos y tarjetas de 16 dígitos que pasan la validación de Luhn. Los patrones de claves y contraseñas se revisan en todos los archivos; los identificadores financieros solo se bloquean fuera de `tests/` y `data/synthetic/`.

Instala el hook en tu clon:

```bash
pre-commit install
```

Para comprobar todos los archivos del repositorio, ejecuta `pre-commit run --all-files`. Si el hook bloquea un ejemplo legítimo, no desactives la revisión ni agregues el dato real: reemplázalo por un marcador que no parezca una credencial, o mueve datos financieros sintéticos a `tests/` o `data/synthetic/`. El reporte muestra archivo, línea y tipo de coincidencia, nunca el valor detectado.
