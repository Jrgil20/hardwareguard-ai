# Guía 7: empezar en Wokwi y revisar aquí

[Wokwi](https://wokwi.com) comprueba si tu circuito y tu programa funcionan juntos. HardwareGuard comprueba si el montaje real puede dañar algo. Son complementarios: la documentación de Wokwi advierte que [su simulación analógica es muy básica](https://docs.wokwi.com/parts/wokwi-resistor).

1. Arma y prueba el proyecto en Wokwi.
2. En el menú junto a **Save**, descarga el ZIP del proyecto.
3. En HardwareGuard, pulsa **Abrir** y elige el ZIP. También sirve `diagram.json` solo.
4. Completa lo que pida el aviso y lee el resultado.

En la terminal:

```bash
uv run hardwareguard check proyecto.zip
uv run hardwareguard check diagram.json
```

Prefiere el ZIP: incluye el programa, que dice qué pines son salidas. El archivo se lee en tu equipo; HardwareGuard no se conecta a Wokwi ni ejecuta el programa.

## Qué se convierte

| En Wokwi | Aquí |
| --- | --- |
| Arduino Uno, Nano y Mega; ESP32 DevKit v1, DevKitC v4 y ESP32-S3-DevKitC-1 | Alimentación USB y chip, con límites del datasheet |
| LED, LED RGB y resistencia | Lo mismo; un RGB son tres LED |
| Pulsador, interruptor, potenciómetro y zumbador | Componente pasivo |
| Módulo de relé | Dos componentes: la bobina, sin datos eléctricos, y los contactos |
| Protoboard | Se unen los pines de cada columna y de cada línea + y − |
| Otras placas, sensores y pantallas | Se conservan sin datos eléctricos; el resultado puede ser no concluyente |

Los pines pasan a llamarse como en el chip, que es como los nombra el datasheet: el 13 del Uno es `PB5`. La red conserva el nombre de la placa, `uno_13`.

## Qué se supone

Al abrir el proyecto se muestra una lista con lo que debes comprobar:

- la placa se alimenta por USB;
- las líneas + y − de la protoboard no están cortadas por la mitad;
- la placa ESP32 lleva el módulo ESP32-WROOM-32, o ESP32-S3-WROOM-1 si es una S3;
- el modo de cada pin es el que escribe `pinMode`. Solo se usa si el pin es un número o un nombre que nunca cambia. En los demás casos, elígelo tú.

Revisar el proyecto de Wokwi **no comprueba el montaje físico**: un cable puede quedar en otro agujero.

## Límites

- Los programas en MicroPython no se leen.
- No se admiten enlaces de Wokwi: habría que usar una dirección de descarga que su documentación no describe y conectarse a internet.
- No se exporta de vuelta a Wokwi.
