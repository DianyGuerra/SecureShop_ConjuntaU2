# Microservicio de Productos

Productos administra el catálogo y el inventario que consume Órdenes. El [README raíz](../README.md#arranque-reproducible) es el procedimiento de instalación para Windows y Linux: incluye clonado, variables, certificados y arranque de todos los servicios.

## Ejecución integrada

Después de preparar `.env` y los nueve archivos TLS desde la raíz:

```sh
docker compose up -d --build --wait
docker compose ps
```

Abre [Swagger del gateway](https://127.0.0.1:8088/docs/) y selecciona **Productos**. Las rutas públicas empiezan por `/api/v1/products`, `/api/v1/categories` y `/api/v1/product-categories`. Los CRUD exigen un JWT emitido por Usuarios.

El gateway verifica el certificado de Productos. Productos verifica la identidad mediante HTTPS en Usuarios, con la CA interna y sus roles vigentes. El Compose raíz configura conexión PostgreSQL, clave interna de inventario, integración de identidad y catálogo de ejemplo; no hace falta crear un `.env` dentro de esta carpeta para ese arranque.

## Identidad y permisos

Inicia sesión en Usuarios a través de Swagger. Usa `shop-admin` y el valor de `BOOTSTRAP_ADMIN_PASSWORD` para administrar el catálogo, o un comprador con CLIENTE para consultar. Pega solo el accessToken en **Authorize**.

| Recurso | Lectura | Escritura | Eliminación |
| --- | --- | --- | --- |
| Productos | ADMIN, OPERADOR, CLIENTE | ADMIN, OPERADOR | ADMIN |
| Categorías | ADMIN, OPERADOR, CLIENTE | ADMIN | ADMIN |
| Producto-categoría | ADMIN, OPERADOR, CLIENTE | ADMIN, OPERADOR | ADMIN, OPERADOR |

Ejemplo de producto para una cuenta autorizada:

```json
{"sku":"DEMO-UNICO-001","nombre":"Producto de prueba","precio_venta":19.90,"stock":12,"stock_minimo":2}
```

Usa un SKU distinto por alta. Órdenes obtiene el precio del catálogo y conserva el aplicado en el detalle del pedido.

## Salud y catálogo inicial

La salud pública se consulta en `https://127.0.0.1:8088/api/v1/health/products`. El esquema está en `/docs/products/openapi.json`. La variable raíz `ENABLE_PRODUCT_SEED` controla el seed; se activa por defecto en Compose. Para una base reutilizada cuyo catálogo no quieras sembrar, configura `ENABLE_PRODUCT_SEED=false`.

Las rutas `/internal/orders` son para Órdenes: exigen la clave interna y no se publican mediante Traefik. La asignación usa el UUID del pedido para evitar un doble descuento.

## Diagnóstico

Desde la raíz:

```sh
docker compose logs --tail 100 products users
docker compose exec products-db psql -U product_user -d product_db
```

En psql, `\dt` lista tablas y `\q` sale. Los comandos corresponden al Compose raíz, cuyas bases no publican puertos en el host.

Para diagnóstico opcional, `docker compose -f compose.yaml -f compose.direct.yaml up -d --build --wait` publica también Productos en `https://127.0.0.1:8000/docs`. Ese acceso sigue usando HTTPS y no sustituye el gateway predeterminado.

## Pruebas

Desde la raíz, prueba unitaria STRIDE de Productos sin base ni API:

```sh
docker compose -f compose.stride.yaml run --rm --build products-tests
```

Para la suite completa de desarrollo, con Python 3.12 y un entorno virtual, desde esta carpeta:

```sh
python -m pip install -r requirements-dev.txt
python -m pytest tests -q
```

La suite real exige opt-in y su propia preparación; no está habilitada por defecto. Los Compose locales de esta carpeta y `example.env.dist` sirven para desarrollo separado y no deben confundirse con el Compose raíz. [Integración JWT](../docs/GUIA_INTEGRACION_JWT.md) · [Plan de seguridad](../docs/PLAN_PRUEBAS_SEGURIDAD.md) · [Resultados](../RESULTADOS_VERIFICACION.md)
