from asyncio import Event, create_task
from unittest import IsolatedAsyncioTestCase, TestCase, main
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.main import create_app
from app.middleware.request_limits import RequestLimits


class OrdersTest(TestCase):
    def setUp(self):
        self.ids = {role: str(uuid4()) for role in ("buyer", "reviewer", "mixed")}
        self.product = str(uuid4())
        self.allocations = set()
        self.allocation_calls = 0
        self.fail_after_allocation = False
        self.users_unavailable = False
        self.identity_request = None
        self.product_request = None

    def users(self, request):
        self.identity_request = request
        if self.users_unavailable:
            raise httpx.ConnectError("dependency unavailable", request=request)
        if request.url.path.endswith("/auth/login"):
            return httpx.Response(200, json={"accessToken": "buyer"})
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        roles = {"buyer": ["CLIENTE"], "reviewer": ["RECAUDADOR"], "mixed": ["CLIENTE", "ADMIN"]}
        if token not in roles:
            return httpx.Response(401)
        return httpx.Response(200, json={"userId": self.ids[token], "username": token,
                                        "email": f"{token}@example.test", "roles": roles[token]})

    def products(self, request):
        self.product_request = request
        self.assertEqual(request.headers["x-order-service-key"], "d" * 40)
        if request.url.path.endswith("/quote"):
            return httpx.Response(200, json=[{"productId": self.product, "sku": "TEST",
                                              "name": "Producto", "unitPrice": "10.25", "stock": 5}])
        if request.url.path.endswith("/allocation"):
            self.allocation_calls += 1
            self.allocations.add(request.url.path)
            if self.fail_after_allocation and self.allocation_calls == 1:
                raise httpx.ReadTimeout("lost response after commit", request=request)
            return httpx.Response(204)
        raise AssertionError("Unexpected Products call")

    def client(self, request_limit=120, **settings):
        config = Settings(order_service_key="d" * 40, db_password="test-only", company_name="SecureShop",
                          company_tax_id="TEST", company_address="Quito", request_limit=request_limit, **settings)
        engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
        return TestClient(create_app(config, engine=engine, users_transport=httpx.MockTransport(self.users),
                                     products_transport=httpx.MockTransport(self.products)),
                          client=("192.0.2.10", 50000))

    @staticmethod
    def headers(role):
        return {"Authorization": f"Bearer {role}"}

    def create_order(self, client):
        headers = self.headers("buyer")
        self.assertEqual(client.put("/api/v1/customers/me", headers=headers,
                                    json={"name": "Cliente prueba", "address": "Quito"}).status_code, 200)
        response = client.post("/api/v1/orders", headers=headers,
                               json={"items": [{"productId": self.product, "quantity": 2}]})
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["total"], "20.50")
        return f"/api/v1/orders/{response.json()['id']}"

    def test_mixed_admin_cannot_buy_and_users_failure_stops_order(self):
        with self.client() as client:
            payload = {"items": [{"productId": self.product, "quantity": 2}]}
            self.assertEqual(client.post("/api/v1/orders", headers=self.headers("mixed"), json=payload).status_code, 403)
            self.users_unavailable = True
            self.assertEqual(client.post("/api/v1/orders", headers=self.headers("buyer"), json=payload).status_code, 503)
            self.users_unavailable = False
            self.assertEqual(client.get("/api/v1/orders", headers=self.headers("buyer")).json(), [])

    def test_lost_allocation_response_recovers_on_retry(self):
        self.fail_after_allocation = True
        with self.client() as client:
            order = self.create_order(client)
            reviewer = self.headers("reviewer")
            self.assertEqual(client.post(f"{order}/approve", headers=reviewer).status_code, 503)
            self.assertEqual(client.get(order, headers=reviewer).json()["status"], "APPROVING")
            self.assertEqual(client.post(f"{order}/reject", headers=reviewer, json={"reason": "Prueba"}).status_code, 409)
            self.assertEqual(client.post(f"{order}/approve", headers=reviewer).json()["status"], "APPROVED")
            self.assertEqual(self.allocation_calls, 2)
            self.assertEqual(len(self.allocations), 1)

    def test_request_limits_and_validation_do_not_echo_secrets(self):
        with self.client(request_limit=2) as client:
            response = client.post("/api/v1/session", json={"password": "secret-not-for-response"})
            self.assertEqual(response.status_code, 422)
            self.assertNotIn("secret-not-for-response", response.text)
            self.assertEqual(client.post("/api/v1/session", content=b" " * 20000).status_code, 413)
            self.assertEqual(client.get("/api/v1/session").status_code, 429)
            self.assertEqual(client.get("/health").status_code, 200)

    def test_reviewer_reads_only_open_orders_and_required_fields(self):
        with self.client() as client:
            path = self.create_order(client)
            reviewer = self.headers("reviewer")
            buyer = self.headers("buyer")
            pending = client.get(path, headers=reviewer)
            self.assertEqual(pending.status_code, 200)
            self.assertEqual(set(pending.json()), {"id", "status", "created_at", "currency", "total", "items"})
            self.assertEqual(client.get("/api/v1/orders", headers=reviewer).json(), [pending.json()])
            self.assertEqual(client.get(f"{path}/events", headers=reviewer).status_code, 200)

            approved = client.post(f"{path}/approve", headers=reviewer)
            self.assertEqual(approved.status_code, 200)
            self.assertEqual(set(approved.json()), set(pending.json()))
            self.assertEqual(client.get(path, headers=reviewer).status_code, 404)
            self.assertEqual(client.get(f"{path}/events", headers=reviewer).status_code, 404)
            self.assertEqual(client.get("/api/v1/orders", headers=reviewer).json(), [])
            self.assertEqual(client.get(path, headers=buyer).json()["customer_address"], "Quito")
            self.assertEqual(client.get(f"{path}/events", headers=buyer).status_code, 200)
            self.assertEqual(client.post(f"{path}/approve", headers=reviewer).json(), approved.json())

    def test_create_replays_same_idempotency_key_and_rejects_changed_lines(self):
        with self.client() as client:
            headers = {**self.headers("buyer"), "Idempotency-Key": str(uuid4())}
            profile = {"name": "Cliente prueba", "address": "Quito"}
            self.assertEqual(client.put("/api/v1/customers/me", headers=headers, json=profile).status_code, 200)
            payload = {"items": [{"productId": self.product, "quantity": 2}]}
            first = client.post("/api/v1/orders", headers=headers, json=payload)
            replay = client.post("/api/v1/orders", headers=headers, json=payload)
            self.assertEqual(first.status_code, 201)
            self.assertEqual(replay.status_code, 201)
            self.assertEqual(first.json()["id"], replay.json()["id"])

            changed = {"items": [{"productId": self.product, "quantity": 1}]}
            self.assertEqual(client.post("/api/v1/orders", headers=headers, json=changed).status_code, 409)
            self.assertEqual(len(client.get("/api/v1/orders", headers=headers).json()), 1)
            events = client.get(f"/api/v1/orders/{first.json()['id']}/events", headers=headers).json()
            self.assertEqual([event["action"] for event in events], ["CREATED"])

    def test_root_opens_swagger_and_api_contract_is_available(self):
        with self.client() as client:
            root = client.get("/", follow_redirects=False)
            self.assertEqual(root.status_code, 307)
            self.assertEqual(root.headers["location"], "/docs")
            self.assertEqual(client.get("/docs").status_code, 200)
            schema = client.get("/openapi.json").json()
            self.assertIn("post", schema["paths"]["/api/v1/orders"])
            self.assertIn("post", schema["paths"]["/api/v1/admin/users"])

    def test_identity_integration_uses_only_the_connection_peer(self):
        with self.client(orders_identity_key="i" * 40, user_service_url="https://users:3001") as client:
            headers = {**self.headers("buyer"), "X-Orders-Client-IP": "192.0.2.20",
                       "X-Orders-Identity-Key": "unexpected"}
            self.assertEqual(client.get("/api/v1/session", headers=headers).status_code, 200)
            self.assertEqual(self.identity_request.headers["x-orders-client-ip"], "192.0.2.10")
            self.assertEqual(self.identity_request.headers["x-orders-identity-key"], "i" * 40)
            self.assertEqual(self.identity_request.url.scheme, "https")
            response = client.post("/api/v1/session", headers=headers,
                                   json={"identifier": "buyer", "password": "test-password"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(self.identity_request.url.path, "/api/v1/auth/login")
            self.assertEqual(self.identity_request.headers["x-orders-client-ip"], "192.0.2.10")
            self.assertEqual(self.identity_request.headers["x-orders-identity-key"], "i" * 40)

    def test_request_id_reaches_dependencies_and_order_events(self):
        with self.client() as client:
            buyer = self.headers("buyer")
            profile = {"name": "Cliente prueba", "address": "Quito"}
            self.assertEqual(client.put("/api/v1/customers/me", headers=buyer, json=profile).status_code, 200)
            payload = {"items": [{"productId": self.product, "quantity": 2}]}
            response = client.post("/api/v1/orders", headers={**buyer, "X-Request-Id": "demo.create"}, json=payload)
            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.headers["x-request-id"], "demo.create")
            self.assertEqual(self.identity_request.headers["x-request-id"], "demo.create")
            self.assertEqual(self.product_request.headers["x-request-id"], "demo.create")

            path = f"/api/v1/orders/{response.json()['id']}"
            approved = client.post(f"{path}/approve", headers={**self.headers("reviewer"), "X-Request-Id": "demo.approve"})
            self.assertEqual(approved.status_code, 200)
            self.assertEqual(approved.headers["x-request-id"], "demo.approve")
            self.assertEqual(self.identity_request.headers["x-request-id"], "demo.approve")
            self.assertEqual(self.product_request.headers["x-request-id"], "demo.approve")

            history = client.get(f"{path}/events", headers=buyer)
            self.assertNotIn(history.headers["x-request-id"], {"demo.create", "demo.approve"})
            self.assertEqual(
                [(event["action"], event["request_id"]) for event in history.json()],
                [("CREATED", "demo.create"), ("APPROVAL_STARTED", "demo.approve"), ("APPROVED", "demo.approve")],
            )

    def test_request_id_replaces_invalid_and_ambiguous_values(self):
        with self.client() as client:
            for values in [[("X-Request-Id", "not valid")],
                           [("X-Request-Id", "a" * 65)],
                           [("X-Request-Id", "first"), ("X-Request-Id", "second")]]:
                response = client.get("/api/v1/session", headers=[("Authorization", "Bearer buyer"), *values])
                self.assertEqual(response.status_code, 200)
                received = response.headers["x-request-id"]
                self.assertRegex(received, r"^[a-f0-9-]{36}$")
                self.assertEqual(self.identity_request.headers["x-request-id"], received)


class BodyLimitsTest(IsolatedAsyncioTestCase):
    async def test_deadline_bounds_wait_and_releases_body_slot(self):
        started = Event()
        hold = Event()
        messages = []

        async def app(scope, receive, send):
            self.assertEqual((await receive())["body"], b"{}")
            await send({"type": "http.response.start", "status": 204, "headers": []})

        async def waiting_receive():
            started.set()
            await hold.wait()

        async def complete_receive():
            return {"type": "http.request", "body": b"{}", "more_body": False}

        async def send(message):
            if message["type"] == "http.response.start":
                messages.append(message["status"])

        scope = {"type": "http", "path": "/api/v1/orders", "method": "POST"}
        middleware = RequestLimits(app, limit=20, body_timeout=0.1, body_concurrency=1)
        waiting = create_task(middleware(scope, waiting_receive, send))
        await started.wait()
        await middleware(scope, complete_receive, send)
        await waiting
        await middleware(scope, complete_receive, send)
        self.assertEqual(messages, [429, 408, 204])


if __name__ == "__main__":
    main()
