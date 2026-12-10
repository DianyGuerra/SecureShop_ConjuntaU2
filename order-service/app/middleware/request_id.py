from contextvars import ContextVar
from re import compile
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send


request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
valid_request_id = compile(r"[A-Za-z0-9._-]{1,64}")


class RequestIdMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        values = Headers(scope=scope).getlist("x-request-id")
        correlation_id = (
            values[0] if len(values) == 1 and valid_request_id.fullmatch(values[0]) else str(uuid4())
        )
        token = request_id.set(correlation_id)

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["X-Request-Id"] = correlation_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            request_id.reset(token)
