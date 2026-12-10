from asyncio import Event, create_task
from unittest import IsolatedAsyncioTestCase

from app.middleware.request_limits import RequestLimits


class RequestLimitsTest(IsolatedAsyncioTestCase):
    async def test_deadline_and_concurrency_leave_room_for_the_next_request(self):
        started = Event()
        pending = Event()
        statuses = []

        async def app(scope, receive, send):
            self.assertEqual((await receive())["body"], b"{}")
            await send({"type": "http.response.start", "status": 204, "headers": []})

        async def wait_for_body():
            started.set()
            await pending.wait()

        async def complete_body():
            return {"type": "http.request", "body": b"{}", "more_body": False}

        async def send(event):
            if event["type"] == "http.response.start":
                statuses.append(event["status"])

        middleware = RequestLimits(app, max_bytes=32, body_timeout=0.1, body_concurrency=1)
        scope = {"type": "http", "method": "PATCH"}
        waiting = create_task(middleware(scope, wait_for_body, send))
        await started.wait()
        await middleware(scope, complete_body, send)
        await waiting
        await middleware(scope, complete_body, send)
        self.assertEqual(statuses, [429, 408, 204])
