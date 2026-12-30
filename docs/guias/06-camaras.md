# Guía 6: elegir y medir tu cámara

> **[NO VERIFICADO]** Los valores de esta guía vienen de imágenes sintéticas. Faltan medidas con cámaras reales.

## 1. Encuentra la cámara

```bash
hardwareguard cameras
```

En la web, abre **Cámara**, elige «Cámara» y pulsa «Buscar cámaras»: verás una miniatura de cada una. Se encienden un momento, y nada se guarda ni se envía.

Una laptop puede mostrar dos cámaras integradas. La que sale en gris suele ser la infrarroja: elige la otra.

## 2. Mide si sirve

Coloca el montaje, no lo toques y ejecuta, con el número de tu cámara:

```bash
hardwareguard cameras --test 0
```

| Dato | Qué buscar | Si no llega |
| --- | --- | --- |
| Resolución | 480 píxeles o más en el lado menor; mejor 1280×720 | Acerca la cámara o usa otra |
| Imágenes por segundo | 5 o más | Más luz, otro puerto USB o mejor red |
| Nitidez | 20 o más | Limpia el lente, enfoca o ajusta la distancia |
| Ruido | Menos de 4 | Más luz |
| Cambios falsos | 0 % | Fija la cámara; evita sombras y luz parpadeante |

Repite la prueba si cambias la luz o la posición. Que la cámara pase la prueba no garantiza que el modelo lea bien los cables: revisa siempre la imagen limpia antes de autorizarla.

## 3. Comprueba que detecta un cable

```bash
hardwareguard watch --camera 0
```

Espera a «sin cambios», conecta un cable fino y retira la mano. Debe aparecer «cambio listo para revisar». Si no aparece, acerca la cámara.

## Teléfono o cámara de red

Usa una app que ofrezca el video por `http` o `rtsp` y escribe su dirección en «Cámara de red o girada», o ejecuta:

```bash
hardwareguard cameras --url http://192.168.1.20:8080/video
```

- La dirección exacta depende de la app o la cámara.
- Con `http` y `rtsp`, el video viaja sin cifrar por tu red. Úsalo solo en una red de confianza.
- HardwareGuard no guarda la dirección. En la terminal, tu historial sí puede guardarla con la contraseña; en la web, no.

## La cámara de una laptop

Sirve para probar, pero apunta hacia ti y no hacia la mesa. Muestra el montaje de frente y apoyado, no en la mano: cualquier movimiento cuenta como cambio.

## Si algo falla

- **No aparece:** cierra otras apps que la usen y revisa el permiso de cámara para tu terminal.
- **WSL o un contenedor:** normalmente no ven la cámara. Ejecuta HardwareGuard en el sistema principal o usa una cámara de red.
- **Se desconecta:** HardwareGuard reintenta solo. Al volver, pide autorizar otra vez la imagen, porque podría ser otra cámara.
- **Cambia de resolución:** también hay que autorizarla otra vez.
