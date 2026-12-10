"""Real integration only; no dependency overrides, stubs or mocks.

RUN_LIVE=1 and TEST_SEED_PASSWORD are explicit opt-ins. Temporarily removes and
restores amendoza's role and disables/restores mgomez. Logs out cvega. Creates
only uniquely prefixed test resources and deletes those through normal APIs.
"""
import os
from pathlib import Path
import subprocess
import time
from uuid import uuid4

import httpx
import pytest

pytestmark = pytest.mark.skipif(os.getenv('RUN_LIVE') != '1',
                               reason='Set RUN_LIVE=1 with both APIs and databases running')


def test_real_integration():
    users_url = os.getenv('TEST_USER_SERVICE_URL', 'http://127.0.0.1:3001')
    products_url = os.getenv('TEST_PRODUCT_SERVICE_URL', 'http://127.0.0.1:8000')
    with httpx.Client(base_url=users_url, timeout=5, trust_env=False) as users, \
            httpx.Client(base_url=products_url, timeout=5, trust_env=False) as products:
        # Preflight fails explicitly; unreachable infrastructure is never success.
        for client, path in [(users, '/api/v1/health'), (products, '/health')]:
            try:
                response = client.get(path)
            except httpx.RequestError:
                pytest.fail(f'Real API unavailable: {client.base_url}{path}', pytrace=False)
            assert response.status_code == 200
        password = os.getenv('TEST_SEED_PASSWORD')
        if not password:
            pytest.fail('TEST_SEED_PASSWORD is required; credentials are never logged', pytrace=False)
        identities = {}
        for role, username in [('ADMIN', 'jperez'), ('OPERADOR', 'amendoza'),
                               ('CLIENTE', 'mgomez'), ('MULTI', 'cvega')]:
            response = users.post('/api/v1/auth/login', json={
                'identifier': username, 'password': password})
            # Do not include login response bodies/tokens in assertion messages.
            assert response.status_code == 200, f'Login {role}: HTTP {response.status_code}'
            identities[role] = response.json()

        def headers(role):
            return {'Authorization': 'Bearer ' + identities[role]['accessToken']}

        def request(client, method, path, expected, role='ADMIN', payload=None):
            # Every protected product call also hits /auth/me from one IP.
            # Keep below NestJS's existing 100 requests/minute without disabling it.
            time.sleep(0.75)
            response = client.request(method, path, headers=headers(role), json=payload)
            assert response.status_code == expected, f'{method} {path}: HTTP {response.status_code}, expected {expected}'
            return response.json() if response.content else None

        prefix = 'JWT-' + uuid4().hex[:10]
        created_products, created_categories, created_relations = [], [], []
        try:
            for role in identities:
                me = request(users, 'GET', '/api/v1/auth/me', 200, role)
                expected = {'OPERADOR', 'CLIENTE'} if role == 'MULTI' else {role}
                assert expected <= set(me['roles'])
                for resource in ['products', 'categories', 'product-categories']:
                    request(products, 'GET', f'/api/v1/{resource}/', 200, role)
            category_data = {'codigo': prefix, 'nombre': 'Categoria JWT test'}
            for role in ['OPERADOR', 'CLIENTE']:
                request(products, 'POST', '/api/v1/categories/', 403, role, category_data)
            category = request(products, 'POST', '/api/v1/categories/', 201, payload=category_data)
            cid = category['id']
            created_categories.append(cid)
            product_data = {'sku': prefix, 'nombre': 'Producto JWT test',
                            'precio_venta': 25.5, 'stock': 5, 'stock_minimo': 1}
            request(products, 'POST', '/api/v1/products/', 403, 'CLIENTE', product_data)
            for role in ['ADMIN', 'OPERADOR', 'MULTI']:
                item = request(products, 'POST', '/api/v1/products/', 201, role,
                               {**product_data, 'sku': prefix + '-' + role})
                created_products.append(item['id'])
            pid = created_products[0]
            for role in identities:
                for resource, key in [('products', pid), ('categories', cid)]:
                    request(products, 'GET', f'/api/v1/{resource}/{key}', 200, role)
                request(products, 'PATCH', f'/api/v1/products/{pid}',
                        403 if role == 'CLIENTE' else 200, role, {'stock': 7})
                request(products, 'PATCH', f'/api/v1/categories/{cid}',
                        200 if role == 'ADMIN' else 403, role, {'nombre': 'Categoria editada'})
            relation_data = {'product_id': pid, 'category_id': cid}
            request(products, 'POST', '/api/v1/product-categories/', 403, 'CLIENTE', relation_data)
            for writer in ['ADMIN', 'OPERADOR', 'MULTI']:
                rel = request(products, 'POST', '/api/v1/product-categories/', 201, writer, relation_data)
                rid = rel['id']
                created_relations.append(rid)
                for role in identities:
                    for path in [f'/{rid}', f'/by-product/{pid}', f'/by-category/{cid}']:
                        request(products, 'GET', '/api/v1/product-categories' + path, 200, role)
                    request(products, 'PATCH', f'/api/v1/product-categories/{rid}',
                            403 if role == 'CLIENTE' else 200, role, {'estado': True})
                request(products, 'DELETE', f'/api/v1/product-categories/{rid}', 403, 'CLIENTE')
                request(products, 'DELETE', f'/api/v1/product-categories/{rid}', 204, writer)
                created_relations.remove(rid)
            for role in ['OPERADOR', 'CLIENTE', 'MULTI']:
                request(products, 'DELETE', f'/api/v1/products/{pid}', 403, role)
                request(products, 'DELETE', f'/api/v1/categories/{cid}', 403, role)
            assert products.get('/api/v1/products/').status_code == 401
            assert products.get('/api/v1/products/', headers={
                'Authorization': 'Bearer invalid-token'}).status_code == 401

            # Produce a correctly signed EXPIRED token inside NestJS only.
            nest = Path(__file__).resolve().parents[2] / 'ms-users-nestjs'
            signed = subprocess.run(['node', 'test/expired-token.mjs',
                identities['ADMIN']['user']['id']], cwd=nest, capture_output=True,
                text=True, timeout=15)
            assert signed.returncode == 0, 'Expired-token helper failed (output intentionally hidden)'
            assert products.get('/api/v1/products/', headers={
                'Authorization': 'Bearer ' + signed.stdout}).status_code == 401

            # Withdraw only the operator assignment, restore even on assertion failure.
            uid = identities['OPERADOR']['user']['id']
            assignments = request(users, 'GET', f'/api/v1/user-roles/user/{uid}', 200)
            assignment = next(x for x in assignments if x['estado'] and x['role']['rol'] == 'OPERADOR')
            role_id = assignment['roleId']
            request(users, 'DELETE', f'/api/v1/user-roles/{uid}/{role_id}', 204)
            try:
                me = request(users, 'GET', '/api/v1/auth/me', 200, 'OPERADOR')
                assert 'OPERADOR' not in me['roles']
                request(products, 'PATCH', f'/api/v1/products/{pid}', 403, 'OPERADOR', {'stock': 8})
            finally:
                request(users, 'POST', '/api/v1/user-roles', 201,
                        payload={'userId': uid, 'roleId': role_id})
            request(products, 'PATCH', f'/api/v1/products/{pid}', 200, 'OPERADOR', {'stock': 8})

            client_id = identities['CLIENTE']['user']['id']
            request(users, 'PATCH', f'/api/v1/users/{client_id}', 200, payload={'estado': False})
            try:
                request(users, 'GET', '/api/v1/auth/me', 401, 'CLIENTE')
                request(products, 'GET', '/api/v1/products/', 401, 'CLIENTE')
            finally:
                request(users, 'PATCH', f'/api/v1/users/{client_id}', 200, payload={'estado': True})
            request(users, 'POST', '/api/v1/auth/logout', 204, 'MULTI')
            request(users, 'GET', '/api/v1/auth/me', 401, 'MULTI')
            request(products, 'GET', '/api/v1/products/', 401, 'MULTI')
        finally:
            # Only this test's resources; preserves all pre-existing records.
            for rid in created_relations:
                request(products, 'DELETE', f'/api/v1/product-categories/{rid}', 204)
            for pid in created_products:
                request(products, 'DELETE', f'/api/v1/products/{pid}', 200)
                request(products, 'GET', f'/api/v1/products/{pid}', 404)
            for cid in created_categories:
                request(products, 'DELETE', f'/api/v1/categories/{cid}', 200)
                request(products, 'GET', f'/api/v1/categories/{cid}', 404)
