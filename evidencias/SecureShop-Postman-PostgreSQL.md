# Informe de pruebas de SecureShop

Las pruebas se ejecutaron en un entorno desechable de Docker Compose, mediante el gateway HTTPS con la CA local y PostgreSQL 16.15.

## Resultados de Postman

La colección completa registró **14 pruebas aprobadas, ninguna fallida y ningún error**.

| Caso | Resultado |
| --- | --- |
| Inicio de sesión y roles | Las sesiones del administrador y del comprador respondieron `200`. Se confirmaron los roles `ADMIN` y `CLIENTE`. |
| Creación de una orden válida | La solicitud 07 respondió `201` y la solicitud 08 confirmó que la orden figuraba en la lista del comprador. |
| Rechazo por autorización | La solicitud 09 respondió `403` al intento del administrador. Las solicitudes 10 y 11 comprobaron que la lista visible del comprador y el stock se conservaron. |
| Rechazo de datos inválidos | La solicitud 12 respondió `422` para una cantidad cero. Las solicitudes 13 y 14 comprobaron que la lista visible del comprador y el stock se conservaron. |

La creación válida agregó una orden a la base de demostración.

## Comprobación directa de los rechazos en PostgreSQL

En una ejecución de evidencia se repitieron por separado los dos rechazos. Se consultaron las tablas de Órdenes y el stock de Productos inmediatamente antes y después de cada solicitud.

| Caso | HTTP | Órdenes antes → después | Ítems antes → después | Eventos antes → después | Stock del producto antes → después |
| --- | --- | --- | --- | --- | --- |
| Administrador con pedido válido | `403` | 3 → 3 | 3 → 3 | 3 → 3 | 10 → 10 |
| Comprador con cantidad cero | `422` | 3 → 3 | 3 → 3 | 3 → 3 | 10 → 10 |

En ambos casos se comparó también el stock del catálogo y se mantuvo sin cambios.

## Resultados de integridad en PostgreSQL

La suite se ejecutó con el rol de aplicación `order_runtime`. Pasaron **13 de 13 pruebas**. El número de órdenes de la demo permaneció en **3 antes y 3 después** de la suite.

```text
PG-01 PASS | escritura válida | cliente=1 orden=1 ítem=1 evento=1
PG-02 PASS | CHECK cantidad | SQLSTATE 23514 | estado anterior preservado
PG-03 PASS | CHECK precio unitario | SQLSTATE 23514 | estado anterior preservado
PG-04 PASS | CHECK subtotal | SQLSTATE 23514 | estado anterior preservado
PG-05 PASS | CHECK total | SQLSTATE 23514 | estado anterior preservado
PG-06 PASS | CHECK estado | SQLSTATE 23514 | estado anterior preservado
PG-07 PASS | NOT NULL cantidad | SQLSTATE 23502 | estado anterior preservado
PG-08 PASS | UNIQUE producto por orden | SQLSTATE 23505 | estado anterior preservado
PG-09 PASS | FK ítem a orden | SQLSTATE 23503 | estado anterior preservado
PG-10 PASS | FK orden a cliente | SQLSTATE 23503 | estado anterior preservado
PG-11 PASS | PK orden | SQLSTATE 23505 | estado anterior preservado
PG-12 PASS | auditoría de solo inserción | SQLSTATE 42501 | estado anterior preservado
PG-13 PASS | reversión completa | SQLSTATE 23514 | cliente=0 orden=0 ítems=0 eventos=0
13 pruebas PostgreSQL pasaron. Ninguna fila sintética quedó persistida.
```

PG-02 demuestra el rechazo de una cantidad inválida mediante una restricción `CHECK`. PG-13 provoca un fallo después de varias escrituras y comprueba desde otra conexión que se revirtieron los registros de esa transacción.

## Verificaciones complementarias de Órdenes

La prueba [verify_live.py](../order-service/tests/verify_live.py) se ejecutó contra los servicios reales del Compose desechable, con HTTPS y verificación de la CA. Se conectó directamente a Órdenes dentro de su contenedor y este consultó a Usuarios y Productos. La ejecución aprobó los siguientes controles:

- El alta administrativa devolvió únicamente `id` y `username`, sin contraseña ni hash.
- El intento de un administrador de asignarse el rol de cliente recibió `403`.
- Un producto inexistente recibió `409`; la lista de órdenes del comprador y el conteo total de órdenes en PostgreSQL permanecieron iguales antes y después.
- Una creación con `X-Request-Id` devolvió el mismo identificador en la respuesta y lo guardó en el evento `CREATED`, consultado por la API.
- También pasaron el control de propiedad, los roles, la aprobación, el rechazo, la actualización del stock y la revocación de sesión.

La ejecución crea cuentas y órdenes de prueba y aprueba una orden en la base desechable. Con `VERIFY_DB_STATE=1` compara directamente el conteo total de órdenes en PostgreSQL antes y después del rechazo por producto inexistente. Esa comparación requiere que no se creen órdenes concurrentemente durante la prueba.

La suite de regresión de Órdenes aprobó **10 pruebas** con dependencias simuladas. En ella, una caída simulada de Usuarios produce `503` y la lista de órdenes permanece vacía. La propagación del identificador a Usuarios y Productos también se comprueba con esos transportes simulados. La suite STRIDE aprobó **18 pruebas** en sus tres contenedores.

La [guía de demostración](DEMO_CINCO_CASOS.md) contiene los pasos para repetir las pruebas y mostrar los cinco casos.
