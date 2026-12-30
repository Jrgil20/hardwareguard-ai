# Plan de implementación

Define cómo construir las primeras etapas. Las razones están en [`DECISIONES.md`](https://github.com/Jrgil20/hardwareguard-ai/blob/main/DECISIONES.md).

## Tecnología

| Pieza | Elección | Desde la etapa |
| --- | --- | --- |
| Lenguaje | Python 3.12 | 1 |
| Entorno y dependencias | uv, con archivo de bloqueo | 1 |
| Validación de entradas | Pydantic v2, campos desconocidos prohibidos | 1 |
| Pruebas y estilo | pytest y Ruff | 1 |
| Interfaz inicial | Línea de comandos | 1 |
| Datos de componentes | JSON versionado en el repositorio | 2 |
| Lectura de datasheets | pdfplumber | 2 |
| Interfaz gráfica | Web local, solo en `127.0.0.1` | 3 |
| Historial y presupuesto | SQLite | 4 |
| Cámara y detección de cambios | OpenCV; USB, integrada o de red, siempre fija | 4 |
| Lectura de texto para sanitizar | Tesseract, en local | 5 |
| Acceso a modelos | API compatible con OpenAI; LiteLLM opcional | 5 |
| Agentes de código | Servidor MCP local y una skill | 5 |

Cada dependencia se añade en su etapa, no antes. La web y la cámara son extras opcionales: `check` solo necesita Pydantic.

## Estructura

Un solo paquete. No hay microservicios. La web, la terminal y el servidor MCP son entradas al mismo núcleo.

```text
src/hardwareguard/
├── domain/       # circuito, reglas y veredicto; solo biblioteca estándar
├── contracts/    # modelos Pydantic de entrada y salida
├── catalog/      # límites de componentes y sus citas
├── application/  # casos de uso, perfiles y presupuesto
├── adapters/     # cámara, visión, almacenamiento
├── web/          # interfaz local
├── examples/     # circuitos en JSON
├── mcp_server.py # herramientas para agentes
└── cli.py
plugins/          # plugin y skill para agentes
tests/
├── unit/
└── security/
```

`domain` no importa ninguna otra carpeta. `adapters` implementa interfaces definidas en `application`.

## Formato del circuito, versión 1

Una **red** (`net`) agrupa todos los pines unidos eléctricamente. Los cables no son componentes: si un cable une dos pines, ambos están en la misma red.

```json
{
  "schema_version": 1,
  "components": [
    {
      "id": "PS1",
      "kind": "supply",
      "pins": [
        {"id": "POS", "role": "source", "voltage_v": 5.0},
        {"id": "GND", "role": "ground"}
      ]
    },
    {
      "id": "R1",
      "kind": "resistor",
      "resistance_ohm": 330,
      "pins": [
        {"id": "1", "role": "passive"},
        {"id": "2", "role": "passive"}
      ]
    },
    {
      "id": "D1",
      "kind": "led",
      "pins": [
        {"id": "A", "role": "anode"},
        {"id": "K", "role": "cathode"}
      ]
    }
  ],
  "nets": [
    {"id": "N1", "pins": ["PS1.POS", "R1.1"]},
    {"id": "N2", "pins": ["R1.2", "D1.A"]},
    {"id": "N3", "pins": ["D1.K", "PS1.GND"]}
  ]
}
```

Campos de un pin:

- `role`: `source`, `ground`, `gpio`, `input`, `passive`, `anode`, `cathode` o `unknown`.
- `voltage_v`: tensión positiva que entrega. Obligatoria en `source`; en `gpio`, la tensión de su nivel alto si se conoce.
- `max_voltage_v`: máximo absoluto que admite, si se conoce.
- `mode`: solo en `gpio`; `input`, `output` o `unknown`. Por defecto, `unknown`.

Un componente puede llevar `part`, su número de parte exacto. Con él, el catálogo añade los límites de sus pines. Si el circuito también declara un máximo, se usa el menor.

Los identificadores son únicos. Cada pin aparece, como máximo, en una red, y toda referencia debe existir. Un circuito que no lo cumple se rechaza antes de aplicar reglas.

`mode` importa porque una foto no muestra si el programa configuró un pin como entrada o salida. Si el dato puede cambiar el resultado, se pregunta.

La propuesta de la API de visión usa **otro formato**, con confianza por elemento. Nunca entra directamente en las reglas: solo pasa a este formato tras la confirmación de la persona.

## Reglas iniciales

Todas las tensiones usan la misma tierra. Las tierras aisladas y las tensiones negativas no se admiten en esta versión.

**Fuente activa** significa un pin `source`, un `ground` (0 V) o un `gpio` en modo `output`. Un GPIO de salida puede estar en nivel alto o bajo; cada regla usa el caso más desfavorable.

### HG001 — Cortocircuito de alimentación

- **Falla:** una red une un `source` con un `ground`, o dos `source` de tensión distinta.
- **No concluyente:** la red une un `source` o `ground` con un pin `unknown`, con un `gpio` de salida o con un `gpio` sin modo definido; o une dos salidas. El resultado depende del programa.
- **Gravedad:** crítica.

Dos fuentes de igual tensión en paralelo no se marcan como cortocircuito, pero quedan fuera de lo que esta regla garantiza.

### HG002 — Tensión excesiva en un pin

- **Falla:**
  - en una red, una fuente activa supera el `max_voltage_v` de otro pin;
  - una entrada solo llega, a través de resistencias, a fuentes que superan su máximo. Sin otro camino no circula corriente y la entrada queda a esa tensión.
- **No concluyente**, si puede haber exceso y falta un dato:
  - no se conoce el máximo de un `input`, `gpio` o `unknown` conectado a un pin que entrega o puede entregar tensión;
  - un `gpio` en modo `unknown` podría entregar una tensión superior al máximo de otro pin, o no se conoce su tensión;
  - el pin llega a una fuente de tensión mayor a través de otros componentes, o de un divisor. Esta versión no calcula ese caso.
- **Gravedad:** crítica.

### HG003 — LED sin limitación de corriente

- **Falla:** el ánodo está directamente en la red de una fuente activa positiva y el cátodo directamente en la de otra de menor tensión, incluidas la tierra y una salida GPIO, que puede estar en nivel bajo.
- **No concluyente:** esa conexión directa depende de un `gpio` en modo `unknown`, o el camino pasa por un componente cuya limitación de corriente se desconoce.
- **Gravedad:** alta.

Una resistencia en serie evita esta falla, pero la regla no comprueba todavía si su valor es adecuado. El informe debe decirlo.

### HG004 — Tierra común

- **Falla:** nunca. Dos tierras separadas pueden ser intencionales.
- **No concluyente:** dos o más componentes con conexiones tienen su tierra en redes distintas o sin conectar.
- **Gravedad:** alta.

### HG005 — Bobina sin diodo de protección

- **Falla:** una bobina va de una fuente al colector de un NPN con el emisor a tierra, y nada más toca el colector; o su diodo está al revés.
- **No concluyente:** la bobina no tiene diodo en paralelo, pero hay otra pieza que podría protegerla o no se sabe qué la controla. También si un NPN activa una pieza `other`, que podría ser una bobina.
- **Gravedad:** alta.

### Veredicto

1. Si una regla encuentra una falla: **falla**.
2. Si no, y alguna queda no concluyente: **no concluyente**.
3. Si no: **sin fallas detectadas**, con la lista de reglas aplicadas.

Un circuito sin componentes, sin redes o sin ninguna alimentación ni GPIO conectado es no concluyente. Un pin sin conectar se informa como aviso y no cambia el veredicto.

Cada hallazgo incluye el código de la regla, los pines y redes implicados, los valores usados y qué dato falta, si falta alguno.

## Catálogo de componentes

Cada límite guarda el valor en voltios, la condición, un fragmento literal, el enlace oficial, la revisión y huella del documento, y la página. Puede ser fijo o relativo a la alimentación del chip, como VCC + 0,5 V; si esa alimentación no se conoce, el límite queda sin definir. Sin cita completa, el valor no se acepta y la regla responde «no concluyente».

Primer lote: ESP32-WROOM-32 (v3.8) y ATmega2560 (DS40002211A), con valores tomados del datasheet oficial. El límite de los pines del ESP32 procede de las condiciones de operación, porque su tabla de máximos absolutos solo cubre la alimentación. Los que aparecen en la especificación histórica no se reutilizan, porque no están verificados.

## Etapa 1: lista de trabajo

- [x] Paquete, archivo de bloqueo, pytest, Ruff e integración continua.
- [x] Contrato del circuito y conversión al dominio.
- [x] HG001, HG002 y HG003. Después se añadieron HG004 y HG005.
- [x] Comando `hardwareguard check circuito.json`, con salida legible y JSON.
- [x] Circuitos de prueba.

### Criterios de aceptación

| Caso | Resultado esperado |
| --- | --- |
| Ejemplo de este documento | Sin fallas detectadas |
| 5 V y tierra en la misma red | Falla HG001 |
| 5 V y 3,3 V en la misma red | Falla HG001 |
| GPIO de 5 V en modo salida hacia un pin con máximo de 3,6 V | Falla HG002 |
| El mismo GPIO en modo desconocido | No concluyente HG002 |
| 5 V hacia una entrada sin máximo conocido | No concluyente HG002 |
| LED directo entre 5 V y tierra | Falla HG003 |
| LED directo entre GPIO desconocido y tierra | No concluyente HG003 |
| Pin repetido en dos redes | Entrada rechazada |
| Campo desconocido en el JSON | Entrada rechazada |

El valor de 3,6 V es un dato de prueba, no el límite citado de un componente.

Además:

- cambiar el orden de componentes, pines o redes no cambia el resultado;
- las pruebas funcionan sin red ni claves;
- la integración continua pasa.

## Consideraciones transversales

Los seis pilares del curso se usan como preguntas al planificar y cerrar cada etapa. **No son requisitos ni criterios de aceptación.**

| Área | Pregunta útil | Respuesta actual |
| --- | --- | --- |
| Infraestructura | ¿Dónde corre, cuánto cuesta y qué pasa si falla? | Núcleo local; API solo para visión, con tope de gasto |
| Visión | ¿Qué aporta la imagen y cómo se corrige un error? | Propone conexiones; la persona las confirma (etapa 5) |
| Herramientas (MCP) | ¿Otro agente necesita usar esta función? | Sí: revisar un circuito confirmado y listar componentes, sin red ni archivos |
| Conocimiento (RAG) | ¿De dónde sale cada dato y se puede citar? | Catálogo con página del datasheet (etapa 2); búsqueda exacta antes que vectorial |
| Ajuste fino (LoRA) | ¿Hay un fallo medido que solo se corrige entrenando? | No hay datos todavía; primero se evalúa el modelo base |
| Seguridad | ¿Qué entrada no es confiable y qué puede salir del equipo? | Entrada validada desde la etapa 1; sanitización y clave local en la etapa 5 |

La seguridad se revisa en todas las etapas. Las demás áreas solo se aplican cuando aportan algo.

## Alcance de la fase actual

Diseño, código sin conexión y guías, según D23. Todo lo de la columna central está hecho.

| Etapa | En esta fase | Aplazado |
| --- | --- | --- |
| 2 | Catálogo con citas | — |
| 3 | Informe, corrección manual y perfiles | — |
| 4 | Detección de cambios con imágenes de prueba y presupuesto con API simulada | Ajuste con una cámara real |
| 5 | Visión por API, sanitización, ajustes, MCP y plugin | Prueba con un proveedor real y comparación con fotos |
| 6 | — | Todo |

### Guías previstas

Cada guía se escribe junto con el código que explica:

- [x] [Describir un circuito en JSON e interpretar el informe](guias/01-circuito-e-informe.md).
- [x] [Añadir una regla eléctrica con sus pruebas](guias/02-agregar-una-regla.md).
- [x] [Añadir un componente al catálogo con su cita](guias/03-agregar-un-componente.md).
- [x] [Conectar una API de visión de forma segura](guias/04-conectar-una-api-de-vision.md), sin probar con una real.
- [x] [Formas de uso](guias/05-formas-de-uso.md).
- [x] [Elegir y medir una cámara](guias/06-camaras.md), sin probar con una física.
- [x] [Empezar en Wokwi y revisar aquí](guias/07-wokwi.md).
- [x] [Instalar](instalar.md), sin probar en Windows ni macOS.
- [x] [Instalar en un agente](instalar-agente.md), sin probar una conversación completa.
- [x] [Actualizar y publicar](guias/08-actualizar-y-publicar.md).

## Sesión de cámara

| Consumo | Cuándo se revisa |
| --- | --- |
| Manual | Cuando la persona lo pide |
| Por etapas | Cuando la persona indica que terminó una etapa |
| Continuo | Tras cada cambio, con la imagen quieta y enfocada |

Los dos primeros funcionan igual por dentro; cambia la indicación en pantalla. En todos se exige encuadre autorizado, imagen sanitizada, presupuesto y registro del envío. El orden y los fallos están en la [guía 4](guias/04-conectar-una-api-de-vision.md#qué-ya-está-resuelto).

La propuesta no admite tensiones, límites ni modos de GPIO: los escribe la persona. Cada diferencia con el circuito confirmado debe aceptarse o rechazarse. Un pin que la cámara no ve no se considera desconectado.

Riesgos conocidos:

- un modelo puede cambiar los identificadores entre revisiones y mostrar cambios que no existen;
- los umbrales de movimiento, enfoque y encuadre solo se probaron con imágenes sintéticas;
- la sanitización puede omitir texto y no detecta caras.

## Etapas siguientes

Cuando se retome la conexión real, la **etapa 5** empieza con fotos anotadas. El proveedor de visión se elige por conexiones correctas, conexiones inventadas, costo, tiempo y política de datos.
