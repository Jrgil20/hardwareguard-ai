# Guía 1: describir un circuito y leer el informe

Al terminar podrás revisar tu propio circuito desde la terminal. No necesitas cámara ni claves.

## 1. Comprueba que funciona

```bash
uv sync
uv run hardwareguard check src/hardwareguard/examples/mega_a_esp32.json
```

El resultado debe ser `FALLA`: una salida de 5 V llega a un pin del ESP32 que admite 3,6 V.

## 2. Haz la lista de componentes

Copia `src/hardwareguard/examples/led_con_resistencia.json` y cambia los componentes. Cada uno lleva un `id` propio, un tipo (`kind`) y sus pines.

| `kind` | Pines que exige |
| --- | --- |
| `supply` | `source` con `voltage_v`, y normalmente un `ground` |
| `resistor` | Dos `passive` |
| `led` | Un `anode` y un `cathode` |
| `microcontroller`, `other` | Los que uses |

Si el componente está en el catálogo, añade `"part": "ESP32-WROOM-32"` o `"part": "ATmega2560"`. Usa los nombres de pin del datasheet: en el ATmega2560 es `PE4`, no `D2`.

## 3. Agrupa los pines en redes

Todos los pines unidos por cables o por la misma fila de la protoboard forman **una sola red**. No hay que describir los cables.

```json
{"id": "SENAL", "pins": ["U1.PE4", "U2.IO4"]}
```

Un transistor NPN usa `"kind": "npn"` y los pines `B`, `C` y `E`, todos `passive`. Un relé son dos componentes: la bobina (`coil`, dos pines `passive`) y los contactos (`other`). Un motor también es `coil`. Un diodo (`diode`) lleva un pin `anode` y otro `cathode`.

Incluye la alimentación y la tierra de cada chip. Sin la alimentación, el catálogo no puede calcular límites como «VCC + 0,5 V».

## 4. Indica qué hace cada GPIO

Añade `"mode": "input"` o `"mode": "output"` según tu programa, y `voltage_v` con su nivel alto. Si no lo sabes, omítelo: el resultado será no concluyente cuando ese dato importe.

## 5. Lee el resultado

| Resultado | Qué hacer |
| --- | --- |
| **Falla** | No energices el circuito. Corrige los pines indicados y vuelve a revisar |
| **No concluyente** | Mira la línea «Falta» y completa esos datos |
| **Sin fallas detectadas** | Las reglas no encontraron problemas. No garantiza que el circuito sea seguro |

«Límites consultados» muestra el cálculo, el documento y la página de cada valor. «Máximo absoluto» puede dañar el componente si se supera; «límite de operación» es el máximo para el que el fabricante especifica su funcionamiento.

## Problemas frecuentes

- **«Activa piezas sin identificar»:** si la pieza es un relé o un motor, decláralo como `coil` y añade su diodo. Si no es una bobina, el resultado seguirá no concluyente: esta versión no tiene cómo indicarlo.
- **«Hay tierras sin unir»:** pon en una misma red el GND de todas las placas y fuentes que comparten señales.
- **Un sensor con módulo:** si trae una resistencia de *pull-up*, añádela como componente. Hacia 5 V puede dañar un pin de 3,3 V.
- **«el pin aparece más de una vez en las redes»:** une esas redes en una sola.
- **«Extra inputs are not permitted»:** hay un campo mal escrito.
- **Un divisor de tensión sale no concluyente:** es correcto. Esta versión no calcula divisores.
