# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Defence in depth for the "completely offline" rule.

HandMouse has no networking code. As an extra layer, this module makes every
network operation that goes through Python's `socket` module fail immediately
(connecting, binding, listening, name lookups) and records which module tried.
That covers all pure-Python code: this application, its dependencies' Python
parts, and anything loaded later.

HONEST LIMIT: native (C/C++) code inside a library can open a connection
without going through Python's `socket` module, and this guard cannot see it.
Only the operating system (a firewall rule written by the user, or traffic
monitoring) can prove that nothing is sent. See docs/SECURITY_AUDIT.md.

Local inter-process pipes (AF_UNIX sockets, Windows named pipes) are not network
and stay available.
"""

from __future__ import annotations

import logging
import socket
import sys
from typing import Any, Callable, Dict, List, NoReturn, Optional, Tuple

logger = logging.getLogger("handmouse.offline")


class NetworkBlocked(OSError):
    """Something tried to use the network."""


_attempts: List[Tuple[str, str]] = []  # (operation, calling module)
_uninstall: Optional[Callable[[], None]] = None


def blocked_attempts() -> Tuple[Tuple[str, str], ...]:
    """Every blocked operation so far, with the module that made the attempt."""
    return tuple(_attempts)


def reset_attempts() -> None:
    _attempts.clear()


def _caller_module() -> str:
    try:
        return str(sys._getframe(3).f_globals.get("__name__", "unknown"))
    except ValueError:
        return "unknown"


def _refuse(operation: str) -> NoReturn:
    module = _caller_module()
    _attempts.append((operation, module))
    logger.warning("Blocked network operation %s from module %s", operation, module)
    raise NetworkBlocked(f"{operation} blocked: HandMouse never uses the network")


def _is_local_pipe(sock: Any) -> bool:
    return hasattr(socket, "AF_UNIX") and getattr(sock, "family", None) == socket.AF_UNIX


def _method_guard(operation: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def make(original: Callable[..., Any]) -> Callable[..., Any]:
        def guarded(self: Any, *args: Any, **kwargs: Any) -> Any:
            if _is_local_pipe(self):
                return original(self, *args, **kwargs)
            _refuse(operation)

        return guarded

    return make


def _function_guard(operation: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def make(_original: Callable[..., Any]) -> Callable[..., Any]:
        def guarded(*_args: Any, **_kwargs: Any) -> Any:
            _refuse(operation)

        return guarded

    return make


def install() -> Callable[[], None]:
    """Block network use from now on. Returns a function that undoes it (used by tests)."""
    global _uninstall
    if _uninstall is not None:
        return _uninstall

    saved: Dict[Tuple[Any, str], Tuple[bool, Any]] = {}

    def patch(owner: Any, attribute: str, make: Callable[[Callable[..., Any]], Callable[..., Any]]) -> None:
        if not hasattr(owner, attribute):
            return
        saved[(owner, attribute)] = (attribute in vars(owner), getattr(owner, attribute))
        setattr(owner, attribute, make(getattr(owner, attribute)))

    for method in ("connect", "connect_ex", "bind", "listen", "sendto"):
        patch(socket.socket, method, _method_guard(f"socket.{method}"))
    for function in ("create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex",
                     "gethostbyaddr", "getnameinfo"):
        patch(socket, function, _function_guard(f"socket.{function}"))
    if sys.platform == "win32":  # there, socketpair() is a TCP connection to localhost
        patch(socket, "socketpair", _function_guard("socket.socketpair"))

    def uninstall() -> None:
        global _uninstall
        for (owner, attribute), (had_own, original) in saved.items():
            if had_own:
                setattr(owner, attribute, original)
            else:
                delattr(owner, attribute)
        _uninstall = None

    _uninstall = uninstall
    return uninstall
