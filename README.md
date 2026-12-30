# HardwareGuard AI
<!-- contribute-badges:start -->

[![Estrellas en GitHub](https://img.shields.io/github/stars/Jrgil20/hardwareguard-ai?style=social)](https://github.com/Jrgil20/hardwareguard-ai)
[![Ayuda a probar](https://img.shields.io/badge/ayuda-a%20probar-blue)](https://github.com/Jrgil20/hardwareguard-ai/issues/new?template=prueba.yml)

<!-- contribute-badges:end -->

Asistente open source que revisa circuitos de baja tensión mientras los armas, con tu cámara, una foto o tu agente de código. Señala errores eléctricos y justifica cada hallazgo con una regla y, cuando corresponde, con el datasheet del componente.

> **Estado: prototipo.** La revisión de circuitos, la interfaz web y la simulación funcionan. La lectura de fotos y cámara está programada y probada con un servidor falso, pero **no con una API de visión real ni con una cámara física**.

![Esquema de un circuito con la señal de 5 V hacia un ESP32 marcada en rojo y el resultado a la derecha](docs/img/interfaz.png)

**Documentación e instalación:** [jrgil20.github.io/hardwareguard-ai](https://jrgil20.github.io/hardwareguard-ai/)

## Formas de usarlo

Todas usan las mismas reglas y dan el mismo veredicto. Necesitas [uv](https://docs.astral.sh/uv/getting-started/installation/) y Git; la [guía de instalación](docs/instalar.md) explica cada paso en Windows, macOS y Linux.

| Quieres | Cómo | ¿Clave de API? |
| --- | --- | --- |
| Usarlo ya, sin clonar | Interfaz web con un comando | Solo para fotos y cámara |
| Que tu agente revise tu montaje | Plugin, MCP o skill | No: mira la foto con su modelo |
| Modificarlo o integrarlo | Clonar el repositorio | Solo para fotos y cámara |

También hay una [demo sin clave](demo/README.md) que corre entera en el navegador; por ahora hay que construirla.

**Versiones:** los comandos instalan la **estable**, que solo cambia con cada [versión publicada](CHANGELOG.md). Para la **alfa**, con lo último de `main`, cambia `@estable` por `@main`. Las dos son prototipos. Ver [cómo actualizar](docs/instalar.md#actualizar).

### Interfaz web

```bash
uvx --from "hardwareguard[all] @ git+https://github.com/Jrgil20/hardwareguard-ai@estable" hardwareguard serve
```

Se abre en tu navegador con un enlace secreto, que también aparece en la terminal. Cambia en cada inicio; no lo compartas. Puedes editar un circuito y ver una simulación sin configurar nada. Para fotos o cámara, elige proveedor y pega tu clave en **Ajustes**: se guarda solo en tu equipo. Las imágenes necesitan además [Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html), que tapa los textos antes de enviarlas.

### Tu proyecto de Wokwi

Si primero simulas en [Wokwi](https://wokwi.com), pulsa **Abrir** y elige el ZIP de tu proyecto. Se convierten las placas Arduino Uno, Nano y Mega y las ESP32 y ESP32-S3 más comunes, la protoboard y los modos de `pinMode`. Los sensores y pantallas se conservan, pero sin límites eléctricos. Ver la [guía 7](docs/guias/07-wokwi.md).

### Tu agente de código

Copia esto y pégaselo a tu agente (Claude Code, Codex, OpenCode u otro):

```text
Instala HardwareGuard para que puedas revisar mis circuitos. Lee y sigue estas instrucciones:
https://raw.githubusercontent.com/Jrgil20/hardwareguard-ai/estable/docs/instalar-agente.md
Dime qué vas a ejecutar y espera mi permiso. No necesitas ninguna clave.
```

Si prefieres hacerlo a mano, los comandos están en [instalar en un agente](docs/instalar-agente.md).

La foto que le das a tu agente va a su proveedor sin pasar por la sanitización de HardwareGuard.

### Desde el código

```bash
git clone https://github.com/Jrgil20/hardwareguard-ai && cd hardwareguard-ai
uv sync --all-extras
uv run hardwareguard doctor   # qué está listo y qué falta
uv run hardwareguard serve    # interfaz web
uv run hardwareguard check src/hardwareguard/examples/mega_a_esp32.json
```

También hay `demo` (simulación en la terminal), `cameras` (busca cámaras y mide si sirven), `watch` (cambios en tu cámara, sin enviar nada) y `key set` (guardar la clave sin que quede en el historial). La [guía 1](docs/guias/01-circuito-e-informe.md) explica el formato del circuito.

## Qué hace

- **Detecta cuatro errores:**
  - cortocircuito entre alimentaciones o entre alimentación y tierra;
  - tensión superior a la que admite un pin, como 5 V en un ESP32;
  - LED conectado sin resistencia limitadora;
  - relé o motor sin diodo de protección, o con el diodo al revés.
- **Avisa si faltan tierras por unir**, porque sin tierra común no se pueden comparar tensiones.
- **Cita el datasheet** para los límites del ESP32-WROOM-32, el ESP32-S3-WROOM-1, el ATmega2560 y el ATmega328P.
- **Responde** falla, sin fallas detectadas o no concluyente. Si falta un dato, no lo inventa.
- **Avisa cuando el montaje cambió** desde la última revisión.
- **Propone cambios en el circuito** a partir de una imagen, para que los confirmes.

## Cómo funciona

```text
cámara → cambio detectado → imagen sanitizada → API de visión
                                                     ↓
informe ← reglas y datasheets ← circuito confirmado ← tu corrección
```

1. El video se procesa en tu equipo y no se envía.
2. Cuando toca revisar, sale una sola imagen, ya sanitizada, hacia la API de visión.
3. La API propone conexiones. Tú las confirmas o corriges.
4. El veredicto lo dan reglas deterministas, nunca un modelo. El mismo circuito confirmado produce siempre el mismo resultado.

El núcleo también acepta un circuito en JSON y funciona sin cámara, conexión ni claves de API.

## Tú eliges la ayuda y el gasto

Son dos ajustes separados:

| Ajuste | Opciones |
| --- | --- |
| Ayuda | Principiante, intermedio o experto |
| Consumo | Manual, por etapas o continuo |

También fijas un tope de gasto por sesión y por mes. Empiezan en cero: sin tope no se envía nada. Estos ajustes nunca cambian las reglas ni la gravedad de una falla.

## Límites

HardwareGuard AI es una ayuda, **no un dispositivo de seguridad**. Una cámara no ve tensiones, cables tapados ni fallas internas, y entre revisiones nadie analiza el circuito. «Sin fallas detectadas» no significa que el circuito sea seguro.

El alcance inicial son montajes de baja tensión en protoboard. No debe usarse para revisar circuitos conectados a la red eléctrica.

## Plan

| Etapa | Resultado | Estado |
| --- | --- | --- |
| 1 | Circuito en JSON y primeras reglas | Hecha |
| 2 | Límites de componentes con cita al datasheet | Hecha |
| 3 | Informe, corrección manual y perfiles de ayuda | Hecha |
| 4 | Cámara, detección de cambios y presupuesto | Hecha; falta ajustarla con una cámara real |
| 5 | Visión, sanitización y formas de uso | Hecha; falta probarla con una API real |
| 6 | ngspice, KiCad o LoRA, solo si resuelven un fallo medido | Aplazada |

## Documentación

- Guías: [circuito e informe](docs/guias/01-circuito-e-informe.md), [añadir una regla](docs/guias/02-agregar-una-regla.md), [añadir un componente](docs/guias/03-agregar-un-componente.md), [conectar una API de visión](docs/guias/04-conectar-una-api-de-vision.md) (sin probar con una real), [formas de uso](docs/guias/05-formas-de-uso.md), [cámaras](docs/guias/06-camaras.md), [proyectos de Wokwi](docs/guias/07-wokwi.md) y [actualizar y publicar](docs/guias/08-actualizar-y-publicar.md).
- [Plan de implementación](docs/implementacion.md): estructura, formato del circuito, reglas y criterios de aceptación.
- [Decisiones](DECISIONES.md): qué se decidió, por qué y con qué fuentes.
- [Estado](STATUS.md)
- [Reglas para agentes de código](AGENTS.md)

**Documentación adicional:** el proyecto nació como una idea para la NVIDIA DGX Spark. Se conservan la [especificación original](docs/historico/especificacion-dgx-spark.md) y los [requisitos del curso](docs/historico/requisitos-curso.md), pero ya no rigen el desarrollo.

<!-- contribute:start -->

## Colaborar

- **Dale una estrella** si te sirve: ayuda a que otras personas lo encuentren.
- **[Pruébalo y cuenta cómo te fue](https://github.com/Jrgil20/hardwareguard-ai/issues/new?template=prueba.yml)**, aunque todo haya funcionado.

¿Usas un agente de IA? Dile: «quiero colaborar con Jrgil20/hardwareguard-ai, sigue su CONTRIBUTING.md».

Reglas en [CONTRIBUTING.md](CONTRIBUTING.md).

<!-- contribute:end -->
## Licencia

[Apache-2.0](LICENSE): puedes usarlo, modificarlo, integrarlo y venderlo, también en productos cerrados. Al redistribuirlo, conserva la licencia y los avisos, e indica los archivos que cambiaste. La interfaz incluye las tipografías Atkinson Hyperlegible Next y Mono, con licencia [OFL-1.1](src/hardwareguard/web/static/fonts/OFL-next.txt).
