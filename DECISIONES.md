# Decisiones — HardwareGuard AI

Registro de decisiones del proyecto. Si contradice a [`README.md`](README.md), prevalece este documento.

- **Confirmada:** la decidió el autor.
- **Propuesta:** recomendación pendiente de confirmar; no se aplica todavía.
- **[NO VERIFICADO]:** dato sin medición ni fuente primaria.

## Contexto del cambio (2026-12-30)

HardwareGuard AI nació como idea para el proyecto final de Inteligencia Artificial Aplicada, pensada para la NVIDIA DGX Spark. La idea gustó, pero no cumplía con lo solicitado para ese proyecto. Continúa por sí sola, fuera de la materia y sin esa máquina.

La especificación original suponía 128 GB de memoria unificada y unos 46 GB ocupados en ejecución. Sin la Spark, ese diseño deja de ser el objetivo. Todavía no hay código, así que el cambio solo afecta a documentos.

## Decisiones confirmadas

### D1 — Proyecto independiente

Los requisitos del curso ya no obligan. [`docs/requirements.md`](docs/requirements.md) se conserva como antecedente. Cada uno de los seis pilares debe justificarse por su utilidad para el producto.

### D2 — Sin DGX Spark

La Spark no se usa para desarrollar, entrenar, ejecutar ni demostrar el sistema.

### D3 — Nube, como mucho, para entrenar

Si hace falta entrenar, se usará RunPod o Google Colab. No se elige proveedor ni se aprueba gasto en este documento.

Consecuencia: el sistema debe ejecutarse en hardware propio. Entrenar fuera es compatible con la regla de no llamar a servicios de nube en ejecución, pero los datos de entrenamiento sí salen del equipo. No deben incluir secretos ni datasheets con distribución restringida.

## Qué cambia

| Área | Diseño con Spark | Sin Spark |
| --- | --- | --- |
| Memoria | ~46 GB ocupados, >80 GB libres | Falta fijar el equipo objetivo y su límite (P1) |
| Visión | Qwen2.5-VL-32B Q4, ~21,5 GB | Hace falta un modelo menor (P2) |
| Razonador | Qwen2.5-Coder-14B Q8 + LoRA, ~16,2 GB, siempre cargado | Modelo menor, o ninguno en la primera versión (P3) |
| Concurrencia | Dos servidores de modelos a la vez | Carga secuencial como punto de partida |
| Contexto | Hasta 64k tokens | Contexto corto; pocos fragmentos por consulta |
| Embeddings y re-ranker | ~3,8 GB, siempre activos | Medir si el re-ranker compensa; BM25 como base |
| Latencia | VLM <3,5 s; RAG <400 ms | Metas retiradas hasta medir en el equipo real |
| LoRA | 1.500 pares, ~18 min en la Spark | Opcional; tiempo y costo por medir (P4) |
| Demo | `nvidia-smi` en la Spark, 5 minutos | Demo reproducible en el equipo objetivo |

Las cifras de la columna «con Spark» proceden de la especificación original; no hay mediciones registradas en el repositorio.

## Qué no cambia

- Las reglas eléctricas (ERC) son deterministas y no dependen de un modelo.
- ngspice, SQLite, BM25 y el servidor MCP no requieren la Spark.
- Se mantienen las citas obligatorias a datasheets, los contratos tipados, la lista blanca MCP, la protección de rutas y la auditoría.
- El sistema sigue siendo local en ejecución.

## Riesgos

1. **Visión.** Es el mayor riesgo. Un modelo menor puede confundir cables y pines, y una conexión mal leída invalida todo el análisis posterior. La calidad sobre fotos de protoboard está [NO VERIFICADA], también para el modelo de 32B.
2. **Falsa seguridad.** El sistema debe poder responder «no concluyente»; no debe aprobar un circuito a partir de conexiones dudosas.
3. **Latencia en CPU.** [NO VERIFICADO]. Puede obligar a un flujo por lotes en vez de interactivo.
4. **Sesiones de nube.** Un entrenamiento debe guardar checkpoints y poder reanudarse.

## Propuestas pendientes de confirmar

### P1 — Equipo objetivo

Diseñar para un equipo con 16 GB de RAM y sin suponer GPU dedicada. Es la opción más restrictiva: si funciona ahí, funciona en equipos mejores. A cambio, limita el tamaño del modelo y la velocidad.

### P2 — Modelo de visión

Evaluar primero Qwen2.5-VL-7B-Instruct Q4_K_M. Los archivos suman unos 6,0 GB (4,68 GB de pesos y 1,35 GB de proyector visual F16), sin contar contexto ni sistema [1]. Su licencia es Apache-2.0 [2].

La variante de 3B ocupa menos, pero usa la licencia `qwen-research` [3]; habría que revisarla antes de cualquier uso comercial.

Es un punto de partida, no una elección final: antes conviene comparar modelos de visión más recientes con las mismas fotos.

### P3 — Primera versión sin razonador

Flujo propuesto:

`foto → VLM → conexiones detectadas → corrección humana → ERC → datasheets → informe`

La persona confirma las conexiones antes del análisis. Cuesta un paso manual, pero contiene el mayor riesgo y evita cargar un segundo modelo. El informe puede salir de plantillas con los resultados del ERC y las citas.

### P4 — LoRA solo si hay un fallo medido

Medir primero el modelo base con un conjunto de fotos anotadas. Entrenar solo si aparece un error repetido que el ajuste pueda corregir. El objetivo probable sería la visión, no el razonador de 14B previsto originalmente.

| Opción | A favor | En contra |
| --- | --- | --- |
| Google Colab | Tiene nivel gratuito | GPU no garantizada; máximo de 12 h por sesión gratuita; SSH no permitido en el nivel gratuito [4] |
| RunPod | GPU elegida y volumen persistente | De pago: RTX A5000 24 GB desde USD 0,27/h, RTX 3090 desde USD 0,50/h y A40 48 GB desde USD 0,59/h, más almacenamiento [5] |

Recomendación: Colab para pruebas cortas y RunPod para una ejecución larga, con un tope de gasto aprobado antes.

### P5 — Orden de trabajo

1. ERC determinista con circuitos descritos en JSON y pruebas.
2. Búsqueda en datasheets con citas verificables.
3. Conjunto de fotos anotadas y evaluación de modelos de visión.
4. Integración con corrección humana.
5. SPICE, KiCad y LoRA, solo si aportan valor medido.

Los pasos 1 y 2 no necesitan GPU. Coinciden con las fases 1 y 2 del plan del [PR #1](https://github.com/Jrgil20/hardwareguard-ai/pull/1); su fase 3 todavía menciona la Spark y habría que ajustarla.

## Preguntas abiertas

- ¿Cuál es el equipo objetivo exacto y tiene GPU?
- ¿Para quién es: uso personal, laboratorio educativo o producto comercial?
- ¿Cuál es el presupuesto máximo de entrenamiento?

## Fuentes

Consultadas el 2026-12-30.

1. Archivos GGUF de Qwen2.5-VL-7B, ggml-org: https://huggingface.co/ggml-org/Qwen2.5-VL-7B-Instruct-GGUF/tree/main
2. Ficha de Qwen2.5-VL-7B-Instruct: https://huggingface.co/Qwen/Qwen2.5-VL-7B-Instruct
3. Metadatos de Qwen2.5-VL-3B-Instruct: https://huggingface.co/api/models/Qwen/Qwen2.5-VL-3B-Instruct
4. Preguntas frecuentes de Google Colab: https://research.google.com/colaboratory/faq.html
5. Precios de RunPod (página actualizada el 2026-12-15; pueden variar): https://www.runpod.io/pricing
