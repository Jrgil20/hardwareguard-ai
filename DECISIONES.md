# Decisiones — HardwareGuard AI

Registro de decisiones del proyecto. Si contradice a [`README.md`](README.md), prevalece este documento.

- **Confirmada:** la decidió el autor.
- **Propuesta:** recomendación pendiente de confirmar; no se aplica todavía.
- **[NO VERIFICADO]:** dato sin medición ni fuente primaria.

## Contexto del cambio (2026-12-30)

HardwareGuard AI nació como idea para el proyecto final de Inteligencia Artificial Aplicada, pensada para la NVIDIA DGX Spark. La idea gustó, pero no cumplía con lo solicitado para ese proyecto. Continúa por sí sola, fuera de la materia y sin esa máquina.

Al perder ese cómputo se replanteó la implementación: menos modelos locales, más métodos deterministas y modelos por API donde hagan falta.

**El núcleo no cambia:** revisar un circuito, detectar errores eléctricos y justificar cada hallazgo con reglas y datasheets.

## Decisiones confirmadas

### D1 — Proyecto independiente

Los requisitos del curso ya no obligan. [`docs/requirements.md`](docs/requirements.md) se conserva como antecedente. Cada componente debe justificarse por su utilidad.

### D2 — Sin DGX Spark

La Spark no se usa para desarrollar, entrenar, ejecutar ni demostrar el sistema.

### D3 — GPU alquilada, como mucho, para entrenar

Si hace falta entrenar, se usará RunPod o Google Colab. No hay entrenamiento previsto ni gasto aprobado.

### D4 — Primero, métodos deterministas

Todo lo que pueda resolverse con reglas, cálculo o búsqueda exacta se resuelve así. Los modelos se reservan para tareas que lo necesiten, como interpretar una foto.

### D5 — Modelos por API en lugar de varios modelos locales

Se permiten modelos externos de visión y de apoyo a decisiones. Los datos pasan antes por una capa de sanitización y un proxy; LiteLLM es el candidato.

Esto **retira la regla «100 % local / air-gapped»** de la especificación original. Los modelos locales quedan como posible variante para una instalación industrial que no pueda enviar datos fuera; no forman parte de la primera versión.

## Arquitectura resultante

```text
foto ──► sanitización local ──► proxy ──► API de visión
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

También se puede entrar con un circuito en JSON, sin foto ni API. Así el núcleo funciona y se prueba sin conexión.

| Tarea | Método | ¿Usa modelo? |
| --- | --- | --- |
| Cortocircuito, 5 V→3,3 V, LED sin resistencia | Reglas sobre el grafo del circuito | No |
| Corrientes y tensiones | Cálculo; ngspice más adelante | No |
| Límites del componente | Tabla revisada, con página del datasheet | No |
| Búsqueda en datasheets | Número de parte exacto y BM25 | No |
| Veredicto e informe | Resultado de las reglas y plantillas | No |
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

### Dependencia externa

Los modelos cambian, cuestan dinero y pueden no estar disponibles. Las respuestas pueden variar. Por eso el resultado del modelo se guarda y se confirma antes de aplicar las reglas: el mismo circuito confirmado debe dar siempre el mismo veredicto.

## Propuestas pendientes de confirmar

### P1 — El modelo nunca da el veredicto

Un modelo de decisión podría pedir otra foto, señalar una conexión dudosa o elegir qué proveedor usar. No podría aprobar un circuito, anular una regla ni inventar un límite eléctrico. Si falta un dato, el resultado es «no concluyente».

### P2 — Sanitización local y determinista, no un modelo

Antes de enviar una foto:

1. Eliminar metadatos, incluida la ubicación.
2. Recortar a la zona del circuito.
3. Tapar texto ajeno al circuito y conservar los códigos de los componentes.
4. Mostrar la imagen final y pedir confirmación.
5. Registrar qué se envió, a quién y su huella SHA-256, sin guardar claves.

El texto leído en la foto se trata como dato, nunca como instrucción.

### P3 — LiteLLM como proxy reemplazable

LiteLLM ofrece un punto de acceso único a varios proveedores, claves con presupuesto, registro de gasto y filtros [7]. A cambio, añade un servicio que mantener y asegurar.

- El código depende de una interfaz propia, no de LiteLLM.
- La versión y la imagen se fijan por hash; nunca `latest`.
- Se revisan los avisos de seguridad antes de instalar o actualizar.
- Corre aislado, accesible solo desde el equipo y con claves de gasto limitado.
- La sanitización ocurre antes del proxy, no solo dentro de él.

No hace falta hasta conectar la primera API de visión.

### P4 — Elegir la API de visión con una prueba propia

Anotar un conjunto pequeño de fotos y comparar proveedores por conexiones correctas, conexiones inventadas, costo y tiempo. No se elige modelo todavía.

La política de datos es criterio de descarte. Por ejemplo, Gemini API usa el contenido del nivel gratuito para mejorar sus productos, con posible revisión humana; en el nivel de pago no lo usa para ese fin [8]. El nivel gratuito serviría solo para fotos de prueba sin información privada. Venezuela figura entre sus países disponibles [9]; el medio de pago está [NO VERIFICADO].

### P5 — Orden de trabajo

1. Formato JSON del circuito y tres reglas eléctricas, con pruebas.
2. Tabla de límites de pocos componentes, con citas a sus datasheets.
3. Informe y corrección manual del circuito.
4. Fotos anotadas, sanitización, proxy y comparación de APIs de visión.
5. ngspice, KiCad o LoRA, solo si resuelven un fallo medido.

Los pasos 1 a 3 no necesitan GPU, API ni gasto. El plan del [PR #1](https://github.com/Jrgil20/hardwareguard-ai/pull/1) coincide en empezar por las reglas, pero su fase 3 supone un modelo local en la Spark y debe ajustarse.

## Preguntas abiertas

- ¿Es para uso personal, laboratorio educativo o producto comercial?
- ¿Las fotos pueden contener diseños confidenciales de terceros?
- ¿Cuál es el presupuesto mensual máximo de APIs?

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
