# Guía 8: actualizar y publicar

Para quien mantiene el proyecto. Las pruebas vigilan lo marcado con ✔; el resto se revisa a mano.

## Canales

| Canal | Rama | Cuándo cambia |
| --- | --- | --- |
| Estable | `estable` | Solo al publicar una versión |
| Alfa | `main` | Con cada PR fusionado |

«Estable» quiere decir publicada y con pruebas en verde. No quiere decir que el proyecto deje de ser un prototipo.

## Si cambias algo, actualiza también

| Cambias | Actualiza |
| --- | --- |
| Cualquier cosa que note quien lo usa | «Sin publicar» en `CHANGELOG.md` |
| Un comando, opción o dependencia | `docs/instalar.md`, `README.md` y `uv.lock` ✔ |
| El formato del circuito, `list_parts` o `check_circuit` | `SKILL.md`, la guía 1 y la guía 5 |
| La instalación en un agente | `docs/instalar-agente.md`, `.mcp.json` y `SKILL.md` ✔ |
| Una regla o un componente | Sus pruebas, la guía 2 o 3, y «Qué hace» en `README.md` |
| La interfaz | La demo ✔ y `docs/img/interfaz.png` |
| Una guía nueva | El menú de `docs/_config.yml` ✔ |
| Una decisión de diseño | `DECISIONES.md` |
| Lo que está probado o pendiente | `STATUS.md`, los avisos de las guías, `docs/ayudanos-a-probar.md` y `CONTRIBUTING.md` |

## Publicar una versión

Se usa `0.MENOR.PARCHE`: sube el parche si solo corriges y el menor si añades o cambias algo. Mientras empiece por cero, puede haber cambios incompatibles; anótalos en `CHANGELOG.md`.

1. En un PR, cambia `version` en `pyproject.toml`, ejecuta `uv lock` y pasa «Sin publicar» a una sección con la versión y la fecha en `CHANGELOG.md`. ✔
2. Fusiónalo y espera a que las pruebas de `main` terminen bien.
3. Crea la etiqueta y la versión en GitHub. Copia en `notas.md` la sección de `CHANGELOG.md`:

   ```bash
   git switch main && git pull
   git tag v0.1.0 && git push origin v0.1.0
   gh release create v0.1.0 --verify-tag --title "v0.1.0" --notes-file notas.md
   ```

4. Mueve el canal estable. No uses `--force`: si falla, `estable` tiene algo que no está en `main` y hay que averiguarlo.

   ```bash
   git push origin "v0.1.0^{commit}:refs/heads/estable"
   ```

5. Comprueba el comando de [Actualizar](../instalar.md#actualizar). Debe mostrar la versión nueva y `estable`.

Si una versión sale mal, corrige en `main` y publica otra. No muevas ni borres etiquetas publicadas.

## El sitio

GitHub Pages lee `docs/` de `main`: al fusionar un cambio en esa carpeta, se publica solo. Describe los comandos del canal estable, así que documenta lo nuevo de la alfa indicando que todavía no está publicado.

Se activa una vez, en **Settings → Pages → Deploy from a branch**, con `main` y `/docs` ([documentación de GitHub](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)).

Para verlo antes, con Ruby instalado, crea fuera del repositorio un `Gemfile` con `source "https://rubygems.org"`, `gem "github-pages", group: :jekyll_plugins` y `gem "webrick"`, ejecuta `bundle install` y después:

```bash
bundle exec jekyll serve --source RUTA_DEL_REPOSITORIO/docs --destination /tmp/sitio
```

En los enlaces a archivos fuera de `docs/`, usa la dirección completa de GitHub.
