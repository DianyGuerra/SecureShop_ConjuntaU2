# Integración JWT de SecureShop

Esta guía describe la integración vigente con Traefik y HTTPS. El [README raíz](../README.md#arranque-reproducible) contiene los requisitos y el procedimiento completo para Windows y Linux. No requiere rutas personales ni ejecutar las APIs fuera de Docker.

## Arranque desde cero

1. Clona el repositorio y entra en su raíz.
2. Copia `.env.example` a `.env` y completa todas las variables vacías con valores diferentes.
3. Genera la CA y los cuatro pares TLS con el script de tu sistema indicado en el README.
4. Ejecuta `docker compose up -d --build --wait`.
5. Abre [Swagger](https://127.0.0.1:8088/docs/) y confía únicamente en el certificado público `.tls/ca.crt`.

El Compose raíz inicia las tres APIs, sus tres bases y Traefik. `users-init` prepara cuentas y roles; `orders-init` prepara el esquema y el rol limitado de Órdenes; Productos carga el catálogo de ejemplo. La seed de Órdenes se ejecuta después, explícitamente, como indica su [guía](../order-service/README.md#seed-de-órdenes-para-la-demo).

## Arranque con bases existentes

Conserva el `.env` asociado a los volúmenes y sus contraseñas. Si vienes de los certificados antiguos, completa o rota el juego TLS antes de arrancar. [Actualización de certificados](../README.md#actualizar-una-instalación-existente).

```sh
docker compose up -d --build --wait
docker compose ps
```

Cambiar una contraseña en `.env` no modifica una base ya inicializada. No ejecutes el seed antiguo de Usuarios sobre datos que quieras conservar: puede restablecer cuentas de práctica. No uses `down --volumes` para un reinicio normal.

## Comunicación y contrato

| Interacción | Comportamiento |
| --- | --- |
| Navegador → Traefik | HTTPS en 8088; solo este puerto se publica por defecto. |
| Traefik → APIs | HTTPS con CA y nombre de servicio verificados para users, products y orders. |
| Productos/Órdenes → Usuarios | Consulta de identidad y roles actuales en /api/v1/auth/me. No comparten el secreto JWT con Usuarios. |
| Órdenes → Productos | Cotización y asignación internas protegidas por una clave exclusiva y TLS. |

Usuarios valida firma HS256, issuer, audience, expiración, estado de la cuenta y versión de sesión. Consulta los roles activos en cada solicitud. Productos y Órdenes validan la respuesta de identidad y aplican sus propias reglas de acceso. El JWT no fija los roles vigentes ni basta por sí solo para autorizar una orden ajena.

Ejemplo de respuesta de `/api/v1/auth/me` (UUID ilustrativo):

```json
{
  "userId": "ddab9f19-7443-4d23-a921-17371e9e187f",
  "username": "shop-admin",
  "email": "admin@example.test",
  "roles": ["ADMIN"]
}
```

## Comprobación de arranque e integración

Desde la raíz, Windows usa `curl.exe` y Linux `curl`:

```sh
curl --cacert .tls/ca.crt https://127.0.0.1:8088/api/v1/health
curl --cacert .tls/ca.crt https://127.0.0.1:8088/api/v1/health/products
curl --cacert .tls/ca.crt https://127.0.0.1:8088/health
```

En Swagger selecciona Usuarios y ejecuta `POST /api/v1/auth/login` con `identifier: shop-admin` y la contraseña `BOOTSTRAP_ADMIN_PASSWORD` de tu `.env`. Copia `accessToken` en **Authorize**, sin anteponer Bearer. Selecciona Productos, autoriza y consulta `GET /api/v1/products/`. Selecciona Órdenes y autoriza también si es necesario.

Las cuentas del Compose actual son `shop-admin` y `shop-recaudador`; sus claves se configuran en `.env`. No se supone que existan las cuentas del taller antiguo. Para comprar, registra un cliente y asígnale CLIENTE mediante el [flujo de demostración](PLAN_PRUEBAS_SEGURIDAD.md).

## Permisos y errores

| Operación | Autorización |
| --- | --- |
| Consultar productos | ADMIN, OPERADOR o CLIENTE. |
| Crear/actualizar productos | ADMIN u OPERADOR. |
| Eliminar productos | ADMIN. |
| Crear una orden | CLIENTE sin ADMIN ni RECAUDADOR. |
| Leer una orden | Su comprador; el recaudador solo dentro de su bandeja. |
| Aprobar/rechazar | RECAUDADOR sin ADMIN. |

`401` indica sesión inválida/ausente; `403`, rol insuficiente; `404`, recurso fuera de alcance; `409`, conflicto de estado o stock; `422`, entrada inválida. Un contrato inválido de la dependencia produce `502`; la indisponibilidad produce `503`. El gateway también puede responder `502`/`504` ante un fallo del backend. Los límites producen `408`, `413` o `429` según el control.

## Pruebas automatizadas

La [suite STRIDE](../PRUEBAS_STRIDE.md) se ejecuta sin bases ni credenciales:

```sh
docker compose -f compose.stride.yaml up --build --abort-on-container-failure
```

Con Python 3.12 y el Compose integrado disponible, `python order-service/tests/verify_local_swagger.py` comprueba Swagger, salud y JWT sin modificar datos. El flujo `verify_live.py` crea cuentas, órdenes y movimientos de inventario: úsalo solo en una instancia desechable y con las variables del [plan](PLAN_PRUEBAS_SEGURIDAD.md#flujo-automatizado-alternativo).

Para ejecutar pruebas locales de desarrollo consulta los README de [Usuarios](../ms-users-nestjs/README.md) y [Productos](../product-service/README.md). Sus suites con persistencia/transporte sustituidos no acreditan conectividad real. El [informe de resultados](../RESULTADOS_VERIFICACION.md) contiene únicamente la verificación actual.
