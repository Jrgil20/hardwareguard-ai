# Instalar HardwareGuard

Se usa en tu computadora y se abre en tu navegador. Para revisar circuitos no necesitas cuenta ni clave.

¿Usas Claude Code, Codex, OpenCode u otro agente? [Pídele que lo instale](instalar-agente.md).

> **Estado: prototipo.** El comando de instalación se probó en Linux. Falta probarlo en Windows y macOS.

## 1. Instala uv y Git

[uv](https://docs.astral.sh/uv/) descarga HardwareGuard y la versión de Python que necesita. [Git](https://git-scm.com/downloads) le permite obtener el código.

**Windows**, en PowerShell:

```powershell
winget install --id=astral-sh.uv -e
winget install --id Git.Git -e
```

**macOS**, con [Homebrew](https://brew.sh):

```bash
brew install uv git
```

**Linux** (Ubuntu o Debian):

```bash
sudo apt install git curl
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Cierra la terminal y abre otra para que reconozca los comandos. Hay más opciones en la [guía de uv](https://docs.astral.sh/uv/getting-started/installation/).

## 2. Ábrelo

```bash
uvx --from "hardwareguard[all] @ git+https://github.com/Jrgil20/hardwareguard-ai@estable" hardwareguard serve
```

La primera vez descarga lo necesario. Después se abre tu navegador con un enlace secreto, que también aparece en la terminal. No lo compartas: da acceso a tu cámara y a tus ajustes.

Deja la terminal abierta mientras lo usas. Para cerrarlo, pulsa `Ctrl+C`.

## 3. Haz la primera revisión

En **Circuito** ya hay un ejemplo con una falla. Cambia de ejemplo, edita sus componentes o pulsa **Abrir** para cargar un [proyecto de Wokwi](guias/07-wokwi.md).

En **Cámara** puedes recorrer una simulación gratuita, sin cámara ni clave.

## Para usar fotos o tu cámara

Hacen falta dos cosas más.

**Tesseract** tapa los textos de la imagen antes de enviarla. Sin él, no se envía ninguna.

- **Windows:** usa el instalador que indica la [documentación de Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html) y añade su carpeta, normalmente `C:\Program Files\Tesseract-OCR`, a la variable `Path`.
- **macOS:** `brew install tesseract`
- **Ubuntu o Debian:** `sudo apt install tesseract-ocr`

**Un proveedor de visión** reconoce los componentes. En **Ajustes**, elige uno, pega tu clave y fija un límite de gasto. Empieza en cero: hasta que lo cambies no se envía nada. Lee antes la [guía de la API de visión](guias/04-conectar-una-api-de-vision.md).

> La lectura de fotos reales todavía no se ha probado con una API ni con una cámara física.

Si ya usas un agente de código, puede mirar la foto con su propio modelo, sin otra clave. Ver [cómo instalarlo en el agente](instalar-agente.md).

## Comprueba la instalación

```bash
uvx --from "hardwareguard[all] @ git+https://github.com/Jrgil20/hardwareguard-ai@estable" hardwareguard doctor
```

Indica qué está listo y qué falta. No muestra tu clave ni se conecta a la API.

Las guías escriben `uv run hardwareguard`, que sirve si clonaste el repositorio. Si no, cambia esa parte por `uvx --from "hardwareguard[all] @ git+https://github.com/Jrgil20/hardwareguard-ai@estable" hardwareguard`.

## Elige la versión

| Canal | En el comando | Para quién |
| --- | --- | --- |
| Estable | `@estable` | Casi todos. Solo cambia con cada [versión publicada](https://github.com/Jrgil20/hardwareguard-ai/releases) |
| Alfa | `@main` | Quien quiera lo último. Puede fallar o cambiar sin aviso |

Los comandos de esta página usan la estable. Para la alfa, cambia `@estable` por `@main`. Para quedarte en una versión concreta, usa su etiqueta, como `@v0.1.0`.

En los dos casos es un prototipo.

## Actualizar

```bash
uvx --refresh --from "hardwareguard[all] @ git+https://github.com/Jrgil20/hardwareguard-ai@estable" hardwareguard --version
```

Descarga la última versión del canal y muestra cuál es. Tus ajustes se conservan. Los cambios están en [`CHANGELOG.md`](https://github.com/Jrgil20/hardwareguard-ai/blob/main/CHANGELOG.md).

Si clonaste el repositorio: `git pull` y `uv sync --all-extras`. Si lo usas en un agente, sigue [Actualizar un agente](instalar-agente.md#actualizar-un-agente).

## Desinstalar

`uvx` no instala un programa permanente. Para borrar lo descargado:

```bash
uv cache clean hardwareguard
```

Tus ajustes, tu clave y el registro de gasto están en la carpeta `.hardwareguard` de tu usuario. Bórrala si no piensas volver.

## Si algo falla

- **No se encuentra `uvx`:** abre otra terminal. Si sigue igual, repite la instalación de uv.
- **Error al descargar con Git:** comprueba que `git --version` responda.
- **El puerto está ocupado:** añade `--port 8766` al final del comando.
- **La página pide abrir otra vez el enlace:** cambia en cada inicio. Usa el último que muestra la terminal.
- **No aparece tu cámara:** mira la [guía de cámaras](guias/06-camaras.md).

Si no se resuelve, [abre un aviso en GitHub](https://github.com/Jrgil20/hardwareguard-ai/issues) con tu sistema y el resultado de `doctor`. No incluyas tu clave ni el enlace secreto.
