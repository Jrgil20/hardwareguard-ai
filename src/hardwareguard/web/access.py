"""Quién puede usar la web local. Escuchar en 127.0.0.1 no basta: ahí llega todo el equipo."""

from __future__ import annotations

import secrets
from collections.abc import Callable
from http.cookies import CookieError, SimpleCookie


def _new() -> str:
    return secrets.token_urlsafe(32)


def _same(given: str | None, expected: str | None) -> bool:
    if given is None or expected is None:
        return False
    return secrets.compare_digest(given.encode(), expected.encode())


class Access:
    """Códigos de un solo arranque. No se guardan en disco.

    El sistema muestra a otros usuarios la dirección con la que se abre un navegador. Por eso
    ese código (``launch``) vale una vez. Si alguien lo repite, no se sabe quién llegó primero:
    se cierran todas las sesiones y ``on_reset`` entrega un enlace nuevo.
    """

    def __init__(self, port: int, on_reset: Callable[[str], None] = lambda url: None) -> None:
        self.port = port
        # Las cookies no distinguen puertos: el nombre evita que dos servidores se pisen.
        self.cookie = f"hardwareguard-{port}"
        self._on_reset = on_reset
        self._launch: str | None = _new()
        self._launched = False
        self._link = _new()
        self._session = _new()

    @property
    def url(self) -> str:
        """Enlace para la terminal. Sirve hasta que se cierre el programa."""
        return self._address(self._link)

    @property
    def launch_url(self) -> str:
        """Enlace de un solo uso para abrir el navegador."""
        return self._address(self._launch or "")

    def allows(self, cookie_header: str) -> bool:
        try:
            cookie = SimpleCookie(cookie_header).get(self.cookie)
        except CookieError:
            return False
        return cookie is not None and _same(cookie.value, self._session)

    def exchange(self, code: str) -> str | None:
        """Cambia un código válido por la cabecera que crea la sesión."""
        if _same(code, self._launch):
            if self._launched:
                self._launch = None
                self._link = _new()
                self._session = _new()
                self._on_reset(self.url)
                return None
            self._launched = True
        elif not _same(code, self._link):
            return None
        return f"{self.cookie}={self._session}; HttpOnly; SameSite=Strict; Path=/"

    def _address(self, code: str) -> str:
        return f"http://127.0.0.1:{self.port}/?codigo={code}"
