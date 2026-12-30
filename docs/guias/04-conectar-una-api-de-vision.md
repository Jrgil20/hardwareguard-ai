# Guía 4: conectar una API de visión de forma segura

> **[NO VERIFICADO] Esta guía no se ha probado con una API real.** El adaptador se probó con un servidor falso. Fuentes consultadas el 2026-12-30.

## Qué ya está resuelto

`ReviewSession` (`src/hardwareguard/application/session.py`) controla cada envío, en este orden:

1. La imagen cambió, está quieta y enfocada.
2. La persona vio la imagen sanitizada y autorizó el encuadre. Si la cámara se mueve, hay que autorizarlo otra vez.
3. La imagen se recorta, se tapa y se vuelve a codificar. Si algo falla, no se envía.
4. Se reserva el costo máximo. Si no cabe en los topes, no se envía.
5. Se anota la huella de la imagen. Si no se puede anotar, no se envía.
6. Se llama al proveedor una vez. Si falla, se cobra el máximo y no se reintenta solo.

El adaptador `OpenAiVisionProvider` (`src/hardwareguard/adapters/openai_vision.py`) sirve para cualquier API compatible con OpenAI. Para otro formato, escribe una clase que cumpla `VisionProvider`. **No lo llames desde otro sitio**: te saltarías estos controles.

## 1. Elige el proveedor

Revisa si usa tus datos para entrenar, cuánto tiempo los guarda y cuánto cuesta una imagen. Los planes gratuitos pueden tener condiciones distintas: por ejemplo, consulta la sección de servicios no pagados en los [términos de la API de Gemini](https://ai.google.dev/gemini-api/terms).

No supongas que acertará las conexiones. En [SCHetch](https://arxiv.org/html/2612.19037), un banco de pruebas de esquemas electrónicos, el mejor modelo obtuvo 51,9 %. Son esquemas y no fotos de protoboard, así que ese dato solo orienta.

## 2. Configúralo

En la web, abre **Ajustes**, elige el proveedor, pega la clave y pulsa «Guardar y comprobar». Se consulta la lista de modelos, sin generar texto. Algunos proveedores muestran esa lista sin validar la clave, así que la confirmación definitiva es la primera foto.

- **Modelo:** debe aceptar imágenes y poder responder en JSON.
- **Precios:** son opcionales. Sin ellos, solo se puede limitar en tokens.
- **Reserva:** el gasto máximo que se aparta antes de cada envío. Los valores iniciales, 6000 de entrada y 4000 de salida, son una estimación **[NO VERIFICADO]**. Los modelos que razonan pueden necesitar más salida.

Desde la terminal, elige el proveedor en `~/.hardwareguard/config.json` y guarda la clave con `hardwareguard key set`:

```json
{
  "version": 1,
  "vision": {"base_url": "https://openrouter.ai/api/v1", "model": "proveedor/modelo"}
}
```

También puedes dar la clave por variables de entorno. Hacen falta las dos, para que la clave no se envíe nunca a otra dirección:

- `HARDWAREGUARD_API_KEY`: la clave.
- `HARDWAREGUARD_API_URL`: la dirección a la que pertenece, igual que `base_url`.

Si no coinciden, la clave del entorno se ignora y se usa la guardada para esa dirección, si existe. `hardwareguard doctor` lo avisa.

`HARDWAREGUARD_HOME` cambia la carpeta. Ahí se guardan también el gasto (`gasto.sqlite3`) y el registro de envíos (`envios.jsonl`), que contiene huellas y no imágenes.

## 3. Limita el gasto en dos sitios

Fija un tope por sesión y otro por mes en HardwareGuard. Pon además un límite en la cuenta del proveedor y usa una clave exclusiva para este proyecto.

El tope local puede superarse, como mucho, por una revisión: si el proveedor cuenta más tokens de los reservados, se sabe al recibir la respuesta.

## 4. LiteLLM, si lo necesitas

[LiteLLM](https://docs.litellm.ai/docs/simple_proxy) es útil para reunir varias claves o proveedores. No hace falta para empezar.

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

Los [presupuestos de LiteLLM](https://docs.litellm.ai/docs/proxy/users) necesitan una base de datos. **Sin ella no bloquean nada**, aunque estén configurados.

## 5. Si cambias el adaptador

- Haz una sola petición, con tiempo límite y sin reintentos.
- Pasa siempre la respuesta por `parse_proposal`, que rechaza tensiones, veredictos y pines inexistentes.
- Convierte cualquier fallo en `VisionError`, sin incluir la clave ni la respuesta.
- Prueba con el servidor falso de `tests/unit/test_settings.py`: respuesta correcta, JSON roto, tiempo agotado, error 429 y redirección.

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
