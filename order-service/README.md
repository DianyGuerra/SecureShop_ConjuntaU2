# Órdenes de SecureShop

El arranque unificado ahora publica [el gateway Traefik](../api-gateway/README.md) en `https://127.0.0.1:8088/docs/`. Sus rutas `/api/v1/...` conservan el contrato de Órdenes. Las URLs directas de esta guía requieren `docker compose -f compose.yaml -f compose.direct.yaml up -d --build --wait`. Los scripts de verificación usan el gateway HTTPS por defecto.

Órdenes registra un comprobante comercial con datos de la empresa y del cliente, líneas, precios históricos y total. Usuarios es la fuente de identidad y Productos es la fuente del catálogo y del inventario. La demostración se realiza mediante la API de FastAPI y su documentación Swagger.

## Estructura del servicio

| Ubicación | Responsabilidad |
| --- | --- |
| `app/main.py` | Crea la aplicación FastAPI y registra las rutas y el middleware. |
| `app/api/v1/endpoints/` | Recibe las solicitudes de cuentas, clientes, catálogo y órdenes, y devuelve las respuestas HTTP. |
| `app/services/` | Coordina la creación, aprobación, rechazo y auditoría de órdenes. Mantiene los límites de las transacciones al descontar stock. |
| `app/crud/`, `app/models/` y `app/db/` | Separan las consultas, las tablas ORM y la configuración e inicialización de PostgreSQL. |
| `app/schemas/` | Define los contratos de entrada y salida de la API y las respuestas esperadas de Usuarios y Productos. |
| `app/clients/` | Encapsula las llamadas HTTP a Usuarios y Productos y el tratamiento de errores de esas dependencias. |
| `app/security/` y `app/middleware/` | Aplican permisos, validación de identidad y límites de solicitudes. |
| `app/core/` | Define configuración, ciclo de vida y formato de errores de la aplicación. |

## Arranque unificado desde la raíz de SecureShop

1. Abre Docker Desktop. Si ya tienes un `.env`, conserva sus valores y agrega `ORDERS_IDENTITY_KEY` y `ORDERS_DB_RUNTIME_PASSWORD` si faltan. En una copia nueva, usa [`.env.compose.example`](../.env.compose.example) y completa las variables vacías. Usa valores aleatorios y distintos. Puedes generar cada valor con `openssl rand -hex 32`. Conserva `ORDERS_DB_PASSWORD` para el propietario del esquema, especialmente si reutilizas un volumen de Órdenes.
2. Desde PowerShell con OpenSSL en el PATH, ejecuta `./order-service/New-ComposeTls.ps1` una vez. Genera certificados para los nombres internos `users` y `products` y para `localhost` y `127.0.0.1`. Los archivos se guardan en `.tls/`, excluido de Git. Mantén las claves privadas accesibles solo para el operador y el servicio correspondiente. Si usas certificados propios, deben incluir los mismos nombres y usar la CA que montará Compose.
3. Ejecuta `docker compose up -d --build --wait` desde la raíz. El trabajo `orders-init` prepara PostgreSQL con la cuenta de migración y configura el rol limitado `order_runtime` antes de iniciar Órdenes. También funciona sobre volúmenes del Compose anterior con sus tablas y datos existentes.
4. Abre [Swagger de Órdenes](http://127.0.0.1:8001/docs). Desde allí puedes ejecutar el flujo completo descrito a continuación.

Los volúmenes predeterminados del Compose unificado son independientes de los Compose originales. Si quieres apuntar a volúmenes existentes, identifica primero sus nombres y confirma que contienen los esquemas y credenciales correspondientes. Configura `USERS_VOLUME` y `PRODUCTS_VOLUME` en el `.env` raíz y usa `ENABLE_PRODUCT_SEED=false` para reutilizar el catálogo. Detén antes los contenedores que monten esos mismos volúmenes. La inicialización mantiene contraseñas y roles de cuentas existentes.

El Compose publica las APIs en `127.0.0.1`. Las llamadas internas a Usuarios y Productos usan HTTPS con verificación de la CA y del nombre del servicio. Usuarios contabiliza por IP del cliente las consultas de identidad reenviadas por Órdenes y Productos, y los inicios de sesión reenviados por Órdenes. Cada integración usa una clave exclusiva y obtiene la IP de la conexión de entrada. Si actualizas un `.env` existente, agrega `PRODUCTS_IDENTITY_KEY` con un valor aleatorio distinto de las claves de Órdenes e inventario.

| Swagger | URL local |
| --- | --- |
| Usuarios | [https://127.0.0.1:3001/docs](https://127.0.0.1:3001/docs) |
| Productos | [https://127.0.0.1:8000/docs](https://127.0.0.1:8000/docs) |
| Órdenes | [http://127.0.0.1:8001/docs](http://127.0.0.1:8001/docs) |

Si el navegador avisa que la CA local es desconocida, agrega `.tls/ca.crt` al almacén de autoridades raíz de confianza de tu usuario. Para comprobar HTTPS desde la terminal puedes pasar esa CA a `curl.exe --cacert .tls/ca.crt https://127.0.0.1:3001/docs`. Usuarios sigue en `NODE_ENV=production` y el Compose local activa su documentación con `SWAGGER_ENABLED`. Puedes cambiar los puertos del host mediante `USERS_HTTPS_PORT` y `PRODUCTS_HTTPS_PORT` en el `.env` raíz.

Si migras desde certificados que solo cubren los nombres internos, genera un nuevo juego en otro directorio mediante `-OutputDirectory`, conserva un respaldo del anterior y reemplaza los cinco archivos de `.tls/` juntos. Recrea los tres servicios para que todos carguen la nueva CA. Si el navegador ya confiaba en la CA anterior, agrega la nueva CA local.

La separación de roles se aplica a la cuenta autenticada. En la demostración el administrador registra cuentas con una contraseña inicial. Si también conoce las credenciales de una cuenta de cliente distinta, esa sesión se identifica como cliente. Un alta para producción requiere que el titular establezca su contraseña mediante un canal verificado. Los precios de Órdenes siempre provienen del catálogo, con cualquier cuenta.

## Demostración desde Swagger

Para cada operación, abre el endpoint y pulsa **Try it out** y **Execute**. Al cambiar de usuario, vuelve a ejecutar `POST /api/v1/session` con `identifier` y `password`. Copia `accessToken` y pégalo en **Authorize** sin escribir `Bearer`.

1. **Administrador.** Inicia sesión con `shop-admin` y la contraseña `BOOTSTRAP_ADMIN_PASSWORD` del `.env` de la raíz. Registra una cuenta con `POST /api/v1/admin/users`, copia su `id` y pásalo como `user_id` a `PUT /api/v1/admin/users/{user_id}/customer-role`. Debe responder `204`. Si muestras un intento de compra con ese token de administrador, usa un cuerpo válido en `POST /api/v1/orders` y comprueba `403`.
2. **Cliente.** Autoriza con el token de la cuenta recién creada. Guarda el perfil con `PUT /api/v1/customers/me`, por ejemplo `{"name":"Cliente de prueba","address":"Quito"}`. Ejecuta `GET /api/v1/catalog`, copia el `productId` de un artículo con stock y envíalo a `POST /api/v1/orders` como en el ejemplo de abajo. Copia el `id` de la orden `PENDING`.
3. **Recaudador.** Autoriza con el token de `shop-recaudador` y consulta los eventos mientras la orden está en su bandeja. Ejecuta la aprobación o el rechazo. Tras la decisión, vuelve a la sesión del comprador para consultar la auditoría completa. Para demostrar ambas decisiones, crea dos órdenes distintas.

## Contrato HTTP

Las operaciones de la tabla usan el Bearer de Usuarios. La identidad proviene de `/api/v1/auth/me`. Los importes se serializan como decimales en texto.

| Operación | Permiso y respuesta |
| --- | --- |
| `PUT /api/v1/customers/me` | `CLIENTE` sin `ADMIN` ni `RECAUDADOR`. Registra el perfil de facturación local con `name` y `address`. |
| `GET /api/v1/customers/me` | El comprador consulta su perfil local. `404` si aún debe registrarlo. |
| `GET /api/v1/catalog` | El comprador consulta productos activos y sus precios y stock. Acepta `offset` y `limit`. |
| `POST /api/v1/orders` | El comprador con perfil local envía `items` con `productId` y `quantity`. Devuelve `201` y la orden `PENDING`. |
| `GET /api/v1/orders` | El cliente ve sus órdenes. El recaudador ve las pendientes y las que están en proceso de aceptación. Acepta `offset` y `limit`. |
| `GET /api/v1/orders/{id}` | El propietario consulta su orden. El recaudador solo lee órdenes en su bandeja y recibe los campos necesarios para la revisión. Devuelve `404` fuera del alcance del actor. |
| `POST /api/v1/orders/{id}/approve` | Solo `RECAUDADOR` sin `ADMIN`. Descuenta stock y devuelve `APPROVED` con los campos de revisión. El recaudador que aprobó puede repetir la decisión y recuperar ese mismo resultado. |
| `POST /api/v1/orders/{id}/reject` | Solo `RECAUDADOR` sin `ADMIN`. Recibe `reason` y devuelve `REJECTED`. |
| `GET /api/v1/orders/{id}/events` | El propietario consulta la auditoría. El recaudador consulta los eventos mientras la orden siga en su bandeja. |

`401` indica una sesión ausente o inválida, `403` un rol insuficiente, `409` un conflicto de estado, perfil o stock, `422` una entrada inválida y `503` una dependencia temporalmente indisponible. Un producto inexistente o inactivo también produce `409`. Si la aprobación queda `APPROVING` tras un fallo de comunicación, repite la aprobación para recuperar el resultado sin descontar stock dos veces.

Al crear una orden puedes enviar el encabezado opcional `Idempotency-Key` con un UUID. El mismo comprador y la misma clave con las mismas líneas reciben `201` y el mismo ID de orden, con su estado actual. Cambiar productos o cantidades conservando la clave devuelve `409`. La clave se aplica por comprador.

El límite de recepción devuelve `408` si el cuerpo no se completa a tiempo, `413` si excede 16 KiB y `429` si se agota el límite de tasa o de recepciones concurrentes. Los valores iniciales son 5 segundos y 32 cuerpos concurrentes por proceso.

Productos expone dos operaciones internas protegidas por un secreto exclusivo de los servicios. `POST /internal/orders/quote` valida los artículos y devuelve los precios. `PUT /internal/orders/{id}/allocation` descuenta todas las líneas en una transacción e identifica el descuento por UUID de orden. Repetir el mismo UUID y las mismas líneas devuelve el resultado de la primera operación.

```json
{
  "items": [
    {"productId": "04274c27-e3af-458f-a17f-3f5d7ab2ab19", "quantity": 2}
  ]
}
```

## Seed de Órdenes para la demo

Primero ejecuta `docker compose up -d --build --wait` en la raíz para que Usuarios cargue sus roles y cuentas de arranque y Productos prepare un catálogo con stock (`ENABLE_PRODUCT_SEED=true`). Después ejecuta la seed en el contenedor de Órdenes, usando un entorno de demostración:

```powershell
$env:BOOTSTRAP_ADMIN_PASSWORD = Read-Host 'Contraseña de shop-admin del .env' -MaskInput
$env:ORDERS_SEED_BUYER_PASSWORD = Read-Host 'Contraseña para el comprador de demo (mínimo 12 caracteres)' -MaskInput
docker compose exec -T -e SEED_DEMO_ORDERS=1 -e BOOTSTRAP_ADMIN_PASSWORD -e ORDERS_SEED_BUYER_PASSWORD orders python -m app.seed_orders
```

La seed crea o reutiliza al comprador `secure-shop-demo-orders`, verifica su rol, completa su perfil y consulta un producto activo con stock. Hace dos altas por la API y muestra sus UUID bajo las etiquetas `aprobar` y `rechazar`. Ambas órdenes empiezan en `PENDING`. Desde Swagger, inicia sesión como `shop-recaudador` y usa el UUID correspondiente en cada decisión.

Si repites el comando con la misma contraseña del comprador, devuelve los mismos UUID. Si ya decidiste una orden, muestra su estado actual y conserva la decisión. Si una ejecución se interrumpe antes de completar el par, al repetirla solo se crea la orden pendiente de sembrar. La seed se ejecuta de forma explícita y la aprobación sigue siendo el paso que descuenta stock.

## Verificación

La matriz [STRIDE](../STRIDE_ORDER_SERVICE.md) relaciona cada control con su CWE y con la evidencia esperada. La [prueba en vivo](tests/verify_live.py) usa las tres APIs y crea cuentas, órdenes y movimientos de inventario. Ejecútala solo contra un Compose de demostración desechable. Establece `VERIFY_DISPOSABLE_STACK=1`, `BOOTSTRAP_ADMIN_PASSWORD` y `BOOTSTRAP_REVIEWER_PASSWORD` en la terminal y ejecuta `python order-service/tests/verify_live.py`. Usa `ORDERS_TEST_URL` si elegiste otro puerto.

Con las dependencias instaladas, puedes correr las pruebas aisladas con `python -m unittest discover -s tests -p test_orders.py` desde `order-service`. La [prueba de concurrencia de inventario](tests/verify_inventory.py) se ejecuta dentro de Productos con `VERIFY_DISPOSABLE_STACK=1` y utiliza su catálogo de prueba.

Desde la raíz, `python order-service/tests/verify_local_swagger.py` comprueba los Swagger y que sus rutas protegidas sigan exigiendo un JWT. La prueba carga la CA local de `.tls/ca.crt` y acepta puertos alternativos mediante las variables de entorno del Compose.
