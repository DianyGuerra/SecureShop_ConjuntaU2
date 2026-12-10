from asyncio import Semaphore, timeout
from time import monotonic

from fastapi.responses import JSONResponse


class RequestLimits:
    def __init__(self, app, limit: int, body_timeout: float, body_concurrency: int):
        self.app = app
        self.limit = limit
        self.window = 0
        self.counts: dict[str, int] = {}
        self.body_timeout = body_timeout
        self.body_slots = Semaphore(body_concurrency)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return

        window = int(monotonic() // 60)
        if window != self.window:
            self.window = window
            self.counts.clear()
        ip = (scope.get("client") or ("unknown",))[0]
        count = self.counts.get(ip, 0)
        if count >= self.limit or (ip not in self.counts and len(self.counts) >= 4096):
            response = JSONResponse(
                {"detail": "Demasiadas solicitudes"}, 429,
                headers={"Retry-After": str(max(1, 60 - int(monotonic()) % 60))},
            )
            await response(scope, receive, send)
            return
        self.counts[ip] = count + 1

        if scope["method"] not in ("POST", "PUT", "PATCH", "DELETE"):
            await self.app(scope, receive, send)
            return

        if self.body_slots.locked():
            await JSONResponse({"detail": "Demasiadas solicitudes simultáneas"}, 429)(scope, receive, send)
            return

        chunks = bytearray()
        async with self.body_slots:
            try:
                async with timeout(self.body_timeout):
                    while True:
                        event = await receive()
                        if event["type"] == "http.disconnect":
                            return
                        chunk = event.get("body", b"")
                        if len(chunks) + len(chunk) > 16384:
                            await JSONResponse({"detail": "Solicitud demasiado grande"}, 413)(scope, receive, send)
                            return
                        chunks.extend(chunk)
                        if not event.get("more_body", False):
                            break
            except TimeoutError:
                await JSONResponse(
                    {"detail": "Tiempo de recepción agotado"}, 408, headers={"Connection": "close"}
                )(scope, receive, send)
                return

        delivered = False

        async def read_body():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": bytes(chunks), "more_body": False}
            return await receive()

        await self.app(scope, read_body, send)
