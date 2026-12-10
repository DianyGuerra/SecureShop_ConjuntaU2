# Pruebas unitarias de los 18 casos STRIDE

El foco de la suite es proteger las órdenes y las dependencias que determinan su identidad, inventario y autorización. La suite identifica cada prueba con el ID de la [matriz STRIDE](STRIDE_ORDER_SERVICE.md). Invoca las funciones, esquemas, guardas y servicios reales; sustituye persistencia y transporte cuando corresponde. No inicia las APIs ni conecta a PostgreSQL. No necesita `.env`, certificados o cuentas de demostración.

Cada prueba muestra en español el ID y la amenaza, qué verifica, la entrada y el resultado esperado. El resultado `APROBADA`, `FALLIDA` o `ERROR` depende de las aserciones ejecutadas. Si hay un fallo se conserva el detalle del error y el comando termina con código distinto de cero.

Ejemplo de salida:

```text
T1 — Manipulación de precios y cantidades
Qué verifica: el comprador no puede imponer precios ni totales.
Entrada: precio o total ajeno al catálogo, cantidades inválidas y orden vacía.
Resultado esperado: rechazo de entradas inválidas; 3 × USD 0,10 = USD 0,30.
... APROBADA
```

## Ejecutar en Windows o Linux

Desde la raíz del repositorio, con Docker iniciado:

```sh
docker compose -f compose.stride.yaml up --build --abort-on-container-failure
```

El proyecto de pruebas se llama `secureshop-stride`, no publica puertos y no monta volúmenes de las bases. La primera construcción descarga dependencias. Los tres contenedores deben terminar con código cero: 11 pruebas de Órdenes, 3 de Productos y 4 de Usuarios. El comando devuelve un error si falla alguno.

```sh
docker compose -f compose.stride.yaml ps -a
docker compose -f compose.stride.yaml logs --no-color
docker compose -f compose.stride.yaml down
```

Para ejecutar solo un servicio:

```sh
docker compose -f compose.stride.yaml run --rm --build orders-tests
docker compose -f compose.stride.yaml run --rm --build products-tests
docker compose -f compose.stride.yaml run --rm --build users-tests
```

## Cobertura y relación con Órdenes

| ID | Servicio probado | Aserción principal | Relación con Órdenes |
| --- | --- | --- | --- |
| S1 | Usuarios | Una versión de sesión revocada o una cuenta desactivada se rechaza; la identidad vigente se acepta. | Órdenes depende de Usuarios para impedir compras o consultas con una sesión revocada. |
| S2 | Productos | La clave interna ausente o incorrecta devuelve 403; la clave correcta permite continuar. | La identidad del servicio protege las asignaciones asociadas a los UUID de las órdenes. |
| S3 | Órdenes | Los clientes exigen certificado y nombre válidos, tienen límites de conexión/espera y rechazan destinos remotos HTTP. | Órdenes necesita respuestas de identidad y catálogo provenientes del servidor auténtico. |
| T1 | Órdenes | Precio/total enviados por el cliente y cantidades inválidas se rechazan; el precio de catálogo se calcula con Decimal. | Protege directamente los ítems e importes del comprobante. |
| T2 | Órdenes | Los UUID de orden y comprador se pasan como parámetros y no se interpolan en SQL. | Protege las consultas locales por orden y propietario. |
| T3 | Productos | Una asignación repetida no vuelve a tocar el stock; cambiar el detalle produce 409 y la consulta de descuento pide bloqueo. | La aprobación de Órdenes necesita que la dependencia no duplique el descuento. |
| R1 | Órdenes | La decisión genera un evento con actor, orden y transición, además de fecha de decisión. | Atribuye las decisiones sobre el pedido a su actor. |
| R2 | Órdenes | El inicializador provisiona lectura/inserción de eventos, revoca permisos previos, define el trigger y evita un rol de ejecución superusuario. | Protege la evidencia persistida en la base de Órdenes. |
| R3 | Órdenes | Una respuesta perdida conserva APPROVING y su evento; el reintento usa la misma orden y cantidades y recupera APPROVED. | Relaciona el estado del pedido con una asignación cuyo resultado se perdió. |
| I1 | Órdenes | Detalle e historial filtran por el propietario autenticado y devuelven 404 sin revelar datos fuera de alcance. | Evita revelar facturación e historial de otro comprador. |
| I2 | Órdenes | La consulta de revisión admite solo estados abiertos y su esquema omite datos personales. | Limita la información del pedido que necesita el recaudador. |
| I3 | Usuarios | La serialización de una entidad que contiene un hash lo elimina de la respuesta. | Usuarios protege las credenciales de compradores; esta prueba no ejecuta la proyección del alta en Órdenes. |
| D1 | Usuarios | Dos IP reenviadas válidas tienen cuotas distintas; HTTP, claves inválidas y emisores no autorizados no seleccionan la cuota reenviada. | Evita que las consultas de identidad de un comprador bloqueen a los demás al pasar por Órdenes. |
| D2 | Órdenes | Un cuerpo excesivo devuelve 413 antes de ejecutar la aplicación y libera el cupo de recepción. | Protege la capacidad de Órdenes antes de procesar una solicitud. |
| D3 | Órdenes | Los errores de conexión o timeout producen 503 sin revelar detalles del transporte. | Controla cómo Órdenes responde cuando sus dependencias fallan. |
| E1 | Órdenes | ADMIN + CLIENTE no compra y CLIENTE no decide; los roles permitidos sí pasan. | Protege las operaciones de compra y decisión de Órdenes. |
| E2 | Productos | CLIENTE no escribe ni elimina; OPERADOR escribe pero no elimina; ADMIN tiene los permisos administrativos. | El catálogo autorizado es la fuente de precios y existencias que consume Órdenes. |
| E3 | Usuarios | La guarda exige ADMIN y el controlador rechaza altas/bajas de roles propios sin invocar persistencia. | Los roles de Usuarios determinan la autoridad aceptada por Órdenes; esta prueba no ejecuta su endpoint de autoasignación. |

Archivos: [Órdenes](order-service/tests/test_stride.py), [Productos](product-service/tests/test_stride.py), [Usuarios](ms-users-nestjs/src/stride.security.spec.ts).

## Resultado registrado

El 10 de diciembre de 2026 pasaron los 18 casos. También pasó la comprobación `tsc --noEmit` de Usuarios y la suite completa de Órdenes: 19 pruebas, incluidas las 11 nuevas. [Salida de la suite STRIDE](evidencias/stride-unitarias.txt). La regresión de Órdenes emitió una advertencia de deprecación del adaptador TestClient de Starlette; no hubo errores.

## Límites de las pruebas unitarias

Una prueba con dependencias sustituidas demuestra las decisiones del código, no el comportamiento del sistema desplegado. En particular:

- **S3:** no realiza un handshake TLS real. La comprobación de CA y nombre en red sigue en el plan de seguridad y la verificación del gateway.
- **T3:** simula la violación de unicidad que produce PostgreSQL; no reproduce carreras entre conexiones reales. `verify_inventory.py` conserva esa responsabilidad.
- **R2:** verifica el contrato del inicializador, no concede ni intenta vulnerar privilegios reales. PG-12 de `verify_postgres_integrity.py` demuestra la denegación efectiva en PostgreSQL.
- **T1/T2:** estas pruebas no sustituyen las restricciones ni la revisión de todas las consultas de los tres servicios.
- **D1/D2/D3:** no son pruebas de carga. Las suites existentes complementan D2 con cuotas, cuerpos lentos y concurrencia.

Las pruebas previas se conservan. Esta suite añade trazabilidad a los 18 escenarios sin presentar los dobles de prueba como evidencia de integración real.
