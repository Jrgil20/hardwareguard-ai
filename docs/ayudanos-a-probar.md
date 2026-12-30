---
title: Ayúdanos a probar
---
# Ayúdanos a probar

HardwareGuard es un prototipo y falta probarlo con equipos reales. Elige una prueba, hazla y cuéntanos qué pasó. También sirve saber que algo funcionó.

**[Enviar mi resultado](https://github.com/Jrgil20/hardwareguard-ai/issues/new?template=prueba.yml)**: es un formulario de GitHub y necesitas una cuenta. Si usas un agente de IA, dile: «quiero colaborar con Jrgil20/hardwareguard-ai, sigue su [CONTRIBUTING.md](https://github.com/Jrgil20/hardwareguard-ai/blob/main/CONTRIBUTING.md)».

> **Antes de empezar:** usa solo montajes de baja tensión en protoboard, nunca conectados a la red eléctrica. No conectes la alimentación solo porque el resultado diga «sin fallas detectadas».

## Qué falta probar

Primero [instala HardwareGuard](instalar.md).

| Prueba | Qué necesitas | Qué queremos saber |
| --- | --- | --- |
| [Instalarlo](instalar.md) | Windows o macOS | Si los comandos funcionan tal como están escritos |
| [Abrir la web local](guias/05-formas-de-uso.md) | Firefox o Safari | Si el esquema y el editor se ven y responden bien |
| [Revisar un circuito tuyo](guias/01-circuito-e-informe.md) | Un montaje que conozcas bien | Si el resultado es correcto |
| [Abrir tu proyecto de Wokwi](guias/07-wokwi.md) | El ZIP del proyecto | Qué piezas no reconoce |
| [Usarlo con tu agente](instalar-agente.md) | Claude Code, Codex, OpenCode u otro | Si lee bien la foto y te pide confirmar antes de revisar |
| [Medir tu cámara](guias/06-camaras.md) | Una cámara USB, integrada o de red | Los datos de la medición y si detecta un cable nuevo |
| [Conectar una API de visión](guias/04-conectar-una-api-de-vision.md) | Una clave propia; tiene costo | Qué modelo usaste, qué leyó mal y cuánto gastó |

## Lo más útil: un resultado equivocado

Si dice «sin fallas detectadas» y el circuito tiene un error, o marca una falla que no existe, envíanos el circuito. Pulsa **Guardar** en la web local para descargar el JSON y pégalo en el formulario.

Mira antes [lo que ya sabemos que falta](https://github.com/Jrgil20/hardwareguard-ai/blob/main/STATUS.md).

## Qué no compartir

Los reportes son públicos. No incluyas:

- claves de API;
- el enlace con `codigo=` que abre la web local;
- la dirección de tu cámara de red;
- fotos en las que se vean personas, documentos o pantallas.

## Otra forma de ayudar

Si te resulta útil, [dale una estrella en GitHub](https://github.com/Jrgil20/hardwareguard-ai): entra al repositorio y pulsa **Star**, arriba a la derecha. Ayuda a que otras personas lo encuentren.
