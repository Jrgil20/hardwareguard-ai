# Sitio de documentación

Portada, instalación, guías y [demo](../demo/README.md) para GitHub Pages. Las guías se escriben en `docs/` y se convierten al construir el sitio; no hay copias que mantener. El motivo está en la decisión D33.

```bash
uv run --only-group docs python sitio/build.py /tmp/sitio
python3 -m http.server 8080 --bind 127.0.0.1 -d /tmp/sitio
```

Añade `--sin-demo` para no descargar Pyodide. Para publicar una guía nueva, agrégala a `SECTIONS` en `build.py`. Un enlace roto entre archivos del repositorio detiene la construcción.

## Publicarlo

1. En GitHub, abre **Settings → Pages** y elige **GitHub Actions** como origen.
2. En **Actions → Sitio**, pulsa **Run workflow** sobre `main`.

No se publica solo al fusionar cambios.
