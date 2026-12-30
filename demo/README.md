# Demo en el navegador

Editor de circuitos, reglas reales y simulación, sin instalar nada ni usar claves. Python corre dentro de la página con [Pyodide](https://pyodide.org). El motivo y los límites están en la [decisión D31](../DECISIONES.md#d31--demo-pública-sin-clave).

## Probarla en tu equipo

```bash
uv run python demo/build.py /tmp/demo
python3 -m http.server 8080 --bind 127.0.0.1 -d /tmp/demo
```

Abre `http://localhost:8080`. La carpeta de salida debe ser nueva o estar vacía.

## Publicarla

1. En GitHub, abre **Settings → Pages** y elige **GitHub Actions** como origen.
2. En **Actions → Demo**, pulsa **Run workflow** sobre `main`.

No se publica sola al fusionar cambios.

## Archivos

- `build.py` copia la interfaz de `src/hardwareguard/web/static/`, la adapta y añade Pyodide.
- `api.js` sustituye la conexión con el servidor por llamadas a `hardwareguard.web.demo`.
- `aviso.html` y `demo.css` muestran el aviso y ocultan ajustes, fotos y cámara.
- `LICENCIAS.txt` acompaña a los programas de terceros que incluye la página.

Para actualizar Pyodide, cambia la dirección y las huellas de `build.py`, compáralas con el paquete oficial de npm y repite la simulación completa en un navegador.
