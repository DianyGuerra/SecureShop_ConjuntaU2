# SecureShop · Evaluación Conjunta U2

SecureShop integra Usuarios, Productos y Órdenes. Órdenes registra un comprobante con los datos de facturación, calcula los importes con precios de catálogo y conserva el historial de decisiones del recaudador.

## Integrantes

- Diany Guerra ([DianyGuerra](https://github.com/DianyGuerra)).
- Paul Sebastián Moreno Navarrete ([PaulMoreno21](https://github.com/PaulMoreno21)).

La descripción de los aportes individuales queda pendiente de confirmación por el equipo.

## Arranque reproducible

Desde PowerShell, con Docker Desktop y OpenSSL disponibles:

1. Copia `.env.example` a `.env` y completa las variables vacías con valores distintos para el entorno de demostración. `openssl rand -hex 32` genera un valor para cada secreto. Las contraseñas de arranque corresponden a `shop-admin` y `shop-recaudador`.
2. Ejecuta `./order-service/New-ComposeTls.ps1` para generar la CA y los certificados locales.
3. Ejecuta `docker compose up -d --build --wait`. Compose arranca las tres bases. `users-init` prepara las cuentas y roles de prueba, `orders-init` prepara el esquema y la cuenta de ejecución de Órdenes, y Productos carga el catálogo de ejemplo con `ENABLE_PRODUCT_SEED=true`.
4. Abre [Swagger de Usuarios](https://127.0.0.1:3001/docs), [Swagger de Productos](https://127.0.0.1:8000/docs) y [Swagger de Órdenes](http://127.0.0.1:8001/docs). Los Swagger HTTPS usan la CA local documentada en el [README de Órdenes](order-service/README.md).

## Demostración y verificaciones

- [Plan de pruebas de seguridad](PLAN_PRUEBAS_SEGURIDAD.md) con la secuencia manual, cuerpos de ejemplo, estados esperados y consultas de evidencia.
- [Matriz STRIDE](STRIDE_ORDER_SERVICE.md) y [resultados registrados](RESULTADOS_VERIFICACION.md).
- `python order-service/tests/verify_local_swagger.py` comprueba la documentación de las tres APIs y el requisito de JWT en sus rutas protegidas.
- La [seed de Órdenes](order-service/README.md#seed-de-órdenes-para-la-demo) prepara al comprador de prueba y dos órdenes pendientes por la API después de que estén listos Usuarios y Productos. Las mismas dos órdenes se recuperan en cada ejecución.
- En un Compose desechable, [verify_live.py](order-service/tests/verify_live.py) verifica alta, roles, autorización, inventario, auditoría y revocación.
- Pruebas locales de desarrollo: `python -m unittest discover -s tests -p test_orders.py` en `order-service`, `python -m pytest tests -q` en `product-service` y `npm test` en `ms-users-nestjs`.

## Estado de la entrega

La matriz documenta 18 amenazas, tres por cada categoría STRIDE, en los tres microservicios. La [suite de integridad](RESULTADOS_VERIFICACION.md#integridad-y-reversión-en-postgresql) ejecutó 13 verificaciones directas en PostgreSQL, incluida una reversión observada desde una conexión independiente. La [salida de PostgreSQL](evidencias/postgres-integridad.txt) acompaña el código de prueba. El Compose actual publica las APIs directamente en la interfaz local. El diagrama de la evaluación muestra un API gateway.

Los valores de ejemplo se mantienen en `.env.example`. Los archivos `.env`, las claves TLS y los volúmenes locales se generan en cada entorno.
