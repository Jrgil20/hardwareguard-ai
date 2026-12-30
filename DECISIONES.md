# Decisiones — HardwareGuard AI

Registro de decisiones del proyecto. Cómo se construye está en el [plan de implementación](docs/implementacion.md). La [especificación para la DGX Spark](docs/historico/especificacion-dgx-spark.md) es solo un antecedente.

- **Confirmada:** la decidió o aprobó el autor. D11–D22 las propuso el asistente y el autor las aprobó el 2026-12-30.
- D25–D28 las propuso el asistente y el autor las aprobó el 2026-12-30.
- **[NO VERIFICADO]:** dato sin medición ni fuente primaria.

## Contexto del cambio (2026-12-30)

HardwareGuard AI nació como idea para el proyecto final de Inteligencia Artificial Aplicada, pensada para la NVIDIA DGX Spark. La idea gustó, pero no cumplía con lo solicitado para ese proyecto. Continúa por sí sola, fuera de la materia y sin esa máquina.

Al perder ese cómputo se replanteó la implementación: menos modelos locales, más métodos deterministas y modelos por API donde hagan falta.

**El núcleo no cambia:** revisar un circuito, detectar errores eléctricos y justificar cada hallazgo con reglas y datasheets.

## Decisiones confirmadas

### D1 — Proyecto independiente

Los requisitos del curso ya no obligan. Los [requisitos originales](docs/historico/requisitos-curso.md) se conservan como antecedente. Cada componente debe justificarse por su utilidad.

Los seis pilares del curso tampoco son obligatorios, pero sirven como [consideraciones transversales](docs/implementacion.md#consideraciones-transversales): ayudan a no olvidar un área. Que un pilar no se use es una respuesta válida si se explica por qué.

### D2 — Sin DGX Spark

La Spark no se usa para desarrollar, entrenar, ejecutar ni demostrar el sistema.

### D3 — GPU alquilada, como mucho, para entrenar

Si hace falta entrenar, se usará RunPod o Google Colab. No hay entrenamiento previsto ni gasto aprobado.

### D4 — Primero, métodos deterministas

Todo lo que pueda resolverse con reglas, cálculo o búsqueda exacta se resuelve así. Los modelos se reservan para tareas que lo necesiten, como interpretar una foto.

### D5 — Modelos por API en lugar de varios modelos locales

Se permiten modelos externos de visión y de apoyo a decisiones. Los datos pasan antes por una capa de sanitización y un proxy; LiteLLM es el candidato.

Esto **retira la regla «100 % local / air-gapped»** de la especificación original. Los modelos locales quedan como posible variante para una instalación industrial que no pueda enviar datos fuera; no forman parte de la primera versión.

### D6 — Cámara siempre conectada

La cámara es la entrada principal y acompaña el montaje durante toda la sesión. No es una herramienta de fotos sueltas.

### D7 — La persona define su experiencia y su consumo

Cada persona elige cuánta ayuda recibe y cuántos tokens está dispuesta a gastar. Quien monta circuitos a diario no necesita la misma supervisión que un principiante.

### D8 — Proyecto open source

El código será abierto, con la licencia indicada en D9.

### D9 — Licencia Apache-2.0

El texto está en [`LICENSE`](LICENSE). Permite uso personal, educativo y comercial, e incluye una concesión expresa de patentes [11]. A cambio, una empresa puede crear una versión cerrada. Se descartó AGPL-3.0, que obliga a publicar las mejoras incluso en servicios en red [11].

La elección afecta a las dependencias:

- PyMuPDF, prevista en la especificación original, usa AGPL-3.0 o licencia comercial [12]. Conviene evitarla y usar pdfplumber, que es MIT [13].
- LiteLLM es MIT salvo su carpeta `enterprise/` [14]; no se debe depender de esa carpeta.

Además, cada persona usa su propia clave de API, y el repositorio no incluye claves, fotos privadas ni PDFs de fabricantes sin permiso de redistribución. Se publican enlaces a los datasheets y los límites extraídos con su cita.

### D10 — Ayuda y consumo son ajustes separados

Un experto puede querer mucha revisión en un montaje costoso, y un principiante puede tener poco presupuesto. Por eso no conviene unir ambos ajustes en un solo «nivel».

**Ayuda: cuánto interviene y explica**

| Perfil | Comportamiento |
| --- | --- |
| Principiante | Guía por pasos, explica cada hallazgo y pide confirmar las conexiones nuevas |
| Intermedio | Avisa de fallas y dudas; explicación breve |
| Experto | Solo fallas críticas y dudas que las afecten; sin explicaciones salvo que las pida |

**Consumo: cuándo se llama a la API**

| Modo | Cuándo revisa |
| --- | --- |
| Manual | Solo cuando la persona lo pide |
| Por etapas | Al terminar un bloque y antes de energizar |
| Continuo | Tras cada cambio relevante, cuando la imagen se estabiliza |

El perfil propone un modo, pero la persona puede cambiarlo. Valores iniciales: principiante con «continuo», intermedio con «por etapas» y experto con «manual».

## Arquitectura resultante

```text
cámara ──► detección local de cambios ──► ¿toca revisar? ¿queda presupuesto?
                                              │ sí
                                              ▼
           sanitización local ──► proxy ──► API de visión
                                              │
                                   conexiones propuestas
                                              ▼
circuito en JSON ─────────────► validación y corrección humana
                                              │
                                    circuito confirmado
                                              ▼
                         reglas eléctricas + datasheets con cita
                                              │
                                              ▼
                              informe: falla / sin fallas detectadas /
                                       no concluyente
```

El video se procesa en el equipo y no se envía. Solo salen imágenes puntuales, ya sanitizadas.

El núcleo también acepta un circuito en JSON, para desarrollarlo y probarlo sin cámara ni conexión.

| Tarea | Método | ¿Usa modelo? |
| --- | --- | --- |
| Cortocircuito, 5 V→3,3 V, LED sin resistencia | Reglas sobre el grafo del circuito | No |
| Corrientes y tensiones | Cálculo; ngspice más adelante | No |
| Límites del componente | Tabla revisada, con página del datasheet | No |
| Búsqueda en datasheets | Número de parte exacto y BM25 | No |
| Veredicto e informe | Resultado de las reglas y plantillas | No |
| Saber si el montaje cambió y la imagen es nítida | Visión clásica local (OpenCV) | No |
| Decidir cuándo revisar y cuánto gastar | Modo elegido y contador de presupuesto | No |
| Leer componentes y cables en una foto | API de visión; salida validada y confirmada | Sí |
| Extraer datos de un datasheet nuevo | Parser; modelo opcional con revisión humana | Opcional |

## Riesgos

### La visión sigue siendo el punto débil

Usar una API potente no lo resuelve. En SCHetch, una prueba de reconstrucción de esquemas de PCB, el mejor de 13 modelos alcanzó un 51,9 % de coincidencia media de conexiones en modo de recuperación [1]. Son esquemas y no fotos de protoboard, así que la cifra no se traslada directamente, pero justifica la corrección humana.

### Sanitizar texto no sanitiza fotos

La guía de Presidio en LiteLLM describe el enmascarado de texto [2]. No debe asumirse que cubre las imágenes. Presidio tiene un módulo aparte para texto dentro de imágenes, que su documentación marca como beta y no apto para producción [3].

Tampoco reconoce por sí solo que un diseño sea confidencial: detectar datos personales y proteger propiedad intelectual son problemas distintos.

### LiteLLM concentra claves y ha sufrido ataques

En 2026 se publicaron versiones comprometidas en dos ocasiones: 1.82.7 y 1.82.8 en marzo [4], y 1.107.0 en octubre [5]. La de octubre tenía procedencia y firma válidas [6], de modo que verificar la firma no basta.

### Creer que la cámara protege todo el tiempo

Entre una revisión y otra nadie analiza el circuito. La cámara tampoco ve tensiones, cables tapados ni fallas internas. La pantalla debe mostrar cuándo fue la última revisión y avisar si el montaje cambió después. El sistema ayuda, pero no es un dispositivo de seguridad.

### Dependencia externa

Los modelos cambian, cuestan dinero y pueden no estar disponibles. Las respuestas pueden variar. Por eso el resultado del modelo se guarda y se confirma antes de aplicar las reglas: el mismo circuito confirmado debe dar siempre el mismo veredicto.

## Decisiones técnicas confirmadas

### D11 — El modelo nunca da el veredicto

Un modelo de decisión puede pedir otra foto, señalar una conexión dudosa o elegir qué proveedor usar. No puede aprobar un circuito, anular una regla ni inventar un límite eléctrico. Si falta un dato, el resultado es «no concluyente».

### D12 — Sanitización local y determinista, no un modelo

Antes de enviar una foto:

1. Eliminar metadatos, incluida la ubicación.
2. Recortar a la zona del circuito.
3. Tapar texto ajeno al circuito y conservar los códigos de los componentes.
4. Mostrar la imagen final al iniciar la sesión y pedir permiso para el encuadre elegido. Si el encuadre cambia, volver a pedirlo.
5. Registrar qué se envió, a quién y su huella SHA-256, sin guardar claves.

El texto leído en la foto se trata como dato, nunca como instrucción.

### D13 — LiteLLM como proxy reemplazable

> D25 lo hace opcional.

LiteLLM ofrece un punto de acceso único a varios proveedores, claves con presupuesto, registro de gasto y filtros [7]. A cambio, añade un servicio que mantener y asegurar.

- El código depende de una interfaz propia, no de LiteLLM.
- La versión y la imagen se fijan por hash; nunca `latest`.
- Se revisan los avisos de seguridad antes de instalar o actualizar.
- Corre aislado, accesible solo desde el equipo y con claves de gasto limitado.
- La sanitización ocurre antes del proxy, no solo dentro de él.
- El límite de gasto se controla también en la aplicación. Sin base de datos, los presupuestos de LiteLLM no bloquean nada y las llamadas continúan [10].

No hace falta hasta conectar la primera API de visión.

### D14 — Elegir la API de visión con una prueba propia

Anotar un conjunto pequeño de fotos y comparar proveedores por conexiones correctas, conexiones inventadas, costo y tiempo. No se elige modelo todavía.

La política de datos es criterio de descarte. Por ejemplo, Gemini API usa el contenido del nivel gratuito para mejorar sus productos, con posible revisión humana; en el nivel de pago no lo usa para ese fin [8]. El nivel gratuito serviría solo para fotos de prueba sin información privada. Venezuela figura entre sus países disponibles [9]; el medio de pago está [NO VERIFICADO].

### D15 — Reglas comunes de ayuda y consumo

Detallan cómo aplicar D10:

- El perfil cambia la frecuencia y el detalle, nunca las reglas eléctricas ni la gravedad de una falla.
- Solo se confirman las conexiones nuevas o modificadas, no el circuito completo.
- La persona fija un tope por sesión y otro por mes, en tokens o dinero. Ambos empiezan en cero: sin tope definido no hay llamadas de pago.
- Antes de cada llamada se reserva su costo máximo estimado. Si no cabe en el tope, no se hace.
- Al agotarse el presupuesto, la revisión por API se detiene y se avisa. Las reglas locales siguen funcionando sobre el último circuito confirmado.

### D16 — Revisar por cambios, no por tiempo

Enviar una imagen cada 5 segundos durante 2 horas supone 1.440 llamadas. Revisar 20 cambios en la misma sesión supone 20: 72 veces menos. Los 20 cambios son un ejemplo, no una medición.

La detección local compara la imagen con la última revisada, espera a que salgan las manos y descarta fotos borrosas. Un cambio de luz puede activarla por error y un cable pequeño puede pasar inadvertido; ambos casos deben medirse. Siempre habrá un botón para revisar.

### D17 — Orden de trabajo

1. Formato JSON del circuito y tres reglas eléctricas, con pruebas.
2. Tabla de límites de pocos componentes, con citas a sus datasheets.
3. Informe, corrección manual y perfiles de ayuda.
4. Cámara conectada, detección local de cambios y contador de presupuesto con una API simulada.
5. Fotos anotadas, sanitización, proxy y comparación de APIs de visión.
6. ngspice, KiCad o LoRA, solo si resuelven un fallo medido.

Los pasos 1 a 4 no necesitan GPU, API ni gasto en modelos; el 4 requiere una cámara. Este orden sustituye al plan del [PR #1](https://github.com/Jrgil20/hardwareguard-ai/pull/1), que suponía un modelo local en la Spark.

### D18 — Un solo paquete de Python, sin MCP al inicio

> D24 añade MCP como otro adaptador, tal como se preveía aquí.

Python 3.12, dominio sin dependencias externas y validación con Pydantic en los bordes. Los servicios separados y el servidor MCP de la especificación original respondían a los requisitos del curso; aquí añadirían trabajo sin mejorar el primer resultado. Si más adelante hace falta MCP, se añade como otro adaptador.

### D19 — El circuito se representa por redes de pines

Las reglas eléctricas trabajan sobre pines unidos, no sobre cables ni agujeros de protoboard. La propuesta de la visión usa un formato distinto y solo se convierte en circuito tras la confirmación.

Una foto no muestra si un GPIO es entrada o salida. Ese dato queda como desconocido hasta que la persona lo indique, y puede producir un resultado no concluyente.

### D20 — Línea de comandos primero, web local después

La primera etapa se usa desde la terminal. La interfaz gráfica será una web servida solo en el propio equipo.

### D21 — Webcam USB fija como primera cámara

Un encuadre estable facilita detectar cambios. A cambio, exige un soporte. El teléfono puede añadirse después con la misma interfaz.

> D29 añade cámaras integradas y de red.

### D22 — Alcance inicial: baja tensión en protoboard

Quedan fuera los circuitos conectados a la red eléctrica, las PCB y las tierras aisladas.

### D23 — Fase actual: diseño, código y guías

El proyecto no se terminará ahora. En esta fase se avanza en diseño, código que funcione sin conexión y guías para que otra persona, o el propio autor más adelante, pueda continuar.

- No se conecta ninguna API ni se crean cuentas o claves. El código que las necesite se prueba con una API simulada.
- Lo que dependa de una API real se documenta como **no probado**. La simulación comprueba nuestro código, no la calidad de un modelo.
- La elección del proveedor de visión (D14) queda aplazada.
- No se exige revisión por otra familia de modelos. La comprobación son las pruebas, la integración continua y la revisión del autor.

## Formas de uso (2026-12-30)

### D24 — Varias formas de uso, un solo núcleo

Pedida por el autor: el código no debe limitar a nadie, y cada persona debe poder usarlo como quiera.

| Forma | Para quién |
| --- | --- |
| Clonar y configurar | Quien quiere modificarlo o integrarlo |
| Interfaz web con Ajustes | Quien prefiere no usar la terminal ni editar archivos |
| Plugin, skill o MCP | Quien ya trabaja con Claude Code, OpenCode, Codex o Perplexity |

Todas llaman a las mismas reglas. Hay una sola skill y un solo servidor MCP; cada agente solo cambia la forma de instalarlos [15][16][17].

Apache-2.0 (D9) ya permite cualquier uso, también comercial y cerrado. Solo exige conservar la licencia y los avisos, e indicar los archivos modificados.

### D25 — Conexión directa; LiteLLM es opcional

Cambia D13. HardwareGuard habla con cualquier API compatible con OpenAI: un proveedor, LiteLLM u Ollama en el propio equipo.

- **A favor:** un novato solo pega una clave, sin instalar ni proteger otro servicio.
- **En contra:** se pierde un punto único para varias claves. Quien lo necesite puede indicar la dirección de su LiteLLM.
- La sanitización, los topes y el registro siguen en la aplicación, antes de cualquier envío.
- Se exige `https`, salvo en el propio equipo, y no se siguen redirecciones.

El tope puede superarse, como mucho, por una revisión: el proveedor puede contar más tokens de los reservados y eso se sabe después.

### D26 — La clave se guarda en un archivo privado

Va en `~/.hardwareguard/credentials.json`, legible solo por el usuario en Linux y macOS, o en la variable `HARDWAREGUARD_API_KEY`, junto con su dirección en `HARDWAREGUARD_API_URL`. En Windows depende de los permisos de la carpeta personal.

- **En contra:** no está cifrada; un programa que corra con el mismo usuario puede leerla.
- **Alternativa descartada por ahora:** el llavero del sistema, que añade una dependencia y falla en equipos sin escritorio.
- Toda clave queda ligada a la dirección para la que se dio, también la del entorno. Sin una dirección que coincida, no se usa. La interfaz nunca la devuelve.

### D27 — El agente mira la foto con su modelo

Así no hace falta otra clave. A cambio, **la foto va al proveedor del agente sin nuestra sanitización ni nuestros topes**, y la skill debe avisarlo.

El servidor MCP solo revisa circuitos y lista componentes. No usa red, archivos, cámara ni claves. Sin `confirmed_by_user` no entrega veredicto; ese dato lo declara el agente, así que es una guía y no una garantía.

### D28 — También se aceptan fotos sueltas

Matiza D6. La cámara sigue siendo la entrada principal, pero una foto permite probar el proyecto sin montar una webcam. Usa los mismos controles y solo se envía cuando la persona lo pide.

### D29 — Cada cámara es distinta

Pedida por el autor: la resolución, la conexión y la calidad cambian de una cámara a otra, y eso afecta a la confiabilidad.

OpenCV advierte que el resultado de un ajuste depende del equipo, el controlador y el sistema [18], y que puede aceptarse sin que la cámara lo aplique [19]. Por eso:

- **Solo cuentan las imágenes recibidas.** Se pide 1920×1080; si no llega nada, se usa el modo propio de la cámara. La resolución mostrada es la real.
- **Se admiten cámaras USB, integradas y de red** (`http`, `https` y `rtsp`), con giro. La persona elige por la imagen, no por el número.
- **Cambiar de resolución o reconectar exige autorizar otra vez.** Las zonas tapadas se guardan en píxeles: con otro tamaño dejarían algo privado a la vista.
- **La detección se adapta.** El umbral sube con el ruido del sensor, hasta un máximo, y la nitidez exigida baja si la persona aceptó un encuadre poco nítido. A cambio, una cámara ruidosa o borrosa detecta peor los cables finos, y se avisa.
- **Los avisos de calidad no bloquean.** La persona decide, y sigue confirmando cada conexión.
- **`hardwareguard cameras --test N` mide cada cámara** sin guardar ni enviar imágenes.

La dirección de una cámara de red no se guarda porque puede llevar contraseña. Con `http` y `rtsp`, el video viaja sin cifrar por la red local.

Se descartó abrir la cámara desde el navegador: facilita los permisos, pero la terminal y la web verían imágenes distintas.

Los umbrales siguen **[NO VERIFICADO]** hasta medir cámaras reales.

### D30 — La web local se abre con un enlace secreto

Pedida por el autor. Escuchar solo en `127.0.0.1` frena a otros equipos, pero no a otros usuarios del mismo: podían ver la cámara, gastar saldo o cambiar los ajustes.

- Cada inicio crea códigos nuevos de 256 bits, que no se guardan en disco.
- El enlace cambia el código por una cookie que las páginas no pueden leer. Sin ella solo se sirven los archivos públicos de la interfaz.
- **El navegador se abre con otro código, de un solo uso**, porque el sistema puede mostrar a otros usuarios con qué dirección se abrió. Si se repite, se cierran las sesiones y la terminal muestra un enlace nuevo.
- La alternativa era pedir una contraseña, que habría que elegir, recordar y guardar.

**No protege** de un programa que corra con tu mismo usuario: puede leer tus archivos y tu navegador. Las cookies tampoco distinguen puertos, así que no abras otras páginas de `127.0.0.1` en las que no confíes mientras usas HardwareGuard.

### D31 — Demo pública sin clave

Pedida por el autor. Es una página estática con el editor, los ejemplos y la simulación.

- **Usa la misma interfaz y las mismas reglas**, no una copia: Python corre en el navegador con [Pyodide](https://pyodide.org/en/stable/usage/packages-in-pyodide.html). La alternativa, reescribir las reglas en JavaScript, crearía dos veredictos que mantener iguales.
- **No tiene claves, fotos ni cámara.** Tesseract no corre ahí, y sin él no se pueden tapar los textos. En la simulación, ese tapado también es simulado y la página lo avisa.
- **No carga nada de otros sitios.** La compilación descarga Pyodide 314.0.8 y comprueba su huella SHA-256; la política de contenido solo permite conectarse a la propia página.
- **Dónde se publica:** ver D33.
- **Costo:** la página pesa 29 MB. Unos 14 MB son para la simulación y solo se descargan al abrirla.

**Aplazado: usar una clave en la demo.** OpenAI pide [no usar claves en navegadores](https://help.openai.com/en/articles/5112595-best-practices-for-api-key-safety), y los sitios de proyecto de un usuario [comparten dominio](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages). Si se retoma, la opción es [OpenRouter con OAuth](https://openrouter.ai/docs/guides/overview/auth/oauth), con límite y vencimiento, la clave solo en memoria y el tapado de textos resuelto antes. Fuentes consultadas el 2026-12-30.

### D32 — Los proyectos de Wokwi se abren aquí

Pedida por el autor: suele empezar en un simulador ligero. HardwareGuard no simula; lo complementa.

- **Se empieza por Wokwi** porque su formato es [JSON documentado](https://docs.wokwi.com/diagram-format) y conserva las conexiones. Tinkercad solo exporta el circuito como [placa `.brd`, imagen, PDF o lista de piezas](https://www.tinkercad.com/blog/tinkertips-export-options), y Falstad describe esquemas sin placas Arduino. Quedan aplazados.
- **Se abre un archivo, no un enlace.** La descarga por enlace existe, pero no está en su documentación, y obligaría a conectarse a internet.
- **Cada placa se divide en alimentación y chip**, para aplicar los límites citados. Se añade el ATmega328P del Uno y el Nano al catálogo.
- **Lo que no se sabe no se inventa:** los sensores quedan sin datos y `pinMode` solo se lee si no hay ambigüedad. La persona ve la lista de supuestos.
- **El ZIP se lee en memoria**, con límites de tamaño. No se extrae ni se ejecuta nada.

Detalles en la [guía 7](docs/guias/07-wokwi.md). Fuentes consultadas el 2026-12-30.

### D33 — GitHub Pages lee `docs/`

Pedida por el autor. Pages solo sirve archivos estáticos: se queda corto para usar la app con clave y cámara, pero sirve para explicar qué es y cómo se instala.

- **No hay nada que construir.** Pages convierte el Markdown de `docs/` en `main` con Jekyll. Se descarta un generador propio, que se llegó a escribir: era más código que mantener.
- **Se publica solo** al fusionar un cambio en `docs/`. Como `main` está protegida, siempre pasa por un PR.
- **La demo de D31 queda fuera.** Son 29 MB que cada instalación desde Git descargaría. Se puede construir en local. Si se quiere publicar, conviene un repositorio aparte.
- **Sin analítica, cookies ni recursos de otros sitios.**

### D34 — El agente se instala con un texto para copiar

Pedida por el autor. La persona pega un texto y el agente lee [`docs/instalar-agente.md`](docs/instalar-agente.md), que también sirve para hacerlo a mano.

- **Una sola página para todos los agentes.** El mismo plugin sirve en Claude Code y en Codex; OpenCode y otros usan MCP y `SKILL.md`.
- **El agente debe pedir permiso** antes de ejecutar comandos, y no necesita claves.
- **Lee las instrucciones del canal estable**, no de `main`: un cambio sin publicar no llega a los agentes de otras personas.

### D35 — Dos canales: estable y alfa

Pedida por el autor.

- **Estable es la rama `estable`**, que solo avanza al publicar una versión. Así los comandos no cambian en cada una. La alternativa, escribir la etiqueta en cada comando, obliga a editar la documentación cada vez y deja copias antiguas.
- **Alfa es `main`.** No se publican versiones alfa aparte.
- **`hardwareguard --version` dice el canal y el commit**, leídos de lo que instaló `uv`.
- **Qué actualizar con cada cambio** está en la [guía 8](docs/guias/08-actualizar-y-publicar.md), y las pruebas comprueban una parte.
- **No se publica en PyPI** por ahora.

### D36 — Ajustes tras probar un montaje real

El autor propuso probar con su proyecto [watchdog-cadena-frio](https://github.com/Jrgil20/watchdog-cadena-frio): ESP32-S3, DHT11, y relé con PN2222. La versión 0.1.0 no aprobaba el montaje correcto y daba 37 hallazgos casi repetidos en su simulación.

- **Los hallazgos no concluyentes se agrupan** por red o por grupo de redes unidas. Las fallas siguen separadas.
- **Una entrada con resistencia hacia una tensión excesiva es falla**, si no hay ningún otro camino. Antes era no concluyente. Con cualquier otra pieza en el recorrido se mantiene la duda.
- **El transistor NPN es un tipo propio:** la base y el colector solo se comunican por el emisor. Un PNP no se admite, porque su base sí puede llevar la tensión del emisor hasta el pin.
- **HG004 avisa de las tierras sin unir.** Al quitar las dudas falsas del transistor, un montaje sin tierra común habría salido sin fallas.
- **Los límites del ESP32-S3** vienen del datasheet v1.8 de ESP32-S3-WROOM-1. IO35 a IO37, IO47 e IO48 quedan fuera porque dependen de la variante.

### D37 — Un relé sin diodo no puede salir sin fallas

El autor lo pidió antes de publicar la 0.2.0.

- **La bobina y el diodo son tipos propios.** Sin ellos, el programa no distingue un relé de un pulsador.
- **Es falla solo en el caso claro:** bobina entre una fuente y el colector de un NPN, sin nada más en el colector. Otra pieza podría ser una protección distinta, como un varistor, y deja el resultado no concluyente.
- **Una pieza `other` activada por un NPN deja el resultado no concluyente,** porque podría ser una bobina sin declarar. A cambio, una carga que no lo sea, como una tira de LED, tampoco sale sin fallas.

## Pendiente de medir

Queda aplazado hasta que se conecte una API o una cámara real:

- Proveedor de visión: se elige con la prueba de D14.
- Umbrales para detectar cambios en la imagen.
- Costo real por revisión.

## Fuentes

Consultadas el 2026-12-30.

1. SCHetch: https://arxiv.org/html/2612.19037
2. LiteLLM, enmascarado con Presidio: https://docs.litellm.ai/docs/proxy/guardrails/pii_masking_v2
3. Presidio Image Redactor: https://presidio.dataprivacystack.org/image-redactor/
4. LiteLLM, incidente de marzo de 2026: https://docs.litellm.ai/blog/security-update-march-2026
5. LiteLLM, incidente de octubre de 2026: https://docs.litellm.ai/blog/security-incident-oct-21-2026
6. LiteLLM, seguridad de la cadena de suministro: https://docs.litellm.ai/docs/proxy/security/supply_chain
7. LiteLLM AI Gateway: https://docs.litellm.ai/docs/simple_proxy
8. Términos de Gemini API: https://ai.google.dev/gemini-api/terms
9. Países disponibles de Gemini API: https://ai.google.dev/gemini-api/docs/available-regions
10. LiteLLM, presupuestos y límites: https://docs.litellm.ai/docs/proxy/users
11. Comparación de licencias: https://choosealicense.com/licenses/
12. PyMuPDF, licencia: https://github.com/pymupdf/PyMuPDF#licensing
13. pdfplumber, licencia: https://github.com/jsvine/pdfplumber/blob/stable/LICENSE.txt
14. LiteLLM, licencia: https://github.com/BerriAI/litellm/blob/main/LICENSE
15. Claude Code, plugins: https://code.claude.com/docs/en/plugins-reference
16. OpenCode, skills: https://opencode.ai/docs/skills/ y MCP: https://opencode.ai/docs/mcp-servers/
17. Perplexity Computer, skills: https://www.perplexity.ai/help-center/en/articles/13914413-how-to-use-computer-skills
18. OpenCV, propiedades de captura: https://docs.opencv.org/5.x/main_modules/videoio_flags_base.html
19. OpenCV, `VideoCapture.set`: https://docs.opencv.org/5.0.0-alpha/javadoc/org/opencv/videoio/VideoCapture.html
