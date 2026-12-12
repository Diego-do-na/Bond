# Revisión de secretos

El hook revisa los archivos preparados para commit y bloquea claves de Anthropic, tokens `re_` y claves AWS `AKIA`, asignaciones de contraseñas, archivos llamados `.env`, CLABE de 18 dígitos y tarjetas de 16 dígitos que pasan la validación de Luhn. Los patrones de claves y contraseñas se revisan en todos los archivos; los identificadores financieros solo se bloquean fuera de `tests/` y `data/synthetic/`.

Una clave de Anthropic cuenta solo si el prefijo va seguido de un token de al menos 10 caracteres. El prefijo solo, en textos que describen la regla, no se bloquea. En los números financieros se ignoran la CLABE y la tarjeta ficticias del corpus sintético (las de `pii_values` en `data/synthetic/expected.json`) y los números de un solo dígito repetido. Una línea con un ejemplo ficticio documentado, como la tarjeta de prueba pública `4111…`, puede llevar el comentario `check-secrets: allow`: eso solo omite los números financieros de esa línea, nunca las claves ni las contraseñas.

Instala el hook en tu clon:

```bash
pre-commit install
```

Para comprobar todos los archivos del repositorio, ejecuta `pre-commit run --all-files`. Si el hook bloquea un ejemplo legítimo, no desactives la revisión ni agregues el dato real: reemplázalo por un marcador que no parezca una credencial, o mueve datos financieros sintéticos a `tests/` o `data/synthetic/`. El reporte muestra archivo, línea y tipo de coincidencia, nunca el valor detectado.
