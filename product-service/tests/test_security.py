"""Unit tests: HTTPX MockTransport only replaces the remote User Service.

The real FastAPI dependencies, routes, schemas and CRUD run against disposable
SQLite; these tests do not establish PostgreSQL or NestJS integration.
"""
from contextlib import asynccontextmanager
from uuid import uuid4
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.db.base_class import Base
from app.main import app, lifespan
from app.core.config import settings


@pytest.fixture
def harness():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    state = {'roles': ['ADMIN'], 'status': 200, 'calls': 0, 'body': None,
             'error': None, 'requests': []}

    def upstream(request):
        state['calls'] += 1
        state['requests'].append(request)
        if state['error']:
            raise state['error']('simulated upstream failure', request=request)
        body = state['body'] if state['body'] is not None else {
            'userId': str(uuid4()), 'username': 'unit-user',
            'email': 'unit@example.com', 'roles': state['roles'],
        }
        if isinstance(body, bytes):
            return httpx.Response(state['status'], content=body)
        return httpx.Response(state['status'], json=body)

    @asynccontextmanager
    async def test_lifespan(application):
        async with httpx.AsyncClient(base_url='https://users.test',
                transport=httpx.MockTransport(upstream)) as remote:
            application.state.user_service_client = remote
            yield

    def database():
        with Session(engine) as session:
            yield session

    old_lifespan = app.router.lifespan_context
    app.router.lifespan_context = test_lifespan
    app.dependency_overrides[get_db] = database
    try:
        with TestClient(app, client=('192.0.2.10', 50000)) as client:
            yield client, state
    finally:
        app.dependency_overrides.clear()
        app.router.lifespan_context = old_lifespan
        engine.dispose()


def auth():
    return {'Authorization': 'Bearer opaque-test-token'}


@pytest.mark.parametrize('role', ['ADMIN', 'OPERADOR', 'CLIENTE'])
@pytest.mark.parametrize('resource', ['products', 'categories', 'product-categories'])
def test_reads(harness, role, resource):
    client, state = harness
    state['roles'] = [role]
    assert client.get(f'/api/v1/{resource}/', headers=auth()).status_code == 200


def test_full_crud_and_rbac_matrix(harness):
    client, state = harness
    product = {'sku': 'UNIT-01', 'nombre': 'Producto prueba', 'precio_venta': 12.5,
               'stock': 10, 'stock_minimo': 1}
    category = {'codigo': 'UNIT-CAT', 'nombre': 'Categoria prueba'}

    def call(method, path, expected, payload=None):
        response = client.request(method, '/api/v1/' + path, headers=auth(), json=payload)
        assert response.status_code == expected, response.text
        return response.json() if response.content else None

    for role in ['CLIENTE', 'OPERADOR']:
        state['roles'] = [role]
        call('POST', 'categories/', 403, category)
    state['roles'] = ['ADMIN']
    cat = call('POST', 'categories/', 201, category)
    call('POST', 'categories/', 409, category)
    state['roles'] = ['CLIENTE']
    call('POST', 'products/', 403, product)
    created = []
    for index, role in enumerate(['ADMIN', 'OPERADOR']):
        state['roles'] = [role]
        p = call('POST', 'products/', 201, {**product, 'sku': f'UNIT-{index}'})
        created.append(p)
        call('POST', 'products/', 409, {**product, 'sku': f'UNIT-{index}'})
    pid, cid = created[0]['id'], cat['id']
    for role in ['ADMIN', 'OPERADOR', 'CLIENTE']:
        state['roles'] = [role]
        write = 403 if role == 'CLIENTE' else 200
        call('GET', f'products/{pid}', 200)
        call('PATCH', f'products/{pid}', write, {'nombre': 'Producto actualizado'})
        call('GET', f'categories/{cid}', 200)
        call('PATCH', f'categories/{cid}', 200 if role == 'ADMIN' else 403,
             {'nombre': 'Categoria actualizada'})
        payload = {'product_id': pid, 'category_id': cid}
        if role == 'CLIENTE':
            call('POST', 'product-categories/', 403, payload)
        else:
            rel = call('POST', 'product-categories/', 201, payload)
            rid = rel['id']
            call('POST', 'product-categories/', 409, payload)
            for reader in ['ADMIN', 'OPERADOR', 'CLIENTE']:
                state['roles'] = [reader]
                for path in [f'product-categories/{rid}',
                             f'product-categories/by-product/{pid}',
                             f'product-categories/by-category/{cid}']:
                    call('GET', path, 200)
                call('PATCH', f'product-categories/{rid}',
                     403 if reader == 'CLIENTE' else 200, {'estado': False})
            state['roles'] = ['CLIENTE']
            call('DELETE', f'product-categories/{rid}', 403)
            state['roles'] = [role]
            call('DELETE', f'product-categories/{rid}', 204)
    for role in ['OPERADOR', 'CLIENTE']:
        state['roles'] = [role]
        call('DELETE', f'products/{pid}', 403)
        call('DELETE', f'categories/{cid}', 403)
    state['roles'] = ['ADMIN']
    for p in created:
        call('DELETE', f"products/{p['id']}", 200)
        call('GET', f"products/{p['id']}", 404)
    call('DELETE', f'categories/{cid}', 200)
    call('GET', f'categories/{cid}', 404)


@pytest.mark.parametrize('header', [None, 'Basic secret', 'Bearer', ''])
def test_missing_or_wrong_scheme(harness, header):
    client, state = harness
    headers = {} if header is None else {'Authorization': header}
    response = client.get('/api/v1/products/', headers=headers)
    assert response.status_code == 401
    assert response.headers['www-authenticate'] == 'Bearer'
    assert state['calls'] == 0


@pytest.mark.parametrize('upstream,expected', [
    (401, 401), (403, 502), (429, 429), (500, 503), (503, 503),
    (302, 502), (404, 502), (204, 502),
])
def test_upstream_status(harness, upstream, expected):
    client, state = harness
    state['status'] = upstream
    response = client.get('/api/v1/products/', headers=auth())
    assert response.status_code == expected
    if expected == 401:
        assert response.headers['www-authenticate'] == 'Bearer'


@pytest.mark.parametrize('body', [b'not-json', [], {},
    {'userId': 'bad', 'username': 'u', 'email': 'e', 'roles': ['ADMIN']},
    {'userId': str(uuid4()), 'username': 'u', 'email': 'e'},
    {'userId': str(uuid4()), 'username': 'u', 'email': 'e', 'roles': 'ADMIN'},
    {'userId': str(uuid4()), 'username': '', 'email': 'e', 'roles': ['ADMIN']},
    {'userId': str(uuid4()), 'username': 'u', 'email': 'e', 'roles': [1]},
])
def test_invalid_contract(harness, body):
    client, state = harness
    state['body'] = body
    assert client.get('/api/v1/products/', headers=auth()).status_code == 502


@pytest.mark.parametrize('error,expected', [
    (httpx.ConnectError, 503), (httpx.ConnectTimeout, 503),
    (httpx.ReadTimeout, 503), (httpx.PoolTimeout, 503),
    (httpx.RemoteProtocolError, 502),
])
def test_transport_errors(harness, error, expected):
    client, state = harness
    state['error'] = error
    assert client.get('/api/v1/products/', headers=auth()).status_code == expected


def test_roles_are_revalidated_and_client_claims_ignored(harness):
    client, state = harness
    path = f'/api/v1/products/{uuid4()}'
    state['roles'] = ['CLIENTE', ' operador ', 'OPERADOR']
    assert client.patch(path, headers=auth(), json={}).status_code == 404
    state['roles'] = ['CLIENTE']
    spoofed = {**auth(), 'X-Roles': 'ADMIN'}
    assert client.patch(path, headers=spoofed, json={'roles': ['ADMIN']}).status_code == 403
    state['roles'] = []
    assert client.get('/api/v1/products/', headers=auth()).status_code == 403
    state['status'] = 401  # Remote logout / deactivation is immediately honored.
    assert client.get('/api/v1/products/', headers=auth()).status_code == 401
    assert state['calls'] == 4


def test_health_and_openapi(harness):
    client, state = harness
    state['error'] = httpx.ConnectError
    assert client.get('/health').json()['status'] == 'ok'
    schema = client.get('/openapi.json').json()
    assert schema['components']['securitySchemes']['BearerAuth']['scheme'] == 'bearer'
    for path, operations in schema['paths'].items():
        for operation in operations.values():
            if path.startswith('/api/v1/'):
                assert operation['security'] == [{'BearerAuth': []}]
            elif path == '/health':
                assert not operation.get('security')
    assert state['calls'] == 0


@pytest.mark.parametrize('request_id,forwarded', [
    ('demo-123', True), ('x' * 65, False), ('contains spaces', False),
])
def test_upstream_request_contract(harness, request_id, forwarded):
    client, state = harness
    client.get('/api/v1/products/', headers={**auth(), 'X-Request-Id': request_id})
    request = state['requests'][0]
    assert request.url.path == '/api/v1/auth/me'
    assert request.method == 'GET'
    assert request.headers['Authorization'] == auth()['Authorization']
    assert ('X-Request-Id' in request.headers) == forwarded


def test_identity_relay_uses_only_the_connection_peer(harness):
    client, state = harness
    headers = {**auth(), 'X-Products-Client-IP': '192.0.2.20', 'X-Products-Identity-Key': 'unexpected'}
    with patch.object(settings, 'PRODUCTS_IDENTITY_KEY', SecretStr('p' * 40)):
        assert client.get('/api/v1/products/', headers=headers).status_code == 200
    request = state['requests'][0]
    assert request.headers['X-Products-Client-IP'] == '192.0.2.10'
    assert request.headers['X-Products-Identity-Key'] == 'p' * 40


def test_oversized_body_rejected_before_authentication(harness):
    client, state = harness
    path = f'/api/v1/products/{uuid4()}'
    result = client.patch(path, headers=auth(), content=b' ' * (settings.REQUEST_BODY_MAX_BYTES + 1))
    assert result.status_code == 413
    assert state['calls'] == 0


def test_real_lifespan_reuses_and_closes_client():
    # Only DB initialization is replaced: production lifespan and AsyncClient run.
    with patch('app.main.init_db'), patch('app.main.seed_database'), \
            patch.object(settings, 'ENABLE_SEED', False):
        with TestClient(app):
            client = app.state.user_service_client
            assert not client.is_closed
            assert app.state.user_service_client is client
            assert client.timeout.read == settings.USER_SERVICE_TIMEOUT_SECONDS
            assert not client.follow_redirects
            assert not client.trust_env
        assert client.is_closed
