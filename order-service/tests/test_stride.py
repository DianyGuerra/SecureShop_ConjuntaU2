"""Unit coverage of STRIDE controls; no HTTP server or database is started."""
import ssl
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import MagicMock, patch
from uuid import uuid4

import httpx
from fastapi import HTTPException
from pydantic import ValidationError

from app.clients.http import upstream
from app.core.config import Settings
from app.core.lifespan import service_lifespan
from app.crud import order as store
from app.db.init_db import init_db
from app.models.order import Order
from app.schemas.auth import Identity
from app.schemas.order import OrderInput, ReviewerOrderRead
from app.schemas.product import ProductQuote
from app.security.roles import require_customer, require_reviewer
from app.services import order_service as service
from app.middleware.request_limits import RequestLimits


def actor(*roles):
    return Identity(userId=uuid4(), email='unit@example.test', username='unit', roles=list(roles))


class StrideUnitTest(TestCase):
    def test_T1_rechaza_importes_manipulados_y_calcula_con_decimales(self):
        """T1 — Manipulación de precios y cantidades
        Qué verifica: el comprador no puede imponer precios ni totales.
        Entrada: precio o total ajeno al catálogo, cantidades inválidas y orden vacía.
        Resultado esperado: rechazo de entradas inválidas; 3 × USD 0,10 = USD 0,30.
        """
        product_id = uuid4()
        line = {'productId': product_id, 'quantity': 3}
        for invalid in ({'items': [{**line, 'price': 0}]},
                        {'items': [line], 'total': 0},
                        {'items': [{**line, 'quantity': 0}]},
                        {'items': [{**line, 'quantity': 1.5}]}, {'items': []}):
            with self.subTest(payload=invalid), self.assertRaises(ValidationError):
                OrderInput.model_validate(invalid)
        payload = OrderInput(items=[line])
        quote = ProductQuote(productId=product_id, name='Real', sku='SKU', unitPrice='0.10', stock=10)
        items = service.build_items(payload, [quote])
        self.assertEqual(items[0].unit_price, Decimal('0.10'))
        self.assertEqual(items[0].subtotal, Decimal('0.30'))

    def test_T2_consulta_con_uuid_parametrizados(self):
        """T2 — Inyección SQL mediante identificadores
        Qué verifica: los UUID se enlazan como parámetros separados del SQL.
        Entrada: identificadores de una orden y de su comprador.
        Resultado esperado: ambos filtros parametrizados, sin UUID interpolados en SQL.
        """
        db = MagicMock()
        order_id, buyer_id = uuid4(), uuid4()
        store.get_order(db, order_id, buyer_id)
        statement = db.scalar.call_args.args[0].compile()
        self.assertEqual(set(statement.params.values()), {order_id, buyer_id})
        self.assertNotIn(str(buyer_id), str(statement))
        self.assertNotIn(str(order_id), str(statement))
        self.assertIn('orders.user_id =', str(statement))
        self.assertIn('orders.id =', str(statement))

    def test_R1_registra_la_autoria_de_una_decision(self):
        """R1 — Repudio de una decisión sobre una orden
        Qué verifica: el rechazo deja constancia de quién actuó y qué cambió.
        Entrada: orden pendiente y recaudador que la rechaza.
        Resultado esperado: evento con actor, orden y transición; decisión con fecha.
        """
        db, reviewer = MagicMock(), actor('RECAUDADOR')
        order = Order(id=uuid4(), status='PENDING')
        with patch.object(store, 'lock_order', return_value=order):
            result = service.reject(db, reviewer, order.id, 'Prueba')
        event = db.add.call_args.args[0]
        self.assertEqual((event.order_id, event.actor_id, event.action),
                         (order.id, reviewer.userId, 'REJECTED'))
        self.assertEqual((event.previous_status, event.status), ('PENDING', 'REJECTED'))
        self.assertEqual(result.decision_by, reviewer.userId)
        self.assertIsNotNone(result.decision_at)
        db.commit.assert_called_once()

    def test_R2_limita_los_permisos_de_auditoria(self):
        """R2 — Alteración del historial de auditoría
        Qué verifica: el inicializador prepara una política de auditoría de solo inserción.
        Entrada: inicialización PostgreSQL con conexión sustituida.
        Resultado esperado: privilegios limitados y trigger contra cambios; PG-12 verifica su aplicación real.
        """
        # Unit provisioning contract only. Real enforcement is covered by PG-12.
        engine = MagicMock()
        connection = engine.begin.return_value.__enter__.return_value
        connection.dialect.name = 'postgresql'
        with patch('app.db.init_db.Base.metadata.create_all'):
            init_db(engine, 'unit-only-password')
        statements = [' '.join(call.args[0].split()) for call in connection.exec_driver_sql.call_args_list]
        grants = [sql for sql in statements if sql.startswith('GRANT ') and 'order_events' in sql
                  and ' ON SEQUENCE ' not in sql]
        self.assertEqual(grants, ['GRANT SELECT, INSERT ON order_items, order_events TO order_runtime'])
        self.assertTrue(any('REVOKE ALL ON customers, orders, order_items, order_events' in sql
                            for sql in statements))
        self.assertTrue(any('BEFORE UPDATE OR DELETE OR TRUNCATE ON order_events' in sql for sql in statements))
        self.assertTrue(any('NOSUPERUSER NOCREATEDB NOCREATEROLE' in sql for sql in statements))

    def test_R3_recupera_la_aprobacion_tras_perder_una_respuesta(self):
        """R3 — Pérdida de trazabilidad de una asignación de stock
        Qué verifica: una respuesta perdida conserva evidencia y permite reanudar.
        Entrada: fallo de inventario simulado, seguido de un reintento satisfactorio.
        Resultado esperado: APPROVING y evento inicial; mismo UUID y cantidades; cierre APPROVED.
        """
        db, reviewer = MagicMock(), actor('RECAUDADOR')
        product_id = uuid4()
        # Use a plain item for this service-level test; no ORM/database involved.
        order = SimpleNamespace(id=uuid4(), status='PENDING',
                                items=[SimpleNamespace(product_id=product_id, quantity=2)])
        with patch.object(store, 'lock_order', return_value=order), patch.object(
            service.product_service, 'allocate_stock', side_effect=[HTTPException(503), True]
        ) as allocate:
            with self.assertRaises(HTTPException) as error:
                service.approve(db, MagicMock(), reviewer, order.id)
            self.assertEqual(error.exception.status_code, 503)
            self.assertEqual(order.status, 'APPROVING')
            self.assertEqual(db.add.call_args.args[0].action, 'APPROVAL_STARTED')
            service.approve(db, MagicMock(), reviewer, order.id)
        self.assertEqual(order.status, 'APPROVED')
        self.assertEqual([c.args[1:] for c in allocate.call_args_list],
                         [(order.id, {product_id: 2})] * 2)
        self.assertEqual([c.args[0].action for c in db.add.call_args_list],
                         ['APPROVAL_STARTED', 'APPROVED'])

    def test_I1_oculta_ordenes_e_historiales_ajenos(self):
        """I1 — Divulgación de órdenes de otro comprador
        Qué verifica: detalle e historial se restringen al propietario autenticado.
        Entrada: consulta sin coincidencia para el comprador actual.
        Resultado esperado: filtros por comprador y orden; respuesta 404 sin datos ajenos.
        """
        db, buyer = MagicMock(), actor('CLIENTE')
        order_id = uuid4()
        db.scalar.return_value = None
        db.execute.return_value.all.return_value = []
        for operation in (service.get_order, service.get_events):
            with self.subTest(operation=operation.__name__), self.assertRaises(HTTPException) as error:
                operation(db, buyer, order_id)
            self.assertEqual(error.exception.status_code, 404)
        # Both queries constrain the order AND authenticated owner.
        for call in (db.scalar.call_args, db.execute.call_args):
            compiled = call.args[0].compile()
            self.assertIn(buyer.userId, compiled.params.values())
            self.assertIn(order_id, compiled.params.values())
            self.assertIn('orders.user_id =', str(compiled))

    def test_I2_restringe_la_bandeja_y_los_datos_del_recaudador(self):
        """I2 — Exposición innecesaria de datos al recaudador
        Qué verifica: la revisión incluye estados abiertos y omite datos personales.
        Entrada: consulta de bandeja y orden con nombre, correo y dirección privados.
        Resultado esperado: filtro PENDING/APPROVING; proyección sin datos de facturación.
        """
        query = store.visible_orders(None).compile()
        self.assertIn(['PENDING', 'APPROVING'], query.params.values())
        self.assertIn('orders.status IN', str(query))
        order = SimpleNamespace(id=uuid4(), status='PENDING', created_at=datetime.now(timezone.utc),
                                currency='USD', total=Decimal('1.00'), items=[],
                                customer_name='Private', customer_email='secret@example.test',
                                customer_address='Private address')
        projected = ReviewerOrderRead.model_validate(order).model_dump()
        self.assertEqual(set(projected), {'id', 'status', 'created_at', 'currency', 'total', 'items'})

    def test_D3_controla_fallos_de_dependencias_sin_revelar_detalles(self):
        """D3 — Indisponibilidad de un servicio dependiente
        Qué verifica: errores de conexión y espera producen un error controlado.
        Entrada: ReadTimeout y ConnectError simulados con detalles internos.
        Resultado esperado: HTTP 503 sin direcciones ni detalles privados del transporte.
        """
        client = MagicMock()
        for failure in (httpx.ReadTimeout('secret upstream address'), httpx.ConnectError('private address')):
            client.request.side_effect = failure
            with self.subTest(failure=type(failure).__name__), self.assertRaises(HTTPException) as error:
                upstream(client, 'GET', '/private')
            self.assertEqual(error.exception.status_code, 503)
            self.assertNotIn('address', error.exception.detail)

    def test_E1_rechaza_roles_incompatibles_para_comprar_y_decidir(self):
        """E1 — Elevación de privilegios mediante roles combinados
        Qué verifica: ADMIN + CLIENTE no compra y CLIENTE no decide.
        Entrada: cuentas con roles incompatibles, insuficientes y permitidos.
        Resultado esperado: HTTP 403 para operaciones prohibidas y acceso para roles válidos.
        """
        for roles in (['ADMIN'], ['ADMIN', 'CLIENTE'], ['RECAUDADOR', 'CLIENTE'], []):
            with self.subTest(roles=roles), self.assertRaises(HTTPException) as error:
                require_customer(actor(*roles))
            self.assertEqual(error.exception.status_code, 403)
        for roles in (['CLIENTE'], ['ADMIN', 'RECAUDADOR'], []):
            with self.subTest(roles=roles), self.assertRaises(HTTPException):
                require_reviewer(actor(*roles))
        require_customer(actor('CLIENTE'))
        require_reviewer(actor('RECAUDADOR'))


class StrideAsyncUnitTest(IsolatedAsyncioTestCase):
    async def test_S3_exige_tls_y_verificacion_del_servidor(self):
        """S3 — Suplantación de Usuarios o Productos
        Qué verifica: los clientes exigen TLS, certificado y nombre de servidor válidos.
        Entrada: creación de clientes con transporte sustituido y URL remota HTTP.
        Resultado esperado: verificación TLS activa y rechazo de HTTP remoto; sin handshake real.
        """
        config = Settings(_env_file=None, order_service_key='d' * 40, db_password='unused',
                          company_name='Unit', company_tax_id='UNIT', company_address='Unit',
                          user_service_url='https://users:3001', product_service_url='https://products:8000')
        engine = MagicMock()
        engine.dialect.name = 'postgresql'
        app = SimpleNamespace(state=SimpleNamespace(config=config))
        with patch('app.core.lifespan.httpx.Client') as factory:
            async with service_lifespan(app, engine=engine, users_transport=None, products_transport=None):
                self.assertEqual(factory.call_count, 2)
                for call in factory.call_args_list:
                    context = call.kwargs['verify']
                    self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
                    self.assertTrue(context.check_hostname)
                    self.assertFalse(call.kwargs['follow_redirects'])
                    self.assertEqual(call.kwargs['timeout'].read, 4)
                    self.assertEqual(call.kwargs['limits'].max_connections, 12)
        with self.assertRaises(ValidationError):
            Settings(_env_file=None, **{**config.model_dump(), 'user_service_url': 'http://untrusted:3001'})

    async def test_D2_rechaza_cuerpos_grandes_y_libera_el_cupo(self):
        """D2 — Agotamiento de recursos con cuerpos excesivos
        Qué verifica: el middleware rechaza el cuerpo antes de ejecutar la aplicación.
        Entrada: dos cuerpos consecutivos de 16 385 bytes con un solo cupo.
        Resultado esperado: ambos reciben HTTP 413 y el cupo queda disponible tras el rechazo.
        """
        app = MagicMock()
        statuses = []
        async def send(message):
            if message['type'] == 'http.response.start':
                statuses.append(message['status'])
        async def receive():
            return {'type': 'http.request', 'body': b'x' * 16385, 'more_body': False}
        middleware = RequestLimits(app, limit=10, body_timeout=1, body_concurrency=1)
        scope = {'type': 'http', 'path': '/api/v1/orders', 'method': 'POST', 'client': ('192.0.2.1', 1)}
        await middleware(scope, receive, send)
        await middleware(scope, receive, send)
        self.assertEqual(statuses, [413, 413])
        app.assert_not_called()
