# Gateway de SecureShop

Traefik centraliza las APIs en **https://127.0.0.1:8088/docs/**. Swagger permite seleccionar Usuarios, Productos u Órdenes y ejecutar sus operaciones sin cambiar `/api/v1/...`. Los JWT se siguen verificando en los servicios.

## Contrato de rutas

| Ruta pública | Destino |
| --- | --- |
| `/` | Redirección a `/docs/` |
| `/docs`, `/docs/…`, `/docs-json` | Swagger de Usuarios con selector de APIs |
| `/docs/products/openapi.json` | OpenAPI de Productos |
| `/docs/orders/openapi.json`, `/openapi.json` | OpenAPI de Órdenes |
| `/api/v1/auth`, `/users`, `/roles`, `/user-roles` | Usuarios; cada recurso comienza por `/api/v1` |
| `/api/v1/products`, `/categories`, `/product-categories` | Productos; cada recurso comienza por `/api/v1` |
| `/api/v1/orders`, `/customers`, `/catalog`, `/session`, `/admin` | Órdenes; cada recurso comienza por `/api/v1` |
| `/api/v1/health`, `/api/v1/health/products`, `/health` | Salud de Usuarios, Productos y Órdenes, respectivamente |

Las demás rutas, incluidas `/internal/orders/...`, devuelven `404`. Los códigos y cuerpos de los servicios se conservan. El gateway agrega `413` por cuerpos superiores a 16 KiB, `429` por cuota y `502`/`504` por errores de conexión o espera. No se configura middleware de reintentos, para evitar repetir escrituras.

## Arranque

1. Completar `.env` desde `.env.example` y generar los certificados si no existen: `./order-service/New-ComposeTls.ps1` en Windows o `sh order-service/New-ComposeTls.sh` en Linux. El [README raíz](../README.md#arranque-reproducible) contiene los requisitos y comandos para ambos sistemas.
2. Ejecutar `docker compose up -d --build --wait` desde la raíz.
3. Confiar en `.tls/ca.crt` en el navegador y abrir `https://127.0.0.1:8088/docs/`.

Traefik presenta su propio certificado, válido para `localhost` y `127.0.0.1`. Al reenviar por HTTPS, verifica la CA interna y el nombre de cada destino (`users`, `products` y `orders`). La clave privada de cada API se monta en su propio contenedor. Las llamadas entre microservicios conservan sus destinos directos por HTTPS.

Solo el gateway publica un puerto. `GATEWAY_PORT` cambia el puerto del host. `GATEWAY_IP` (predeterminado `172.30.98.10`) identifica el único proxy de confianza para Express y Uvicorn. Debe pertenecer a `GATEWAY_SUBNET` (predeterminado `172.30.98.0/24`); si esa red coincide con una VPN o red local, cambiar ambos valores antes de arrancar. No usar `*` como proxy de confianza. Traefik no confía en encabezados reenviados por clientes externos y elimina encabezados de identidad internos recibidos por las rutas públicas.

Si ya había contenedores con la red anterior, detenerlos con `docker compose down` antes de recrearla; se conservan los volúmenes. No usar `--volumes` sobre datos que se quieran conservar.

Para utilizar las URLs independientes del plan manual anterior, habilitar `compose.direct.yaml` explícitamente. Esto publica las APIs adicionalmente en loopback para diagnóstico; el arranque predeterminado pasa por el gateway.

## Actualizar los certificados

Si ya tienes `.tls/ca.crt` y conservas la clave privada de esa CA, emite los pares pendientes de Órdenes y Traefik con la misma CA. El generador conserva los certificados de Usuarios y Productos.

```powershell
./order-service/New-ComposeTls.ps1 -CaKeyFile 'C:/ruta/privada/ca.key'
```

```sh
sh order-service/New-ComposeTls.sh .tls /ruta/privada/ca.key
```

Si perdiste la clave de firma, prepara una CA nueva y los cuatro pares en un directorio aparte con `-OutputDirectory` (PowerShell) o el primer argumento (Linux). Para conservar la nueva clave de firma, indica además una ruta nueva y privada fuera del repositorio con `-CaKeyFile` o el segundo argumento. OpenSSL pedirá una contraseña para protegerla.

Respalda `.tls`, detén las cuatro APIs y sustituye el juego de certificados completo. Importa el nuevo `ca.crt` en el almacén de confianza del usuario. Aplica los certificados y cambios de configuración con `docker compose up -d --build --force-recreate --no-deps --wait users products orders gateway` sobre el Compose ya inicializado. Las bases y sus volúmenes quedan disponibles durante la actualización.

## Verificación

```powershell
docker compose config --quiet
docker compose logs --tail 50 gateway
python order-service/tests/verify_local_swagger.py
```

La última comprobación no modifica datos: verifica los tres esquemas, JWT obligatorio, salud y bloqueo de rutas internas. Para comprobar compra, privacidad, roles y decisiones sobre un Compose desechable:

Las imágenes de las APIs usan Python 3.12. En la comprobación actual los scripts HTTP también pasaron con Python 3.14 y los certificados recién generados, que incluyen AKI/SKI. Si un certificado previo falla con `Missing Authority Key Identifier`, rótalo siguiendo la guía de Órdenes, sin desactivar la verificación TLS. [Resultados actuales](../RESULTADOS_VERIFICACION.md).

```powershell
$env:VERIFY_DISPOSABLE_STACK = '1'
# Configurar BOOTSTRAP_ADMIN_PASSWORD y BOOTSTRAP_REVIEWER_PASSWORD en esta terminal.
python order-service/tests/verify_live.py
```

`GATEWAY_TEST_URL` permite cambiar el destino de la prueba Swagger; `ORDERS_TEST_URL` cambia el del flujo. Ambos usan por defecto HTTPS en `GATEWAY_PORT` (8088). La CA se lee de `.tls/ca.crt`; para Swagger se puede indicar otro archivo con `GATEWAY_CA_FILE`. El ping interno de Traefik comprueba el proceso; las comprobaciones de salud y el flujo verifican sus dependencias. Los logs omiten encabezados, cuerpos y parámetros de URL.
