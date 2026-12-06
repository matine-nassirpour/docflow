from __future__ import annotations

import logging
from time import perf_counter
from typing import TYPE_CHECKING
from uuid import uuid4

from starlette.datastructures import MutableHeaders

from backend.core.logging import request_id_context

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"


def get_route_template(scope: Scope) -> str:
    """Return a route template without exposing raw URL values."""
    route: object = scope.get("route")
    path: object = getattr(route, "path", None)

    return path if isinstance(path, str) else "unmatched"


class RequestMonitoringMiddleware:
    """Correlate HTTP requests and measure their execution duration."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        request_id = str(uuid4())
        token = request_id_context.set(request_id)

        scope.setdefault("state", {})["request_id"] = request_id

        started = perf_counter()
        status_code = 500
        response_started = False
        response_completed = False

        async def monitored_send(message: Message) -> None:
            nonlocal status_code
            nonlocal response_started
            nonlocal response_completed

            if message["type"] == "http.response.start":
                status_code = message["status"]

                headers = MutableHeaders(scope=message)
                headers[REQUEST_ID_HEADER] = request_id

                await send(message)
                response_started = True
                return

            await send(message)

            if message["type"] == "http.response.body" and not message.get(
                "more_body", False
            ):
                response_completed = True

        try:
            await self._app(scope, receive, monitored_send)

        finally:
            try:
                duration_ms = round(
                    (perf_counter() - started) * 1000,
                    3,
                )

                logger.info(
                    "HTTP request finished",
                    extra={
                        "request_id": request_id,
                        "method": scope["method"],
                        "route": get_route_template(scope),
                        "status_code": status_code,
                        "duration_ms": duration_ms,
                        "response_started": response_started,
                        "response_completed": response_completed,
                    },
                )

            finally:
                request_id_context.reset(token)
