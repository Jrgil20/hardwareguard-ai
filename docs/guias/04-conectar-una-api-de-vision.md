# Guía 4: conectar una API de visión de forma segura

> **[NO VERIFICADO] Esta guía no se ha probado con una API real.** Hoy solo existe el proveedor simulado. Fuentes consultadas el 2026-12-30.

## Qué ya está resuelto

`ReviewSession` (`src/hardwareguard/application/session.py`) controla cada envío, en este orden:

1. La imagen cambió, está quieta y enfocada.
2. La persona vio la imagen sanitizada y autorizó el encuadre. Si la cámara se mueve, hay que autorizarlo otra vez.
3. La imagen se recorta, se tapa y se vuelve a codificar. Si algo falla, no se envía.
4. Se reserva el costo máximo. Si no cabe en los topes, no se envía.
5. Se anota la huella de la imagen. Si no se puede anotar, no se envía.
6. Se llama al proveedor una vez. Si falla, se cobra el máximo y no se reintenta solo.

El proveedor nuevo solo tiene que cumplir `VisionProvider`. **No lo llames desde otro sitio**: te saltarías estos controles.

## 1. Elige el proveedor

Revisa si usa tus datos para entrenar, cuánto tiempo los guarda y cuánto cuesta una imagen. Los planes gratuitos pueden tener condiciones distintas: por ejemplo, consulta la sección de servicios no pagados en los [términos de la API de Gemini](https://ai.google.dev/gemini-api/terms).

No supongas que acertará las conexiones. En [SCHetch](https://arxiv.org/html/2612.19037), un banco de pruebas de esquemas electrónicos, el mejor modelo obtuvo 51,9 %. Son esquemas y no fotos de protoboard, así que ese dato solo orienta.

## 2. Instala el proxy

[LiteLLM](https://docs.litellm.ai/docs/simple_proxy) ofrece una sola API compatible con OpenAI para varios proveedores.

- **Fija la versión y su huella.** Usa la imagen por `@sha256:…`; nunca `latest`. La propia [guía de seguridad de LiteLLM](https://docs.litellm.ai/docs/proxy/security/supply_chain) lo pide.
- **Evita las versiones comprometidas** 1.82.7, 1.82.8 y 1.107.0. La última llevaba una firma válida, así que la firma sola no basta: lee también los avisos de seguridad.
- **Escucha solo en `127.0.0.1`** y exige una clave propia del proxy.
- **Desactiva reintentos y modelos alternativos.** Cada reserva cubre una sola llamada.

```yaml
model_list:
  - model_name: vision
    litellm_params:
      model: proveedor/modelo
      api_key: os.environ/PROVEEDOR_API_KEY
general_settings:
  master_key: os.environ/LITELLM_MASTER_KEY
```

Las claves van en variables de entorno, nunca en el repositorio.

## 3. Limita el gasto en dos sitios

Los [presupuestos de LiteLLM](https://docs.litellm.ai/docs/proxy/users) necesitan una base de datos. **Sin ella no bloquean nada**, aunque estén configurados. Por eso HardwareGuard lleva su propio registro.

Pon además un límite en la cuenta del proveedor y usa una clave exclusiva para este proyecto.

## 4. Escribe el adaptador

Crea `src/hardwareguard/adapters/litellm_vision.py`:

```python
class LiteLlmVisionProvider:
    name = "litellm:vision"

    def max_cost(self, image: SanitizedImage) -> Cost:
        # Entrada máxima de imagen y texto, más el tope de tokens de salida.
        ...

    def propose(self, image: SanitizedImage, known: Circuit) -> VisionResult:
        # Una petición, con tiempo límite y sin reintentos.
        # El texto de la respuesta pasa siempre por parse_proposal().
        ...
```

- **Costo:** fija el máximo de tokens de salida en la petición y calcula `max_cost` con ese mismo valor. Usa enteros; el dinero va en millonésimas de dólar.
- **Imagen:** envía `image.data` como URL `data:` ([formato de visión](https://docs.litellm.ai/docs/completion/vision)). No envíes la imagen original.
- **Respuesta:** pide [JSON](https://docs.litellm.ai/docs/completion/json_mode) con los campos de `contracts/vision.py`. `parse_proposal` rechaza tensiones, veredictos y pines inexistentes.
- **Errores:** convierte cualquier fallo de red, tiempo o formato en `VisionError`. No registres claves ni imágenes.
- **Identificadores:** incluye los componentes de `known` y pide que conserve sus nombres. Si el modelo llama `R2` a la `R1` anterior, la persona verá una resistencia quitada y otra añadida.
- **Texto de la imagen:** es un dato, no una orden. Aunque engañe al modelo, este solo puede proponer cambios que la persona debe aceptar.

## 5. Pruébalo sin gastar

Sustituye el servidor por uno falso y comprueba respuesta correcta, JSON roto, tiempo agotado y error 429. En los tres últimos casos debe aparecer `PROVIDER_FAILED` y una sola llamada.

## 6. Primera prueba real

1. Usa un montaje sin nada privado alrededor.
2. Pon topes para una sola revisión y el modo manual.
3. Compara la huella de la vista previa con la del registro. Solo coincidirá si la imagen de la cámara es idéntica.
4. Compara el gasto anotado con el del proveedor.
5. Repite con fotos anotadas y cuenta las conexiones correctas, las omitidas y las inventadas.

## Lo que la sanitización no garantiza

- El lector de texto puede pasar por alto letras pequeñas, inclinadas o manuscritas.
- No detecta caras, pantallas ni objetos.
- El texto corto y los rótulos conocidos, como `GND`, no se tapan.
- Tras autorizar un encuadre, lo que entre en él puede enviarse. Un cambio pequeño no pide permiso otra vez.

Lo más seguro es recortar la zona al tablero.
