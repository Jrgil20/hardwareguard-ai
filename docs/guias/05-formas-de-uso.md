# Guía 5: formas de uso

Las reglas son las mismas en todas. Cambia quién mira la foto y qué hay que instalar. Fuentes consultadas el 2026-12-30.

| Forma | Quién lee la foto | Sanitización y topes de HardwareGuard |
| --- | --- | --- |
| Interfaz web | La API que elijas en Ajustes | Sí |
| Agente con plugin, MCP o skill | El modelo de tu agente | **No** |
| [Demo en el navegador](https://github.com/Jrgil20/hardwareguard-ai/blob/main/demo/README.md) | Nadie: las imágenes son simuladas | No hace falta: no se envía nada |
| Terminal con un circuito en JSON | Nadie | No hace falta: no se envía nada |

Todas, salvo la demo, necesitan uv y Git. Ver [cómo instalarlo](../instalar.md).

## En tu agente

[Cópiale un texto a tu agente](../instalar-agente.md) y se instala solo. Sirve para Claude Code, Codex, OpenCode, Perplexity Computer y otros; también están los comandos de cada uno.

El servidor ofrece dos herramientas de solo lectura:

- `check_circuit` revisa un circuito. Si `confirmed_by_user` es falso, devuelve la lista que la persona debe comprobar, sin veredicto.
- `list_parts` da los componentes con límites citados y los nombres de sus pines.

## Dentro de tu programa

```python
from pathlib import Path

from hardwareguard.application.review import review_circuit
from hardwareguard.catalog import load_catalog
from hardwareguard.contracts.circuit import parse_circuit

review = review_circuit(parse_circuit(Path("circuito.json").read_bytes()), load_catalog())
print(review.assessment.verdict.value)
```

La interfaz de Python puede cambiar mientras el proyecto sea un prototipo. Para una integración estable, usa `hardwareguard check circuito.json --json`.

## Si algo falla

`hardwareguard doctor` indica qué está instalado y qué falta. No muestra la clave ni se conecta a internet.
