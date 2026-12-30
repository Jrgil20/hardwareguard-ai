# HardwareGuard AI

Asistente open source que revisa circuitos con una cámara mientras los armas. Señala errores eléctricos y justifica cada hallazgo con una regla y, cuando corresponde, con el datasheet del componente.

> **Estado: etapa 1.** Ya se puede revisar un circuito descrito en JSON desde la terminal. La cámara, la visión, el informe gráfico y el catálogo de componentes todavía no existen.
>
> **Fase actual:** diseño, código sin conexión y guías. Por ahora no se conecta a ninguna API.

## Probarlo

Necesitas [uv](https://docs.astral.sh/uv/). No hacen falta cámara ni claves de API.

```bash
uv sync
uv run hardwareguard check src/hardwareguard/examples/led_sin_resistencia.json
```

Añade `--json` para obtener el informe en JSON. El código de salida es `0` sin fallas detectadas, `1` con falla, `2` si la entrada no es válida y `3` si el resultado no es concluyente.

El formato del circuito está en el [plan de implementación](docs/implementacion.md#formato-del-circuito-versión-1).

## Qué hará

- Seguir el montaje con una cámara conectada durante toda la sesión.
- Proponer los componentes y las conexiones que ve, para que los confirmes.
- Detectar tres errores, ya disponibles para circuitos en JSON:
  - cortocircuito entre alimentaciones o entre alimentación y tierra;
  - tensión superior a la que admite un pin, como 5 V en una entrada de 3,3 V;
  - LED conectado sin resistencia limitadora.
- Responder **falla**, **sin fallas detectadas** o **no concluyente**. Si falta un dato, no lo inventa.

## Cómo funcionará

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

También fijas un tope de gasto por sesión y por mes. No se llamará a ninguna API de pago hasta que lo definas. Estos ajustes nunca cambian las reglas ni la gravedad de una falla.

## Límites

HardwareGuard AI es una ayuda, **no un dispositivo de seguridad**. Una cámara no ve tensiones, cables tapados ni fallas internas, y entre revisiones nadie analiza el circuito. «Sin fallas detectadas» no significa que el circuito sea seguro.

El alcance inicial son montajes de baja tensión en protoboard. No debe usarse para revisar circuitos conectados a la red eléctrica.

## Plan

| Etapa | Resultado | Necesita API |
| --- | --- | --- |
| 1 (actual) | Circuito en JSON y tres reglas con pruebas | No |
| 2 | Límites de componentes con cita al datasheet | No |
| 3 | Informe, corrección manual y perfiles de ayuda | No |
| 4 | Cámara, detección de cambios y presupuesto con API simulada | No |
| 5 | Visión real, sanitización y proxy | Sí |
| 6 | ngspice, KiCad o LoRA, solo si resuelven un fallo medido | Según el caso |

## Documentación

- [Plan de implementación](docs/implementacion.md): estructura, formato del circuito, reglas y criterios de aceptación.
- [Decisiones](DECISIONES.md): qué se decidió, por qué y con qué fuentes.
- [Estado](STATUS.md)
- [Reglas para agentes de código](AGENTS.md)

**Documentación adicional:** el proyecto nació como una idea para la NVIDIA DGX Spark. Se conservan la [especificación original](docs/historico/especificacion-dgx-spark.md) y los [requisitos del curso](docs/historico/requisitos-curso.md), pero ya no rigen el desarrollo.

## Licencia

[Apache-2.0](LICENSE).
