# Plan de pruebas de seguridad de SecureShop

La demostración sigue una compra desde el alta del cliente hasta la decisión del recaudador. Usa Swagger como interfaz de prueba de las tres APIs. Las consultas de PostgreSQL corroboran qué datos se guardaron y las comprobaciones de terminal cubren controles que Swagger no puede mostrar por sí solo. El plan cubre la interfaz Swagger del proyecto, las validaciones en las APIs y la persistencia.

## Preparar Swagger y el entorno de demostración

El [Compose raíz](../compose.yaml) publica solo Traefik. La instancia habitual sirve [Swagger en el puerto 8088](https://127.0.0.1:8088/docs/). La secuencia de este plan usa la instancia desechable del puerto `18088` y su selector de Usuarios, Productos y Órdenes. La salud de cada API se consulta en `/api/v1/health`, `/api/v1/health/products` y `/health`, respectivamente.

1. Prepara `.env` y los nueve archivos TLS con el [README raíz](../README.md#arranque-reproducible). No hace falta modificar el archivo hosts.
2. Para ejecutar el plan completo utiliza datos desechables. En una terminal PowerShell dedicada, desde la raíz:

   ```powershell
   $demo = "secureshop-demo-" + (Get-Date -Format yyyyMMddHHmmss)
   $env:USERS_VOLUME = "$demo-users"
   $env:PRODUCTS_VOLUME = "$demo-products"
   $env:ORDERS_VOLUME = "$demo-orders"
   $env:ENABLE_PRODUCT_SEED = 'true'
   $env:USERS_SWAGGER_ENABLED = 'true'
   $env:BOOTSTRAP_ADMIN_PASSWORD = 'SoloDemo-Admin-2026!'
   $env:BOOTSTRAP_REVIEWER_PASSWORD = 'SoloDemo-Recaudador-2026!'
   $env:GATEWAY_PORT = '18088'
   $env:GATEWAY_SUBNET = '172.30.100.0/24'
   $env:GATEWAY_IP = '172.30.100.10'
   $compose = @('compose', '-p', $demo)
   docker @compose up -d --build --wait
   docker @compose ps
   ```

   Los volúmenes, puerto y red son distintos de la instancia habitual. Si esa red o puerto ya están ocupados, elige otros y conserva GATEWAY_IP dentro de GATEWAY_SUBNET. En Linux, las mismas variables se configuran con `export`; el [README raíz](../README.md) contiene el procedimiento de certificados de ambos sistemas.
3. Confía en el certificado público `.tls/ca.crt`. En Windows, si quieres registrar si ya estaba importado:

   ```powershell
   $huellaCA = (Get-PfxCertificate -FilePath .tls/ca.crt).Thumbprint
   $rutaCA = "Cert:\CurrentUser\Root\$huellaCA"
   $caAgregada = -not (Test-Path $rutaCA)
   if ($caAgregada) {
       Import-Certificate -FilePath .tls/ca.crt -CertStoreLocation Cert:\CurrentUser\Root | Out-Null
   }
   ```

   En Linux importa la CA en el almacén utilizado por tu navegador. No importes claves privadas.
4. Para la demo anterior abre `https://127.0.0.1:18088/docs/`. Cambia de API mediante el selector y pega el accessToken en **Authorize**, sin escribir Bearer. Autoriza cada contrato si es necesario. Usa **Try it out → Execute**.

Para diagnosticar un servicio por su puerto directo, consulta la [guía del gateway](../api-gateway/README.md).

## Usuarios y claves de demostración

Estas claves son para el entorno con volúmenes nuevos del paso 2. En el entorno habitual, las cuentas de arranque conservan las contraseñas con las que fueron creadas. Consulta tu configuración local para esas claves.

| Usuario | Clave de la demo | Rol | Uso durante la presentación |
| --- | --- | --- | --- |
| `shop-admin` | `SoloDemo-Admin-2026!` | `ADMIN` | Registra compradores, asigna roles y demuestra que el administrador recibe `403` al comprar. |
| `shop-recaudador` | `SoloDemo-Recaudador-2026!` | `RECAUDADOR` | Consulta la bandeja y aprueba o rechaza órdenes. |
| `demo-cliente-a` | `SoloDemo-ClienteA-2026!` | `CLIENTE` | Comprador principal. Registra su perfil, crea las dos órdenes y consulta su historial. |
| `demo-cliente-b` | `SoloDemo-ClienteB-2026!` | `CLIENTE`. Recibe además `ADMIN` en la prueba 15. | Comprueba que otro comprador recibe `404` y que el rol combinado recibe `403` al comprar. |

Usa dos compradores de prueba distintos. Sustituye los valores de ejemplo si ya existen. Haz los cambios de autorización antes de ejecutar cada fila. Si un JWT expira durante la presentación, renueva la sesión de esa cuenta. En la prueba 17 conserva expresamente el token que acabas de revocar. Guarda UUID, estados, códigos HTTP y totales como evidencia. Omite los JWT y las contraseñas en capturas.

### Cuerpos para reutilizar

**Alta de comprador A** para `POST /api/v1/admin/users` en Órdenes. Para B usa cédula `1000000202`, teléfono `0997000202`, correo `demo-cliente-b@example.test` y el usuario y la clave de la tabla.

```json
{
  "cedula": "1000000201",
  "nombres": "Cliente Demo",
  "apellidos": "Uno",
  "fechaNacimiento": "1998-04-01",
  "username": "demo-cliente-a",
  "email": "demo-cliente-a@example.test",
  "telefono": "0997000201",
  "password": "SoloDemo-ClienteA-2026!"
}
```

**Perfil de facturación** para el comprador A en `PUT /api/v1/customers/me`.

```json
{"name":"Cliente Demo Uno","address":"Quito, dirección de prueba"}
```

**Orden base** para `POST /api/v1/orders`. Antes de enviar, pega en `productId` el campo `id` del producto seleccionado en la prueba 3. Conserva este cuerpo válido para las pruebas de roles. Cuando una prueba indique una variante, modifica una sola condición.

```json
{
  "items": [
    {"productId":"04274c27-e3af-458f-a17f-3f5d7ab2ab19","quantity":2}
  ]
}
```

Para preparar el cuerpo de 51 líneas de la prueba 6, copia la salida de este bloque al editor de Swagger.

```powershell
$idProducto = 'PEGA_EL_ID_DEL_PRODUCTO_DE_LA_PRUEBA_3'
@{items = @(1..51 | ForEach-Object { @{productId = $idProducto; quantity = 1} })} |
    ConvertTo-Json -Depth 4 -Compress
```

## Secuencia de la demostración

En las altas y decisiones, conserva solo los registros del entorno desechable.

| Prueba | Swagger y pasos en orden | Resultado esperado y evidencia |
| --- | --- | --- |
| **Prueba 1. Administrador activo** | **Usuarios.** Ejecuta `POST /api/v1/auth/login` como `shop-admin` con `BOOTSTRAP_ADMIN_PASSWORD`. Autoriza con la sesión de `shop-admin` y consulta `GET /api/v1/auth/me`. | `200`, rol `ADMIN` e identificador de sesión. Autoriza también la sesión de `shop-admin` en Órdenes para la siguiente prueba. |
| **Prueba 2. Alta y asignación de cliente** | **Órdenes.** Con `shop-admin`, ejecuta `POST /api/v1/admin/users` para `demo-cliente-a` y `demo-cliente-b`, copia el campo `id` de cada alta y pégalo en `user_id` al ejecutar `PUT /api/v1/admin/users/{user_id}/customer-role` para esa cuenta. **Usuarios.** Con `shop-admin`, pega el ID de cada alta en `GET /api/v1/users/{id}`, luego ejecuta `POST /api/v1/auth/login` como `demo-cliente-a` y como `demo-cliente-b`, y consulta `GET /api/v1/auth/me` con cada cuenta. | Las altas devuelven `201` y las asignaciones `204`. Las cuentas están activas en Usuarios. Con cada token, `GET /api/v1/auth/me` devuelve su UUID y rol `CLIENTE`. La consulta A del [apartado PostgreSQL](#comprobaciones-en-postgresql) corrobora el registro. |
| **Prueba 3. Existencia y stock de un producto real** | **Productos.** Autoriza la sesión de `demo-cliente-a`. Ejecuta `GET /api/v1/products/` y elige un producto activo con stock de al menos 4. Copia su campo `id` y pégalo en `product_id` al ejecutar `GET /api/v1/products/{product_id}`. De la respuesta de ese `GET`, anota el campo `stock` como stock inicial y el campo `precio_venta` como precio unitario. Usa ese mismo ID en `productId` de la orden base. Como `demo-cliente-a`, intenta `PATCH /api/v1/products/{product_id}` con un cuerpo cuyo campo `stock` tenga el valor numérico del stock inicial que acabas de anotar. **Órdenes.** Con `demo-cliente-a`, ejecuta `GET /api/v1/catalog` y localiza el mismo producto. | Ambas consultas devuelven `200` y coinciden el UUID, stock y precio. Productos devuelve `403` al comprador que intenta modificar stock. La consulta B confirma la fila en PostgreSQL de Productos. |
| **Prueba 4. Sesión y rol de comprador** | **Órdenes.** Ejecuta `POST /api/v1/orders` con la orden base sin autorización. Repite con `shop-admin`. Luego usa `demo-cliente-a` y verifica `GET /api/v1/session`. | Sin sesión, `401`. Con administrador y cuerpo válido, `403`. La sesión del comprador devuelve `200` y el ID de `demo-cliente-a` copiado en la prueba 2. El rechazo del administrador es el criterio eliminatorio indicado. |
| **Prueba 5. El comprador debe existir también en Órdenes** | **Órdenes.** Con `demo-cliente-a`, consulta `GET /api/v1/customers/me` e intenta `POST /api/v1/orders` antes de guardar el perfil. Después ejecuta `PUT /api/v1/customers/me` con el perfil de facturación y repite `GET /api/v1/customers/me`. | Antes del alta local, perfil `404` y creación `409`. Después, perfil `200`. La consulta C confirma que `customers.user_id` coincide con el ID de `demo-cliente-a` copiado en la prueba 2. Todavía no hay órdenes del comprador. |
| **Prueba 6. Validación del detalle y del precio** | **Órdenes.** Con `demo-cliente-a`, ejecuta `POST /api/v1/orders` con cada variante por separado: `price: 0` dentro de una línea, `total: 0` en la raíz, `user_id` ajeno en la raíz, `quantity: 0`, `quantity: 1.5`, una línea duplicada y un cuerpo con 51 líneas. Usa como base la orden válida. | Cada variante devuelve `422`. Para las 51 líneas, el error debe señalar el límite de longitud de `items`. `GET /api/v1/orders` sigue vacío. El comprador se toma de la sesión y el precio se toma del catálogo. |
| **Prueba 7. Producto inexistente, inactivo y sin stock suficiente** | **Productos.** Ejecuta `GET /api/v1/products/{product_id}` con `demo-cliente-a` y un UUID válido que no exista en este catálogo. **Órdenes.** Como `demo-cliente-a`, envía ese UUID en `POST /api/v1/orders`. Después usa el producto elegido en la prueba 3 y en `quantity` escribe el stock inicial de la prueba 3 más una unidad. Por último, con `shop-admin` en Productos, cambia el producto elegido en la prueba 3 a `{"estado":false}` con `PATCH /api/v1/products/{product_id}`. Intenta `POST /api/v1/orders` con la orden base y la sesión de `demo-cliente-a` y luego restaura `{"estado":true}` con `PATCH /api/v1/products/{product_id}` en **Productos** como `shop-admin`. | Productos devuelve `404` para el UUID inexistente. Órdenes devuelve `409` para las tres variantes. El comprador sigue sin pedidos y el stock del producto elegido en la prueba 3 permanece igual al stock inicial de la prueba 3. |
| **Prueba 8. Crear y consultar el comprobante** | **Órdenes.** Con `demo-cliente-a`, ejecuta `POST /api/v1/orders` con la orden base de 2 unidades. Copia el campo `id` de la respuesta `201` y pégalo en `order_id` en `GET /api/v1/orders/{order_id}` y `GET /api/v1/orders/{order_id}/events`. **Productos.** Ejecuta `GET /api/v1/products/{product_id}` para el producto elegido en la prueba 3 como `demo-cliente-a`. | `201`, `PENDING` y un total de dos veces el precio unitario de la prueba 3. El detalle incluye nombre, correo y dirección del cliente, nombre, identificación tributaria y dirección de la empresa, moneda, SKU, cantidad, precio unitario y subtotal. Se registra `CREATED` con el ID de `demo-cliente-a` copiado en la prueba 2. El stock sigue igual al stock inicial de la prueba 3. |
| **Prueba 9. Propietario y consultas parametrizadas** | **Órdenes.** Con `demo-cliente-b`, pega en `order_id` el ID de la orden creada en la prueba 8 y ejecuta `GET /api/v1/orders/{order_id}` y `GET /api/v1/orders/{order_id}/events`. Con `demo-cliente-a`, consulta los mismos recursos. Prueba también `id-invalido` como ID de una orden con `demo-cliente-a` y, en el Swagger de Órdenes con `shop-admin`, como ID en `PUT /api/v1/admin/users/{user_id}/customer-role`. Revisa las consultas indicadas después de la tabla. | B recibe `404` en ambas lecturas y A recibe `200`. Cada ID mal formado recibe `422`. La inspección de código muestra que los UUID se enlazan como valores. |
| **Prueba 10. Permisos del recaudador y del cliente** | **Órdenes.** Con `demo-cliente-a`, pega el ID de la orden de la prueba 8 en `order_id` y ejecuta `POST /api/v1/orders/{order_id}/approve` y `POST /api/v1/orders/{order_id}/reject` con entradas válidas. Inicia sesión como `shop-recaudador` en `POST /api/v1/session`, autoriza esa sesión y ejecuta `GET /api/v1/session` para copiar el campo `userId` de `shop-recaudador` y compararlo con el actor de las decisiones en la prueba 14. Con `shop-recaudador`, intenta `POST /api/v1/orders` y luego ejecuta `GET /api/v1/orders` y `GET /api/v1/orders/{order_id}` con la orden de la prueba 8. | El cliente obtiene `403` en las decisiones y el recaudador obtiene `403` al comprar. El recaudador ve la orden de la prueba 8 pendiente y campos de revisión como líneas, estado y total. Su respuesta omite el nombre, correo y dirección del comprador. |
| **Prueba 11. Aprobar y reintentar sin doble descuento** | **Órdenes.** Con `shop-recaudador`, pega en `order_id` el ID de la orden de la prueba 8 y ejecuta `POST /api/v1/orders/{order_id}/approve` dos veces. **Productos.** Con `demo-cliente-a`, ejecuta `GET /api/v1/products/{product_id}` para el producto elegido en la prueba 3. | La primera solicitud devuelve `200` y `APPROVED`. El reintento con el mismo recaudador devuelve `200`. El stock final es el stock inicial de la prueba 3 menos dos unidades. Hay un único registro de asignación para la orden de la prueba 8 en la consulta D. |
| **Prueba 12. Comprobar stock otra vez al decidir** | **Órdenes.** Con `demo-cliente-a`, ejecuta `POST /api/v1/orders` con 1 unidad. Copia el campo `id` de la respuesta `201` para esta segunda orden. **Productos.** Con `shop-admin`, cambia temporalmente el stock del producto elegido en la prueba 3 a cero usando `PATCH /api/v1/products/{product_id}` y `{"stock":0}`. **Órdenes.** Con `shop-recaudador`, pega el ID de esa segunda orden en `order_id` e intenta `POST /api/v1/orders/{order_id}/approve`. Después, vuelve a **Productos** como `shop-admin` y ejecuta `PATCH /api/v1/products/{product_id}` para restaurar el stock al valor que devolvió Productos al final de la prueba 11, es decir, el stock inicial de la prueba 3 menos dos unidades. | La segunda orden se creó con `201` cuando había stock. La aprobación responde `409` y la orden vuelve a `PENDING`. No hay asignación para la orden de la prueba 12. El historial del comprador contiene `APPROVAL_STOCK_CONFLICT`. |
| **Prueba 13. Rechazar sin descontar stock** | **Órdenes.** Con `shop-recaudador`, ejecuta `POST /api/v1/orders/{order_id}/reject` con el ID de la orden de la prueba 12 en `order_id` y el cuerpo `{"reason":"Rechazo de demostración"}`. Intenta `POST /api/v1/orders/{order_id}/approve` después. **Productos.** Ejecuta `GET /api/v1/products/{product_id}` para el producto elegido en la prueba 3 usando `demo-cliente-a`. | El rechazo devuelve `200` y `REJECTED`. La aprobación posterior devuelve `409`. El stock permanece igual al de la prueba 11, dos unidades por debajo del stock inicial y la orden de la prueba 12 sigue sin asignación. |
| **Prueba 14. Privacidad y auditoría de órdenes cerradas** | **Órdenes.** Con `shop-recaudador`, ejecuta `GET /api/v1/orders` y pega en `order_id` los IDs copiados en las pruebas 8 y 12 en `GET /api/v1/orders/{order_id}` y `GET /api/v1/orders/{order_id}/events`. Con `demo-cliente-a`, consulta ambos detalles e historiales. En PostgreSQL ejecuta las consultas C y E. | Las órdenes cerradas salen de la bandeja y el recaudador recibe `404` al intentar leerlas. A conserva acceso `200`. En la orden de la prueba 8 se ven `CREATED → APPROVAL_STARTED → APPROVED`. En la orden de la prueba 12 se ven creación, el intento con falta de stock y `REJECTED`. Verifica las fechas y compara `actor_id` de las decisiones con el ID de `shop-recaudador` copiado en la prueba 10. |
| **Prueba 15. ADMIN + CLIENTE** | **Usuarios.** Con `shop-admin`, ejecuta `GET /api/v1/roles` y copia el campo `id` del rol `ADMIN` y pégalo en `roleId` al ejecutar `POST /api/v1/user-roles`. En `userId`, pega el ID de `demo-cliente-b` copiado en la prueba 2. Con `demo-cliente-b`, consulta `GET /api/v1/auth/me`. **Órdenes.** Como `demo-cliente-b` y intenta `POST /api/v1/orders` con un cuerpo válido. | Usuarios devuelve `201` al asignar el rol y `/api/v1/auth/me` muestra ambos roles. Órdenes devuelve `403` aunque la cuenta tenga `CLIENTE`. |
| **Prueba 16. Cuenta desactivada en la base de Usuarios** | **Usuarios.** Con `shop-admin`, ejecuta `PATCH /api/v1/users/{id}` con el ID de `demo-cliente-a` copiado en la prueba 2 en `id` y el cuerpo `{"estado":false}`. Con `demo-cliente-a`, ejecuta `GET /api/v1/auth/me`. **Órdenes.** Ejecuta `POST /api/v1/orders` con la orden base y la sesión de `demo-cliente-a` que estaba abierta antes de desactivar la cuenta. Comprueba en PostgreSQL que aún existe el perfil local. En **Usuarios**, reactiva a `demo-cliente-a` con `shop-admin` usando `PATCH /api/v1/users/{id}` y `{"estado":true}`. Abre una sesión nueva de `demo-cliente-a` con `POST /api/v1/auth/login`. | `401` en ambas APIs usando el token de la cuenta desactivada. La presencia del perfil local no basta. La nueva sesión con la cuenta reactivada vuelve a ser válida. |
| **Prueba 17. Revocar sesión y rechazar el token anterior** | **Órdenes.** Con la sesión nueva de `demo-cliente-a`, ejecuta `DELETE /api/v1/session`. Conserva ese mismo token en **Authorize** y repite `POST /api/v1/orders` con la orden base. | Cierre `204`, creación `401`. En la consulta C permanecen solo los dos pedidos de A. |
| **Prueba 18. TLS, límites y permisos de auditoría** | Las comprobaciones de solo lectura usan `GET /api/v1/health` en Usuarios y `GET /health` en Productos. Ejecuta [TLS y límites](#tls-y-límites-de-solicitudes) y la consulta E. Anota el resultado junto con las capturas de Swagger. | HTTPS en ambos enlaces internos, rechazo del nombre de certificado que no corresponde, límites aplicados, y cuenta de auditoría sin permisos de modificación. |

El campo `quantity` es el nombre de la cantidad en la API. El rol que decide en Órdenes es `RECAUDADOR`. `OPERADOR` tiene funciones de catálogo en Productos.

## Comprobaciones en PostgreSQL

Ejecuta cada comando desde la terminal de la preparación. Dentro de `psql`, cambia los marcadores por UUID reales. Las consultas muestran solo los campos de evidencia necesarios. Las bases se corroboran por separado usando los identificadores de sus APIs.

### A. Usuario activo en Usuarios

```powershell
docker @compose exec users-db psql -U user_app -d user_db
```

```sql
\set id_comprador 'PEGA_EL_ID_DE_DEMO_CLIENTE_A_DE_LA_PRUEBA_2'
SELECT id, username, estado, fecha_eliminacion
FROM users WHERE id = :'id_comprador'::uuid;
\q
```

### B y D. Catálogo y asignación en Productos

```powershell
docker @compose exec products-db psql -U product_user -d product_db
```

```sql
\set id_producto 'PEGA_EL_ID_DEL_PRODUCTO_DE_LA_PRUEBA_3'
SELECT id, sku, precio_venta, stock, estado, fecha_eliminacion
FROM products WHERE id = :'id_producto'::uuid;

-- Después de crear y decidir las dos órdenes.
\set id_primera_orden 'PEGA_EL_ID_DE_LA_ORDEN_CREADA_EN_LA_PRUEBA_8'
\set id_segunda_orden 'PEGA_EL_ID_DE_LA_ORDEN_CREADA_EN_LA_PRUEBA_12'
SELECT order_id, items FROM order_stock_allocations
WHERE order_id IN (:'id_primera_orden'::uuid, :'id_segunda_orden'::uuid);
\q
```

### C y E. Perfil, comprobantes, eventos y permisos en Órdenes

```powershell
docker @compose exec orders-db psql -U order_app -d order_db
```

```sql
\set id_comprador 'PEGA_EL_ID_DE_DEMO_CLIENTE_A_DE_LA_PRUEBA_2'
SELECT user_id, name FROM customers WHERE user_id = :'id_comprador'::uuid;
SELECT id, user_id, status, total, decision_by
FROM orders WHERE user_id = :'id_comprador'::uuid ORDER BY created_at;

-- Completa estos valores después de crear las dos órdenes.
\set id_primera_orden 'PEGA_EL_ID_DE_LA_ORDEN_CREADA_EN_LA_PRUEBA_8'
\set id_segunda_orden 'PEGA_EL_ID_DE_LA_ORDEN_CREADA_EN_LA_PRUEBA_12'
SELECT order_id, product_id, quantity, unit_price, subtotal
FROM order_items WHERE order_id IN (:'id_primera_orden'::uuid, :'id_segunda_orden'::uuid);
SELECT order_id, actor_id, action, previous_status, status, request_id, created_at
FROM order_events WHERE order_id IN (:'id_primera_orden'::uuid, :'id_segunda_orden'::uuid) ORDER BY id;

SELECT has_table_privilege('order_runtime', 'order_events', 'SELECT') AS puede_leer,
       has_table_privilege('order_runtime', 'order_events', 'INSERT') AS puede_insertar,
       has_table_privilege('order_runtime', 'order_events', 'UPDATE,DELETE,TRUNCATE,TRIGGER')
           AS puede_modificar;
\q
```

La última fila de permisos debe dar `t | t | f`. La clave foránea de `orders.user_id` apunta a `customers.user_id` en la BD de Órdenes. La relación con Usuarios y la existencia de `order_items.product_id` en Productos se validan mediante APIs entre servicios. Para la demo, cruza el mismo UUID en las consultas A y C, y cruza `product_id` de C con `products.id` de B.

Para demostrar el rechazo directo de restricciones y la reversión de la escritura completa, ejecuta la [suite de integridad en un PostgreSQL desechable](../RESULTADOS_VERIFICACION.md#integridad-y-reversión-en-postgresql). El caso `PG-13` verifica desde otra conexión que el fallo deja cero registros de la transacción.

### Evidencia de consultas parametrizadas

| Identificador | Qué mostrar en el código |
| --- | --- |
| ID de usuario | [Usuarios enlaza `:id`](../ms-users-nestjs/src/users/users.service.ts#L244). [Órdenes consulta el perfil por clave primaria](../order-service/app/crud/customer.py#L10). |
| ID de orden | [El detalle y el historial pasan el UUID como valor a expresiones SQLAlchemy](../order-service/app/crud/order.py#L24), con filtro de propietario para clientes. |
| ID de producto | [Productos filtra el conjunto de UUID solicitados con `in_`](../product-service/app/inventory.py#L87) y repite la validación antes del descuento. |

## TLS y límites de solicitudes

**TLS desde Órdenes.** Ejecuta la comprobación en el contenedor de Órdenes. La primera parte usa los clientes HTTP de la propia aplicación. La última realiza una comprobación de nombre con la misma CA.

```powershell
@'
import asyncio
import socket
import ssl
from app.main import create_app

async def main():
    app = create_app()
    async with app.router.lifespan_context(app):
        for client, path in ((app.state.users, "/api/v1/health"),
                             (app.state.products, "/health")):
            assert client.base_url.scheme == "https"
            response = await asyncio.to_thread(client.get, path)
            response.raise_for_status()
            print(response.request.url, response.status_code)

        ca_file = app.state.config.upstream_ca_file
        assert ca_file is not None
        context = ssl.create_default_context(cafile=str(ca_file))
        try:
            with socket.create_connection(("users", 3001), timeout=4) as connection:
                with context.wrap_socket(connection, server_hostname="nombre-incorrecto.invalid"):
                    raise AssertionError("Se aceptó un nombre de servidor distinto")
        except ssl.SSLCertVerificationError:
            print("Certificado rechazado para un nombre distinto")

asyncio.run(main())
'@ | docker @compose exec -T orders python -
```

**Límites con pruebas aisladas.** Desde `order-service`, con Python y las dependencias del proyecto instaladas, ejecuta la suite existente. Registra `413` para cuerpo grande, `429` para cuota o cupo agotado y `408` para el plazo de recepción. La prueba del plazo usa eventos ASGI simulados, sin enviar carga a los servicios. Si quieres mostrar la separación de cuotas por IP en Usuarios, ejecuta su prueba del tracker.

```powershell
# Desde order-service.
python -m unittest discover -s tests -p test_orders.py

# Desde ms-users-nestjs.
npm test -- src/auth/authentication-tracker.spec.ts
```

### Flujo automatizado alternativo
 Desde la raíz, usa la misma terminal de la demo para que el script reciba las dos claves de arranque configuradas en el paso 2. Este script crea cuentas y mueve inventario. Ejecútalo sobre otro arranque limpio si ya hiciste la secuencia manual.

```powershell
$env:VERIFY_DISPOSABLE_STACK = '1'
$env:ORDERS_TEST_URL = "https://127.0.0.1:$env:GATEWAY_PORT"
python order-service/tests/verify_live.py
```

## Trazabilidad STRIDE

El objeto del modelado es Órdenes. Las comprobaciones en Usuarios y Productos verifican dependencias necesarias para proteger la identidad del comprador, las decisiones y los importes de sus pedidos. La [matriz de 18 amenazas](../STRIDE_ORDER_SERVICE.md) detalla ese impacto y distingue los controles de Órdenes de los aplicados por cada dependencia; la [cobertura unitaria](../PRUEBAS_STRIDE.md) indica qué parte ejecuta cada prueba.

| STRIDE | Amenaza y CWE | Control aplicado | Evidencia |
| --- | --- | --- | --- |
| **S · Suplantación** | Reutilización de una sesión revocada · **CWE-294**. Credenciales en tránsito · **CWE-319**. | Órdenes valida el JWT en Usuarios y usa TLS con CA y nombre verificados. | Pruebas 4, 16, 17 y 18. |
| **T · Manipulación** | Control de precio o total desde el cliente · **CWE-602**. Inyección SQL · **CWE-89**. Carrera de inventario · **CWE-362**. | Esquema estricto, cálculo del servidor, UUID parametrizados, transacción e idempotencia de stock por UUID de orden. | Pruebas 6 a 9, 11 y 12. |
| **R · Repudio** | Falta de evidencia de quién decidió · **CWE-778**. Privilegios excesivos sobre el registro · **CWE-250**. | Eventos con actor, orden, fecha y transición; cuenta de ejecución con permisos de lectura e inserción. | Pruebas 14 y 18, consultas C y E. |
| **I · Divulgación** | Lectura de órdenes ajenas por ID · **CWE-639**. | Filtro por propietario y proyección reducida para la bandeja del recaudador. | Pruebas 9, 10 y 14. |
| **D · Denegación de servicio** | Consumo de recursos sin límites suficientes · **CWE-770**. | Límites de tasa, tamaño, líneas, plazo, concurrencia y cuota de consulta de identidad por IP. | Prueba 18. |
| **E · Elevación de privilegios** | Cliente que decide o administrador que compra · **CWE-863**. | Roles vigentes en cada operación. El cliente crea, el recaudador decide y el administrador tiene prohibida la compra incluso con rol combinado. | Pruebas 4, 10 y 15. |

Las 18 amenazas, sus controles y las ocho columnas requeridas por el PDF se encuentran en [STRIDE_ORDER_SERVICE.md](../STRIDE_ORDER_SERVICE.md).

## Cerrar la demostración

Desde la terminal dedicada a la demo, ejecuta `docker @compose down` para detener su proyecto y conservar los volúmenes como evidencia. Si importaste la CA solo para esta prueba, quítala con `if ($caAgregada) { Remove-Item -LiteralPath $rutaCA }`. Cierra la terminal para descartar las variables de la demo.
