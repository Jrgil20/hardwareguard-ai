"""Servidor local. Escucha solo en 127.0.0.1."""

from __future__ import annotations

import json
import tempfile
import threading
import webbrowser
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING

import uvicorn
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from hardwareguard.adapters.settings import SettingsError, SettingsStore
from hardwareguard.application.profiles import AssistanceLevel, present
from hardwareguard.application.review import review_circuit
from hardwareguard.catalog import load_catalog
from hardwareguard.contracts.circuit import MAX_INPUT_BYTES, InvalidCircuitError, parse_circuit
from hardwareguard.contracts.report import PresentationOutput
from hardwareguard.web.access import Access

if TYPE_CHECKING:
    from hardwareguard.web.session import SessionPanel
    from hardwareguard.web.settings import SettingsPanel

HOST = "127.0.0.1"
_MAX_PHOTO_BYTES = 30_000_000
_STATIC = Path(__file__).parent / "static"
# Recarga desde la propia página: tras un enlace externo, SameSite=Strict retendría la cookie.
_OPENING = (
    '<!doctype html><title>HardwareGuard</title><meta http-equiv="refresh" content="0;url=/">'
)
_EXAMPLES = {
    "mega_a_esp32": "Salida de 5 V hacia un ESP32",
    "led_sin_resistencia": "LED sin resistencia",
    "led_con_resistencia": "LED con resistencia",
    "cortocircuito": "Cortocircuito",
}
_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; "
        "connect-src 'self'; font-src 'self'; base-uri 'none'; form-action 'none'; "
        "frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cache-Control": "no-store",
}


class LocalOnlyMiddleware:
    """Rechaza a otras páginas web y a quien no abrió el enlace secreto."""

    def __init__(self, app: ASGIApp, access: Access) -> None:
        port = access.port
        self._app = app
        self._access = access
        self._hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        self._origins = {f"http://{host}" for host in self._hosts}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = [
                    *message["headers"],
                    *((k.lower().encode(), v.encode()) for k, v in _HEADERS.items()),
                ]
            await send(message)

        request = Request(scope)
        origin = request.headers.get("origin")
        allowed = request.headers.get("host") in self._hosts and (
            origin is None or origin in self._origins
        )
        json_body = request.headers.get("content-type", "").split(";")[0] == "application/json"
        if not allowed:
            response: ASGIApp = PlainTextResponse("Origen no permitido", 403)
        elif denied := self._denied(request):
            response = denied
        elif request.method == "POST" and not json_body:
            response = PlainTextResponse("Se espera application/json", 415)
        else:
            response = self._app
        await response(scope, receive, send_with_headers)

    def _denied(self, request: Request) -> Response | None:
        path = request.url.path
        # Los archivos estáticos son públicos en el repositorio y no contienen datos.
        if path.startswith("/static/"):
            return None
        code = request.query_params.get("codigo")
        if path == "/" and request.method == "GET" and code is not None:
            cookie = self._access.exchange(code)
            if cookie is not None:
                return HTMLResponse(_OPENING, headers={"Set-Cookie": cookie})
        elif self._access.allows(request.headers.get("cookie", "")):
            return None
        if path == "/":
            return HTMLResponse((_STATIC / "acceso.html").read_bytes(), 401)
        return error("Abre otra vez el enlace que aparece en la terminal.", 401)


class BodyTooLargeError(Exception):
    pass


async def read_body(request: Request, limit: int = MAX_INPUT_BYTES) -> bytes:
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise BodyTooLargeError
    return bytes(body)


def error(message: str, status: int) -> JSONResponse:
    return JSONResponse({"error": message}, status)


async def index(request: Request) -> Response:
    return Response((_STATIC / "index.html").read_bytes(), media_type="text/html")


async def catalog(request: Request) -> Response:
    entries = (load_catalog().find(part) for part in load_catalog().parts())
    return JSONResponse(
        {
            entry.part: [pin for limit in entry.limits for pin in limit.pins]
            for entry in entries
            if entry is not None
        }
    )


async def examples(request: Request) -> Response:
    folder = files("hardwareguard") / "examples"
    return JSONResponse(
        [
            {
                "name": title,
                "circuit": json.loads((folder / f"{name}.json").read_text("utf-8")),
            }
            for name, title in _EXAMPLES.items()
        ]
    )


async def review(request: Request) -> Response:
    try:
        level = AssistanceLevel(request.query_params.get("level", "intermediate"))
    except ValueError:
        return error("nivel de ayuda no válido", 422)
    try:
        circuit = parse_circuit(await read_body(request))
    except BodyTooLargeError:
        return error("el circuito es demasiado grande", 413)
    except InvalidCircuitError as reason:
        return error(str(reason), 422)
    presentation = present(review_circuit(circuit, load_catalog()), level)
    return JSONResponse(PresentationOutput.from_presentation(presentation).model_dump(mode="json"))


def session_routes(panel: SessionPanel) -> list[Route]:
    from hardwareguard.web.session import SessionError

    async def frame(request: Request) -> Response:
        try:
            return Response(await run_in_threadpool(panel.frame), media_type="image/jpeg")
        except SessionError as reason:
            return error(str(reason), 409)

    async def estimate(request: Request) -> Response:
        try:
            return JSONResponse(panel.estimate())
        except SettingsError as reason:
            return error(str(reason), 409)

    async def action(request: Request) -> Response:
        name = request.path_params["action"]
        if name not in panel.actions:
            return error("acción desconocida", 404)
        try:
            # El OCR tarda: en otro hilo no bloquea el resto de la página.
            body = await read_body(
                request, _MAX_PHOTO_BYTES if name == "start" else MAX_INPUT_BYTES
            )
            return JSONResponse(await run_in_threadpool(panel.handle, name, body))
        except BodyTooLargeError:
            return error("la petición es demasiado grande", 413)
        except SessionError as reason:
            return error(str(reason), 422)

    return [
        Route("/api/session/frame", frame),
        Route("/api/session/estimate", estimate),
        Route("/api/session/{action}", action, methods=["POST"]),
    ]


def settings_routes(panel: SettingsPanel) -> list[Route]:
    async def read(request: Request) -> Response:
        try:
            return JSONResponse(panel.read())
        except SettingsError as reason:
            return error(str(reason), 409)

    async def action(request: Request) -> Response:
        name = request.path_params["action"]
        if name not in panel.actions:
            return error("acción desconocida", 404)
        try:
            body = await read_body(request)
            return JSONResponse(await run_in_threadpool(panel.handle, name, body))
        except BodyTooLargeError:
            return error("la petición es demasiado grande", 413)
        except SettingsError as reason:
            return error(str(reason), 422)

    return [
        Route("/api/settings", read),
        Route("/api/settings/{action}", action, methods=["POST"]),
    ]


def create_app(
    access: Access, panel: SessionPanel | None = None, settings: SettingsPanel | None = None
) -> ASGIApp:
    """Sin ``panel`` no hay sesión de cámara, pero la revisión manual funciona."""
    app = Starlette(
        routes=[
            Route("/", index),
            Route("/api/catalog", catalog),
            Route("/api/examples", examples),
            Route("/api/review", review, methods=["POST"]),
            *(session_routes(panel) if panel else []),
            *(settings_routes(settings) if settings else []),
            Mount("/static", StaticFiles(directory=_STATIC)),
        ]
    )
    return LocalOnlyMiddleware(app, access)


def _warn_reused_link(url: str) -> None:
    print("Alguien repitió el enlace de apertura. Por seguridad se cerraron las sesiones.")
    print(f"Abre este otro: {url}", flush=True)


def serve(port: int, open_browser: bool = False) -> None:
    from hardwareguard.web.settings import SettingsPanel

    access = Access(port, _warn_reused_link)
    print(f"Abre este enlace: {access.url}")
    print("No lo compartas: da acceso a tu cámara y a tus ajustes. Ctrl+C para salir.", flush=True)
    store = SettingsStore()
    if open_browser:
        timer = threading.Timer(1, webbrowser.open, [access.launch_url])
        timer.daemon = True
        timer.start()
    with tempfile.TemporaryDirectory(prefix="hardwareguard-") as folder:
        try:
            from hardwareguard.web.session import SessionPanel

            panel = SessionPanel(Path(folder), store)
        except ModuleNotFoundError as missing:
            print(f"Sin sesión de cámara: falta {missing.name} (uv sync --all-extras)")
            panel = None
        try:
            app = create_app(access, panel, SettingsPanel(store))
            uvicorn.run(app, host=HOST, port=port, log_level="warning")
        finally:
            if panel is not None:
                panel.close()
