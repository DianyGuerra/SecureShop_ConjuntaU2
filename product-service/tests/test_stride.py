"""Unit coverage of inventory authentication, replay and catalogue authorization."""
import os
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import MagicMock, patch
from uuid import uuid4

for key, value in {'DB_HOST': 'localhost', 'DB_PORT': '5432', 'DB_NAME': 'unit',
                   'DB_USER': 'unit', 'DB_PASSWORD': 'unused', 'ENABLE_SEED': 'false'}.items():
    os.environ.setdefault(key, value)

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from app import inventory
from app.models.category import Category
from app.models.product_category import ProductCategory
from app.schemas.auth import AuthenticatedUser
from app.security.dependencies import require_roles
from app.security.roles import PRODUCT_WRITE_ROLES, ADMIN_ONLY


class StrideInventoryTest(TestCase):
    def test_S2_exige_una_clave_interna_valida(self):
        """S2 — Suplantación del servicio de Órdenes
        Qué verifica: las operaciones internas exigen la clave del servicio autorizado.
        Entrada: claves ausentes, incorrectas y correcta.
        Resultado esperado: HTTP 403 para claves inválidas y acceso con la clave válida.
        """
        with patch.object(inventory.settings, 'ORDER_SERVICE_KEY', 'a' * 40):
            for key in ('', 'wrong', 'b' * 40):
                with self.subTest(key=key), self.assertRaises(HTTPException) as error:
                    inventory.require_order_service(key)
                self.assertEqual(error.exception.status_code, 403)
            inventory.require_order_service('a' * 40)

    def test_T3_evita_descontar_dos_veces_la_misma_asignacion(self):
        """T3 — Manipulación del inventario por reintentos
        Qué verifica: repetir una asignación no vuelve a descontar stock.
        Entrada: asignación inicial, duplicado simulado y reintento con cantidad distinta.
        Resultado esperado: stock de 5 a 3 una sola vez; HTTP 409 si cambia el detalle.
        """
        db = MagicMock()
        order_id, product_id = uuid4(), uuid4()
        product = SimpleNamespace(id=product_id, stock=5)
        db.scalars.return_value = [product]
        payload = inventory.StockRequest(items=[{'productId': product_id, 'quantity': 2}])
        self.assertEqual(inventory.allocate(order_id, payload, db).status_code, 204)
        self.assertEqual(product.stock, 3)
        locked = db.scalars.call_args.args[0]
        self.assertIn('FOR UPDATE', str(locked))
        # The database rejects the already-used allocation key before stock is read.
        db.flush.side_effect = IntegrityError('duplicate', {}, Exception('unique order_id'))
        db.get.return_value = SimpleNamespace(items={str(product_id): 2})
        db.scalars.reset_mock()
        self.assertEqual(inventory.allocate(order_id, payload, db).status_code, 204)
        db.scalars.assert_not_called()
        self.assertEqual(product.stock, 3)
        changed = inventory.StockRequest(items=[{'productId': product_id, 'quantity': 1}])
        with self.assertRaises(HTTPException) as error:
            inventory.allocate(order_id, changed, db)
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(product.stock, 3)


class StrideAuthorizationTest(IsolatedAsyncioTestCase):
    async def test_E2_impide_al_cliente_modificar_el_catalogo(self):
        """E2 — Elevación de privilegios sobre el catálogo
        Qué verifica: las guardas distinguen lectura, escritura y administración.
        Entrada: cuentas CLIENTE, OPERADOR y ADMIN.
        Resultado esperado: CLIENTE no escribe; OPERADOR escribe sin eliminar; ADMIN administra.
        """
        def user(role):
            return AuthenticatedUser(userId=uuid4(), username='unit', email='unit@example.test', roles=[role])
        for allowed in (PRODUCT_WRITE_ROLES, ADMIN_ONLY):
            guard = require_roles(*allowed)
            with self.assertRaises(HTTPException) as error:
                await guard(user('CLIENTE'))
            self.assertEqual(error.exception.status_code, 403)
            self.assertEqual((await guard(user('ADMIN'))).roles, ['ADMIN'])
        await require_roles(*PRODUCT_WRITE_ROLES)(user('OPERADOR'))
        with self.assertRaises(HTTPException):
            await require_roles(*ADMIN_ONLY)(user('OPERADOR'))
