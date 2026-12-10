# Matriz de amenazas STRIDE del microservicio de órdenes

El análisis cubre la creación, consulta, aceptación y rechazo de órdenes. Incluye las solicitudes HTTP a Órdenes, las comunicaciones con Usuarios y Productos y la persistencia en PostgreSQL. Los activos principales son la identidad del comprador, los datos del cliente y la empresa, los precios, el stock y el historial de decisiones. [Categorías STRIDE de Microsoft](https://learn.microsoft.com/en-us/azure/security/develop/threat-modeling-tool-threats)

## Evaluación del riesgo

La **probabilidad (P)** va de 1, muy poco probable, a 5, muy probable. El **impacto (I)** va de 1, menor, a 5, crítico para el negocio. Las puntuaciones son estimaciones iniciales antes de aplicar los controles. El nivel se obtiene multiplicando `P × I`.

| P × I | Nivel |
| --- | --- |
| 1–4 | Bajo |
| 5–9 | Medio |
| 10–16 | Alto |
| 17–25 | Crítico |

## Matriz STRIDE

| STRIDE | Amenaza | Escenario en Order Service | CWE | Control de seguridad propuesto | Probabilidad (1–5) | Impacto (1–5) | Riesgo (P × I) | Evidencia esperada |
| --- | --- | --- | --- | --- | ---: | ---: | --- | --- |
| **S — Spoofing** | Suplantación de identidad | Se reutiliza un JWT robado para crear una orden a nombre de otro cliente. | [CWE-294](https://cwe.mitre.org/data/definitions/294.html) | Validar el JWT en Usuarios mediante `/auth/me` y obtener de ahí la identidad del comprador. Aplicar expiración corta, revocación y transporte seguro. Mantener los tokens fuera de los registros. | 3 | 4 | **12 — Alto** | Con una cuenta de prueba, una solicitud con su JWT revocado devuelve `401` y no crea una orden. |
| **T — Tampering** | Manipulación de datos | Una solicitud de creación contiene un precio de `0`, un total alterado o una cantidad inválida. | [CWE-602](https://cwe.mitre.org/data/definitions/602.html) | Validar en la API un esquema que admita solo `productId` y `cantidad` por línea. Exigir cantidades enteras positivas, comprobar disponibilidad en Productos y calcular los importes en el servidor con el precio del catálogo. Proteger cantidades y precios con restricciones en la BD de Órdenes. | 4 | 5 | **20 — Crítico** | La API rechaza campos de precio o total enviados por el cliente y cantidades inválidas. Con una solicitud válida, el total coincide con la suma de precio por cantidad de cada línea. |
| **R — Repudiation** | Repudio | Un cliente niega haber creado una orden o el recaudador niega haberla aceptado o rechazado. La aplicación carece de un registro suficiente de la acción. | [CWE-778](https://cwe.mitre.org/data/definitions/778.html) | Registrar acción, actor, orden, fecha y resultado. Para aceptación y rechazo, guardar la transición de estado. Restringir el acceso y la modificación de los registros de auditoría. | 3 | 3 | **9 — Medio** | Una orden de prueba y su decisión dejan eventos con el ID de la orden, los actores y la fecha. |
| **I — Information Disclosure** | Divulgación de información | Un cliente solicita el identificador de una orden ajena y obtiene datos del comprador o del pedido. | [CWE-639](https://cwe.mitre.org/data/definitions/639.html) | Consultar las órdenes del cliente por ID de orden **e ID del comprador autenticado**, con parámetros enlazados. Restringir la bandeja del recaudador a las órdenes que debe revisar y a los campos necesarios. | 4 | 4 | **16 — Alto** | Con dos cuentas de prueba, el propietario obtiene `200` para su orden y el otro cliente recibe `404` sin datos de esa orden. |
| **D — Denial of Service** | Denegación de servicio | Las solicitudes repetidas o con demasiadas líneas agotan las conexiones de Órdenes y sobrecargan las consultas a Usuarios y Productos. | [CWE-770](https://cwe.mitre.org/data/definitions/770.html) | Limitar la tasa de solicitudes, el tamaño del cuerpo y las líneas por orden. Limitar la concurrencia y el tiempo de espera en las llamadas a otros servicios. | 4 | 5 | **20 — Crítico** | Una prueba acotada supera el límite configurado y recibe `429`. Una solicitud que excede el máximo de líneas se rechaza antes de consultar Productos. |
| **E — Elevation of Privilege** | Elevación de privilegios | Un cliente ejecuta una operación reservada al recaudador. Otra variante ocurre si una cuenta `ADMIN` puede comprar por tener además `CLIENTE`. | [CWE-863](https://cwe.mitre.org/data/definitions/863.html) | Comprobar los roles vigentes en cada operación protegida. Permitir crear a `CLIENTE` y denegar explícitamente si la cuenta tiene `ADMIN`. Reservar las decisiones sobre órdenes pendientes a `RECAUDADOR`. | 3 | 5 | **15 — Alto** | El cliente intenta decidir una orden y recibe `403`. `ADMIN` y `ADMIN` + `CLIENTE` reciben `403` al intentar crearla. `RECAUDADOR` puede decidir sobre una orden pendiente. |

## Controles adicionales del flujo de órdenes

- **Existencia del cliente y del producto.** La identidad de la sesión y el catálogo se consultan a través de la API. Al crear una orden, la API valida en Usuarios que el comprador esté activo, comprueba su perfil local y consulta Productos para confirmar que cada artículo existe, está activo y tiene stock suficiente. Las claves foráneas de la BD de Órdenes mantienen la relación local entre cliente, orden y detalle. La evidencia esperada es que un cliente sin perfil local o una línea con producto inexistente impidan registrar la orden.
- **Consultas parametrizadas.** Validar `user_id`, `order_id` y `product_id` como UUID y enlazarlos como parámetros del ORM o de la consulta SQL. Verificar por revisión de código que los valores se pasen por separado del texto SQL. Comprobar además que un ID mal formado se rechace en la API. [CWE-89](https://cwe.mitre.org/data/definitions/89.html)
- **Stock y concurrencia.** Comprobar el stock al crear la orden y volver a comprobarlo antes del descuento. Ejecutar el descuento en una transacción del servicio de Productos y usar el ID de la orden para evitar descuentos repetidos. La evidencia esperada es que dos intentos de aceptar la misma orden descuenten el stock una sola vez. [CWE-362](https://cwe.mitre.org/data/definitions/362.html)

La comprobación de firma, expiración y estado de sesión permite rechazar JWT inválidos, vencidos o revocados. Un JWT robado que sigue vigente todavía puede reutilizarse. El transporte seguro y la protección del token reducen su exposición, mientras que la expiración y la revocación limitan el tiempo disponible para reutilizarlo. [CWE-294](https://cwe.mitre.org/data/definitions/294.html)

Consulta [el servicio de Órdenes](order-service/README.md) para ver cómo arrancar la aplicación y [los resultados](RESULTADOS_VERIFICACION.md#verificación-del-compose-con-órdenes) para reproducir la verificación de los controles.
