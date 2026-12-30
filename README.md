# HardwareGuard AI

Asistente open source que revisa circuitos con una cámara mientras los armas. Señala errores eléctricos y justifica cada hallazgo con una regla y, cuando corresponde, con el datasheet del componente.

> **Estado: prototipo sin conexión.** Funcionan la revisión de circuitos, la interfaz web y una sesión de cámara **simulada**. Todavía no interpreta fotos reales: no hay ninguna API de visión conectada, ni se ha probado con una cámara física.

![Esquema de un circuito con la señal de 5 V hacia un ESP32 marcada en rojo y el resultado a la derecha](docs/img/interfaz.png)

## Probarlo

Necesitas [uv](https://docs.astral.sh/uv/). La sesión simulada usa también [Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html) para tapar textos. No hacen falta cámara ni claves de API.

```bash
uv sync --all-extras
uv run hardwareguard serve   # interfaz web en http://127.0.0.1:8765
uv run hardwareguard demo    # la misma simulación en la terminal
```

Otros comandos:

```bash
# Revisar un circuito en JSON
uv run hardwareguard check src/hardwareguard/examples/mega_a_esp32.json --nivel principiante

# Ver cuándo cambia la imagen de tu cámara; no envía nada
uv run hardwareguard watch --camera 0
```

La [guía 1](docs/guias/01-circuito-e-informe.md) explica el formato del circuito y el informe.

## Qué hace

- **Detecta tres errores:**
  - cortocircuito entre alimentaciones o entre alimentación y tierra;
  - tensión superior a la que admite un pin, como 5 V en un ESP32;
  - LED conectado sin resistencia limitadora.
- **Cita el datasheet** para los límites del ESP32-WROOM-32 y el ATmega2560.
- **Responde** falla, sin fallas detectadas o no concluyente. Si falta un dato, no lo inventa.
- **Avisa cuando el montaje cambió** desde la última revisión.
- **Propone cambios en el circuito** para que los confirmes. Por ahora, solo con respuestas simuladas.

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
| 1 | Circuito en JSON y tres reglas | Hecha |
| 2 | Límites de componentes con cita al datasheet | Hecha |
| 3 | Informe, corrección manual y perfiles de ayuda | Hecha |
| 4 | Cámara, detección de cambios y presupuesto | Hecha; falta ajustarla con una cámara real |
| 5 | Visión, sanitización y proxy | Flujo simulado hecho; falta conectar una API |
| 6 | ngspice, KiCad o LoRA, solo si resuelven un fallo medido | Aplazada |

## Documentación

- Guías: [circuito e informe](docs/guias/01-circuito-e-informe.md), [añadir una regla](docs/guias/02-agregar-una-regla.md), [añadir un componente](docs/guias/03-agregar-un-componente.md) y [conectar una API de visión](docs/guias/04-conectar-una-api-de-vision.md) (esta última, sin probar).
- [Plan de implementación](docs/implementacion.md): estructura, formato del circuito, reglas y criterios de aceptación.
- [Decisiones](DECISIONES.md): qué se decidió, por qué y con qué fuentes.
- [Estado](STATUS.md)
- [Reglas para agentes de código](AGENTS.md)

**Documentación adicional:** el proyecto nació como una idea para la NVIDIA DGX Spark. Se conservan la [especificación original](docs/historico/especificacion-dgx-spark.md) y los [requisitos del curso](docs/historico/requisitos-curso.md), pero ya no rigen el desarrollo.

## Licencia

[Apache-2.0](LICENSE). La interfaz incluye las tipografías Atkinson Hyperlegible Next y Mono, con licencia [OFL-1.1](src/hardwareguard/web/static/fonts/OFL-next.txt).
