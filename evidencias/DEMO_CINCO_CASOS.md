# Demo de SecureShop para la evaluación

Los casos 1 a 3 se muestran con Postman. Los casos 4 y 5 se muestran con la suite de integridad de PostgreSQL. Usa un entorno desechable para la demostración. El [resultado anterior de Postman](SecureShop-Postman-PostgreSQL.md) y la [salida de PostgreSQL](postgres-integridad.txt) quedan disponibles como evidencias.

## 1. Preparar el entorno

Abre una terminal PowerShell en la raíz de SecureShop. Ten preparado `.env` y los certificados locales según la [guía del Gateway](../api-gateway/README.md). Los puertos, la red y los volúmenes del ejemplo corresponden al entorno de demostración.

```powershell
$proyecto = "secureshop-demo-" + (Get-Date -Format yyyyMMddHHmmss)
$env:USERS_VOLUME = "$proyecto-users"
$env:PRODUCTS_VOLUME = "$proyecto-products"
$env:ORDERS_VOLUME = "$proyecto-orders"
$env:GATEWAY_PORT = "18088"
$env:GATEWAY_SUBNET = "172.30.199.0/24"
$env:GATEWAY_IP = "172.30.199.10"

$demo = @("compose", "-p", $proyecto)

# Escribe cada contraseña cuando PowerShell muestre el mensaje.
$adminDemo = Read-Host "Contraseña de prueba para shop-admin (mínimo 12 caracteres)" -AsSecureString
$env:BOOTSTRAP_ADMIN_PASSWORD = [System.Net.NetworkCredential]::new("", $adminDemo).Password
$compradorDemo = Read-Host "Contraseña distinta para el comprador (12 a 128 caracteres)" -AsSecureString
$env:ORDERS_SEED_BUYER_PASSWORD = [System.Net.NetworkCredential]::new("", $compradorDemo).Password

docker @demo up -d --build --wait
docker @demo exec -T -e SEED_DEMO_ORDERS=1 -e BOOTSTRAP_ADMIN_PASSWORD -e ORDERS_SEED_BUYER_PASSWORD orders python -m app.seed_orders
```

La seed prepara al comprador `secure-shop-demo-orders` y devuelve dos órdenes `PENDING`. Conserva la misma terminal para ejecutar `docker @demo` durante la demostración.

## 2. Importar la colección y el entorno en Postman

1. En Postman de escritorio, abre **Import** y selecciona ambos archivos en la misma operación. Usa la [colección SecureShop-Demo](SecureShop-Demo.postman_collection.json) y el [entorno SecureShop Demo](SecureShop-Demo.postman_environment.json).
2. Abre **Environments → SecureShop Demo** y completa los valores locales de `admin_password` y `buyer_password`. Si ya tenías el entorno **SecureShop** configurado en Postman, también puedes seleccionarlo para repetir la prueba con sus valores locales.
3. En **Settings → App settings → Certificates**, activa **CA certificates** y carga el archivo `.tls/ca.crt` como CA. Mantén activada la verificación de certificados TLS.
4. Selecciona **SecureShop Demo** (o **SecureShop**, si usas el entorno existente) en el selector de entornos de Postman.

| Variable | Valor |
| --- | --- |
| `base_url` | `https://127.0.0.1:18088` |
| `admin_password` | Empieza vacía. Ingresa la contraseña vigente de `shop-admin` en la demo. |
| `buyer_password` | Empieza vacía. Ingresa la contraseña vigente de `secure-shop-demo-orders`, ya sea la que usaste para la seed o la que asignaste al restablecerla. |
| `demo_permitir_escrituras` | La plantilla trae `NO`. Cámbialo a `SI` en Postman después de confirmar que `base_url` apunta al gateway de la base desechable del puerto `18088`. |

### Comprobar solo el inicio de sesión y los roles

1. En la colección **SecureShop · Demo para la evaluación**, abre **Run collection** o **New Run** si estás viendo un resultado anterior.
2. En **Run order**, desmarca la casilla general y selecciona únicamente **01**, **02**, **03** y **04**. Comprueba que el Runner muestre **4 of 14 selected** y que el entorno elegido sea el de la demo.
3. Pulsa **Start run**. Muestra **4 pruebas aprobadas**, el **03** con `200 OK` y el **04** con `200 OK` y el rol `CLIENTE`.

Para mostrar que las dos órdenes siguen intactas, ejecuta la misma consulta antes y después de correr los cuatro pasos. En la demo recién preparada deben salir los mismos dos IDs y totales, ambos con estado `PENDING`.

```powershell
docker @demo exec -T orders-db psql -U order_app -d order_db -c "SELECT id, status, total FROM orders ORDER BY id;"
```

### Ejecutar la colección completa y mostrar los casos 1 a 3

Abre una nueva ejecución, selecciona las **14 solicitudes** en orden y pulsa **Start run**. Las solicitudes 01 a 06 preparan las sesiones y seleccionan un producto del catálogo. El paso 07 crea una orden nueva.

Como alternativa al Runner gráfico, usa Postman CLI desde PowerShell. Guarda una copia local del entorno JSON fuera del repositorio y completa las contraseñas en esa copia. El primer comando de Postman ejecuta solo los pasos 01 a 04. El segundo ejecuta la colección completa y crea una orden.

```powershell
$entornoPostman = Read-Host "Ruta a la copia local del archivo postman_environment.json"
$coleccion = "./evidencias/SecureShop-Demo.postman_collection.json"
$opciones = @("-e", $entornoPostman, "--ssl-extra-ca-certs", "./.tls/ca.crt", "--no-report-events", "--bail")
$solicitudes = (Get-Content -Raw -Encoding utf8 $coleccion | ConvertFrom-Json).item
$primerosCuatro = foreach ($solicitud in ($solicitudes | Select-Object -First 4)) {
    "-i", $solicitud.name
}

# Para comprobar las sesiones y los roles.
postman collection run $coleccion @opciones @primerosCuatro

# Para mostrar los casos 1 a 3 de la evaluación.
postman collection run $coleccion @opciones
```

| Caso | Qué ejecutar o abrir en Postman | Qué mostrar al ingeniero |
| --- | --- | --- |
| **1. Crear una orden válida** | **07 · Crear pedido válido como comprador** y **08 · Registrar lista de órdenes tras la creación válida** | `201 Created`, UUID de la orden, estado `PENDING`, ítem y total calculado con el precio del catálogo. La orden aparece al consultar la lista del comprador. En la ejecución guardada, las órdenes y los ítems pasaron de **2 a 3**. |
| **2. Rechazar por falta de autorización** | **09 · Rechazar pedido de administrador**, seguido de **10** y **11** | `403 Forbidden` aunque el cuerpo del pedido es válido. La lista del comprador y el stock se conservan. La evidencia aislada de PostgreSQL muestra órdenes **3 → 3** y stock del producto **10 → 10**. |
| **3. Rechazar datos inválidos** | **12 · Rechazar pedido con cantidad cero**, seguido de **13** y **14** | `422 Unprocessable Entity` con un error en `quantity`. La lista del comprador y el stock se conservan. La evidencia aislada de PostgreSQL muestra órdenes **3 → 3** y stock del producto **10 → 10**. |

Los conteos de ejemplo corresponden a la [ejecución guardada](SecureShop-Postman-PostgreSQL.md). En una ejecución nueva, muestra el cambio de una orden en el caso 1 y la igualdad antes y después de cada rechazo.

### Mostrar la persistencia y los rechazos en PostgreSQL

Para el **caso 1**, copia el campo `id` de la respuesta 07 y ejecuta esta consulta. Debe mostrar la orden `PENDING` con un ítem.

```powershell
$orden = [guid](Read-Host "UUID de la orden de la respuesta 07")
docker @demo exec -T orders-db psql -U order_app -d order_db -c "SELECT o.id, o.status, o.total, count(i.id) AS items FROM orders o LEFT JOIN order_items i ON i.order_id = o.id WHERE o.id = '$orden'::uuid GROUP BY o.id, o.status, o.total;"
```

Para los **casos 2 y 3**, copia el `product_id` de un ítem en la respuesta 07. Para repetir cada rechazo con **Send**, ejecuta la solicitud **01** o **03** según el rol y guarda el `accessToken` como `admin_token` o `buyer_token` en el entorno local. Configura también `product_id` en ese entorno. Las variables de sesión del Runner son locales a esa ejecución.

```powershell
$producto = [guid](Read-Host "UUID del producto de la respuesta 07")
docker @demo exec -T orders-db psql -U order_app -d order_db -c "SELECT count(*) AS ordenes FROM orders;"
docker @demo exec -T products-db psql -U product_user -d product_db -c "SELECT stock FROM products WHERE id = '$producto'::uuid;"
```

Ejecuta las dos consultas inmediatamente **antes y después** de enviar la **09**. Repite el mismo procedimiento para la **12**. Muestra juntos el código HTTP y los dos resultados de base. El conteo total de Órdenes permite comprobar la ausencia de pedidos nuevos tras el rechazo del administrador. Mantén los tokens fuera de la pantalla y de las capturas.

## 3. Ejecutar PostgreSQL y mostrar los casos 4 y 5

Con el Compose desechable todavía levantado, ejecuta la suite en la misma terminal:

```powershell
Get-Content -Raw order-service/tests/verify_postgres_integrity.py |
    docker @demo exec -T -e VERIFY_DISPOSABLE_STACK=1 orders python -
```

| Caso | Qué mostrar en la salida | Cómo explicarlo |
| --- | --- | --- |
| **4. Aplicar una restricción de PostgreSQL** | `PG-02 PASS · CHECK cantidad · SQLSTATE 23514 · estado anterior preservado` | La prueba intenta insertar una línea con cantidad cero directamente en PostgreSQL. La restricción `CHECK` rechaza el dato y las filas anteriores se conservan. |
| **5. Revertir una transacción ante un fallo** | `PG-13 PASS · SQLSTATE 23514 · cliente=0 orden=0 ítems=0 eventos=0` | La transacción realiza cuatro escrituras válidas y falla al insertar un segundo ítem. Otra conexión comprueba que quedaron cero filas de esa transacción. |

Termina mostrando el resumen **13 pruebas PostgreSQL pasaron**. La [salida completa](postgres-integridad.txt) y el [script de integridad](../order-service/tests/verify_postgres_integrity.py) quedan como referencia.

## 4. Verificar controles adicionales de Órdenes

La siguiente integración usa la demo desechable, crea cuentas y órdenes y aprueba una orden. Usa las contraseñas vigentes del administrador y del recaudador configuradas al iniciar la demo. Ejecuta la prueba sin otras escrituras concurrentes para poder comparar el conteo total de órdenes.

```powershell
$adminPrueba = Read-Host "Contraseña de shop-admin" -AsSecureString
$env:BOOTSTRAP_ADMIN_PASSWORD = [System.Net.NetworkCredential]::new("", $adminPrueba).Password
$recaudadorPrueba = Read-Host "Contraseña de shop-recaudador" -AsSecureString
$env:BOOTSTRAP_REVIEWER_PASSWORD = [System.Net.NetworkCredential]::new("", $recaudadorPrueba).Password
Get-Content -Raw -Encoding utf8 order-service/tests/verify_live.py |
    docker @demo exec -T -e VERIFY_DISPOSABLE_STACK=1 -e VERIFY_DB_STATE=1 `
      -e BOOTSTRAP_ADMIN_PASSWORD -e BOOTSTRAP_REVIEWER_PASSWORD `
      -e ORDERS_TEST_URL=https://127.0.0.1:8001 `
      -e VERIFY_CA_FILE=/run/secrets/internal_ca orders python -
```

La salida debe confirmar que el producto inexistente devuelve `409` y el conteo de PostgreSQL permanece igual, además de aprobar alta, autoasignación denegada y correlación en el evento. El script consulta Órdenes dentro de su contenedor por HTTPS y Órdenes se comunica con Usuarios y Productos.
