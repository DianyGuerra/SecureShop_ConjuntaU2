from asyncio import Semaphore, timeout

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class RequestLimits:
    def __init__(self, app: ASGIApp, max_bytes: int, body_timeout: float, body_concurrency: int):
        self.app = app
        self.max_bytes = max_bytes
        self.body_timeout = body_timeout
        self.body_slots = Semaphore(body_concurrency)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH", "DELETE"}:
            await self.app(scope, receive, send)
            return

        if self.body_slots.locked():
            await JSONResponse(
                {"detail": "Demasiadas recepciones simultáneas"}, 429, headers={"Connection": "close"},
            )(scope, receive, send)
            return

        body = bytearray()
        async with self.body_slots:
            try:
                async with timeout(self.body_timeout):
                    while True:
                        message = await receive()
                        if message["type"] == "http.disconnect":
                            return
                        chunk = message.get("body", b"")
                        if len(body) + len(chunk) > self.max_bytes:
                            response = JSONResponse(
                                {"detail": "Solicitud demasiado grande"}, 413, headers={"Connection": "close"},
                            )
                            break
                        body.extend(chunk)
                        if not message.get("more_body", False):
                            response = None
                            break
            except TimeoutError:
                response = JSONResponse(
                    {"detail": "Tiempo de recepción agotado"}, 408, headers={"Connection": "close"},
                )

        if response is not None:
            await response(scope, receive, send)
            return

        delivered = False

        async def receive_body() -> Message:
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, receive_body, send)
