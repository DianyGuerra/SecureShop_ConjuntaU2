# Resultados de la verificación actual

Este informe contiene únicamente la comprobación actual del código de esta rama. El [README raíz](README.md#arranque-reproducible) es el procedimiento de instalación; las pruebas se ejecutaron sobre una copia de los archivos versionados, con credenciales generadas, certificados nuevos y volúmenes vacíos.

## Arranque reproducible con TLS

| Comprobación ejecutada | Resultado |
| --- | --- |
| Generador Windows PowerShell 5.1 | Creó la CA y cuatro pares TLS; nueve archivos. Se corrigió la codificación del script para que PowerShell 5.1 interprete sus mensajes. |
| Generador Linux en contenedor | Creó y verificó los nueve archivos con CA, nombre interno, localhost y 127.0.0.1. |
| Construcción y arranque Compose | Salida 0; Usuarios, Productos, Órdenes, gateway y sus tres bases healthy. |
| HTTPS y Swagger | Tres esquemas, selector, redirección y salud accesibles con verificación de CA. |
| Acceso protegido | Solicitudes sin JWT rechazadas; rutas internas no publicadas y cuerpos excesivos rechazados. |
| Flujo de compra | Alta, roles, validaciones, privacidad, aprobación, rechazo, stock, auditoría y revocación pasaron por el gateway. |
| Seed de Órdenes | Dos ejecuciones devolvieron los mismos dos UUID pendientes. |
| STRIDE | 18 pruebas unitarias aprobadas: 11 de Órdenes, 3 de Productos y 4 de Usuarios. |
| Integridad PostgreSQL | 13 comprobaciones aprobadas en PostgreSQL 16.16 con order_runtime. |

La instancia de prueba usó puerto 18089 y red/volúmenes propios para no interferir con la instalación habitual. Los scripts HTTP se ejecutaron con Python 3.14 y la nueva CA, sin desactivar la verificación TLS. Las APIs Python usan 3.12 en sus imágenes. La generación Linux se comprobó dentro de un contenedor Linux; no se certifica aquí una instalación nativa en cada distribución. [Evidencia de reproducción](evidencias/reproducibilidad.txt) · [Gateway](evidencias/gateway-traefik.txt) · [Unitarias](evidencias/stride-unitarias.txt)

## Integridad y reversión en PostgreSQL

| Casos | Resultado actual |
| --- | --- |
| PG-01 | Escritura válida de cliente, orden, detalle y evento. |
| PG-02–06 | CHECK de cantidad, precio, subtotal, total y estado: SQLSTATE 23514. |
| PG-07 | NOT NULL: 23502. |
| PG-08 y PG-11 | UNIQUE y clave primaria: 23505. |
| PG-09–10 | Claves foráneas: 23503. |
| PG-12 | Modificación de auditoría denegada al rol de ejecución: 42501. |
| PG-13 | Fallo después de escrituras válidas; una conexión independiente confirmó cero filas de la transacción revertida. |

Después de cada rechazo se comprobó el estado anterior. No quedaron filas sintéticas. [Script](order-service/tests/verify_postgres_integrity.py) · [Salida](evidencias/postgres-integridad.txt)

Para repetir, prepara un Compose desechable siguiendo el [plan](docs/PLAN_PRUEBAS_SEGURIDAD.md#preparar-swagger-y-el-entorno-de-demostración). Desde su misma terminal, con `$compose` apuntando a esa instancia:

```powershell
$OutputEncoding = [System.Text.UTF8Encoding]::new()
Get-Content -Raw order-service/tests/verify_postgres_integrity.py |
    docker @compose exec -T -e VERIFY_DISPOSABLE_STACK=1 orders python -
```

En Linux, reemplaza PROYECTO_DEMO por el nombre real de tu instancia:

```sh
docker compose -p PROYECTO_DEMO exec -T -e VERIFY_DISPOSABLE_STACK=1 orders python - < order-service/tests/verify_postgres_integrity.py
```

## Seed de Órdenes

La seed crea al comprador de demostración y dos pedidos para decidir. En esta verificación devolvió los mismos UUID en dos ejecuciones consecutivas:

| Etiqueta | UUID | Estado |
| --- | --- | --- |
| aprobar | 75d7c28c-143d-5b27-9f7f-d122d1d51b40 | PENDING |
| rechazar | b9ac4fdf-b151-5cf4-b6f4-87fd191ad0a1 | PENDING |

Los UUID dependen del comprador de cada base: no deben copiarse como identificadores de otro entorno. [Comandos de la seed](order-service/README.md#seed-de-órdenes-para-la-demo).

## Límites

Las pruebas unitarias sustituyen persistencia/transporte y no reemplazan las comprobaciones reales de TLS o PostgreSQL. Órdenes propaga el identificador de solicitud y lo guarda en sus eventos; las pruebas de [correlación](order-service/tests/test_orders.py) verifican la propagación con dependencias simuladas. La confianza de la CA en el navegador debe configurarla el usuario. Los resultados de Postman y PostgreSQL se registran en el [informe de evidencias](evidencias/SecureShop-Postman-PostgreSQL.md).
