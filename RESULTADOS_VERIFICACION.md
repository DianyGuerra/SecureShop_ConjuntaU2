# Resultados de implementación y verificación

## Pruebas unitarias de las 18 amenazas STRIDE

El 10 de diciembre de 2026 pasaron 18 pruebas unitarias identificadas por amenaza: 11 en Órdenes, 3 en Productos y 4 en Usuarios. Se ejecutaron con `compose.stride.yaml`, sin APIs, certificados ni bases reales. También pasaron los tipos TypeScript de Usuarios y las 19 pruebas de la suite completa de Órdenes. [Cobertura y límites](PRUEBAS_STRIDE.md) · [Salida registrada](evidencias/stride-unitarias.txt). Las comprobaciones unitarias de configuración TLS, política de permisos y reintentos no sustituyen las verificaciones de integración existentes.

## Adaptación del gateway Traefik

El 10 de diciembre de 2026 se construyó y levantó un Compose aislado con Traefik v3.6 y las tres APIs. Pasaron los esquemas y el selector Swagger, la exigencia de JWT, el bloqueo de rutas internas, las comprobaciones de salud, la redirección y el rechazo de cuerpos grandes. El flujo en vivo también pasó por el gateway: alta, roles, validaciones, privacidad, aprobación, rechazo, stock y revocación. [Evidencia y límites de la ejecución](evidencias/gateway-traefik.txt) · [Configuración y repetición](api-gateway/README.md).

Verificación inicial cerrada el 12 de noviembre de 2026. La integración con
Órdenes se verificó el 10 de diciembre de 2026.

## Estado actual

La integración JWT/RBAC está implementada. En la revisión del 9 de diciembre
volvieron a pasar 13 pruebas de NestJS y 41 de FastAPI. La suite de FastAPI
simula la respuesta HTTP del servicio de usuarios.

El usuario confirmó que NestJS arrancó en su terminal tras corregir la
contraseña del volumen PostgreSQL. La verificación posterior se hizo con un
Compose de prueba y volúmenes independientes.

## Verificación del Compose con Órdenes

| Comprobación | Resultado |
| --- | --- |
| Compose unificado | Las tres APIs y PostgreSQL arrancaron en un entorno de prueba aislado. |
| Flujo en vivo de Órdenes | Registro de usuario, rol CLIENTE, perfil local, consulta de catálogo, alta de orden, denegación a ADMIN, privacidad, aceptación, rechazo, auditoría y revocación. |
| Inventario en PostgreSQL | Dos solicitudes concurrentes con el mismo ID de orden descontaron stock una vez. Un segundo detalle para el mismo ID devolvió `409`. |
| Órdenes con dependencias simuladas | Cuatro pruebas pasaron. Cubren el rol combinado ADMIN + CLIENTE, la pérdida de respuesta durante la aceptación, los límites de solicitudes y del cuerpo, y la entrada a Swagger con su contrato OpenAPI. |
| Regresión de Usuarios y Productos | Pasaron 13 pruebas de Usuarios y 41 de Productos. |
| Auditoría de dependencias de producción de Usuarios | Tras actualizar `cross-spawn` a `7.1.2`, `npm audit --omit=dev` informó cero vulnerabilidades. |

Los pasos y scripts están en [Órdenes de SecureShop](order-service/README.md#verificación).

## Seed de Órdenes para la demostración

El 10 de diciembre de 2026 se ejecutó la [seed de Órdenes](order-service/README.md#seed-de-órdenes-para-la-demo) en Docker Compose con usuarios, productos y volúmenes de prueba. Se consultó el conteo de órdenes en PostgreSQL y el stock del catálogo antes y después.

| Operación | Resultado observado |
| --- | --- |
| Primera ejecución | El conteo pasó de 0 a 2. Se crearon dos UUID distintos con estado `PENDING`. |
| Segunda ejecución | El conteo permaneció en 2, se devolvieron los mismos UUID y el stock no cambió. |
| Decisión y tercera ejecución | El recaudador aprobó una orden y rechazó la otra. La seed devolvió los mismos UUID con estados `APPROVED` y `REJECTED`. El conteo permaneció en 2 y el stock solo bajó una unidad por la aprobación. |

La [prueba automatizada de creación](order-service/tests/test_orders.py) también verifica que el mismo comprador recupere la orden al repetir la clave y reciba `409` si intenta reutilizarla con líneas distintas. Solo se conserva un evento `CREATED` para esa orden.

## Integridad y reversión en PostgreSQL

El 10 de diciembre de 2026 se ejecutaron **13 pruebas** en PostgreSQL 16.15 con el rol de aplicación `order_runtime`. El entorno se construyó con Docker Compose, inicializó el esquema mediante `orders-init` y usó un volumen desechable. La [salida de la ejecución](evidencias/postgres-integridad.txt) contiene los SQLSTATE observados y la comprobación del estado final.

| Casos | Control | Resultado observado |
| --- | --- | --- |
| PG-01 | Escritura válida de cliente, orden, ítem y evento | Cada fila se pudo consultar dentro de la transacción de prueba. |
| PG-02 a PG-06 | `CHECK` de cantidad, precio, subtotal, total y estado | PostgreSQL devolvió `23514` y conservó el estado anterior tras cada rechazo. |
| PG-07 | Cantidad obligatoria con `NOT NULL` | PostgreSQL devolvió `23502`. |
| PG-08 y PG-11 | Producto único por orden y clave primaria de la orden | PostgreSQL devolvió `23505`. |
| PG-09 y PG-10 | Claves foráneas de ítem a orden y de orden a cliente | PostgreSQL devolvió `23503`. |
| PG-12 | Permisos de auditoría | PostgreSQL devolvió `42501` al intentar modificar un evento con `order_runtime`. El evento se conservó. |
| PG-13 | Reversión de una transacción de escritura | Un segundo ítem inválido provocó `23514` después de cuatro escrituras válidas. Una conexión independiente confirmó cero filas para el cliente, la orden, los ítems y los eventos de esa transacción. |

El [script de verificación](order-service/tests/verify_postgres_integrity.py) ejecuta SQL parametrizado directamente contra PostgreSQL. Los rechazos individuales usan puntos de guardado y comprueban que el estado siga intacto. PG-13 provoca el fallo en la transacción completa, sin punto de guardado interno. Esta evidencia cubre las restricciones y la reversión de PostgreSQL. Las validaciones HTTP se comprueban por separado mediante el plan de demostración.

### Repetir en un volumen de prueba

Desde la raíz, abre una terminal de PowerShell para la prueba y usa un `.env` compatible con [el ejemplo](.env.compose.example). Los nombres nuevos aíslan los volúmenes del entorno de demostración existente. La prueba conecta a la BD dentro de la red de Compose.

```powershell
$pgProject = "secureshop-pgcheck-" + (Get-Date -Format yyyyMMddHHmmss)
$env:USERS_VOLUME = "$pgProject-users"
$env:PRODUCTS_VOLUME = "$pgProject-products"
$env:ORDERS_VOLUME = "$pgProject-orders"
$pg = @('compose', '-p', $pgProject)

docker @pg build orders-init orders
docker @pg up -d --wait orders-db
docker @pg run --rm --no-deps -T orders-init
Get-Content -Raw order-service/tests/verify_postgres_integrity.py |
    docker @pg run --rm --no-deps -T -e VERIFY_DISPOSABLE_STACK=1 orders python -
```

La salida debe incluir `13 pruebas PostgreSQL pasaron`. Para retirar solo este entorno desechable después de la comprobación, usa `docker @pg down --volumes` en la misma terminal con esos nombres de volumen.

## Ubicación y arranque

Los proyectos ahora están bajo `SecureShop`, en `ms-users-nestjs` y
`product-service`. Abre PowerShell en esta ruta antes de seguir la guía:

```powershell
Set-Location 'C:\Users\Diany\Documents\ESPE\7mo semestre\Software Seguro\P2\SecureShop'
```

- **Instalación nueva**. Crea los `.env`, prepara las dependencias, inicializa
  usuarios una vez y arranca las dos APIs. [Arranque desde cero](GUIA_INTEGRACION_JWT.md#arranque-desde-cero)
- **Bases existentes**. Usa las credenciales de los volúmenes y arranca las
  APIs con `DB_SYNCHRONIZE=false` y `ENABLE_SEED=false`. [Arranque con bases existentes](GUIA_INTEGRACION_JWT.md#arranque-con-bases-existentes)

## Inventario inicial y decisiones

- Los cuatro archivos requeridos ya existían: `app/clients/user_service.py`,
  `app/security/dependencies.py`, `app/security/roles.py`, `app/schemas/auth.py`.
- Los 17 endpoints CRUD de los tres routers ya aplicaban correctamente
  `require_roles()` con la matriz del taller. Se conservaron sus rutas,
  entidades, esquemas y operaciones, incluyendo los borrados lógicos.
- NestJS ya validaba firma, expiración, issuer, audience, usuario activo,
  tokenVersion y roles activos obtenidos de PostgreSQL en cada solicitud.
  Se conservó su implementación de autenticación y logout.
- Había cambios previos en `ms-users-nestjs/package.json` y `package-lock.json`;
  no se modificaron esos archivos durante este trabajo.

## Correcciones aplicadas

- Un contrato `/auth/me` sin `roles` ahora produce 502; una lista explícita
  vacía produce 403. Se rechazan identidad vacía y tipos incorrectos.
- Errores de protocolo HTTP producen 502. Estados inesperados, incluido un
  403 upstream, producen 502; conexión, timeout, rate limit y 5xx producen 503.
  Los 401 de NestJS siguen produciendo 401 con desafío Bearer.
- El cliente compartido no sigue redirecciones ni usa proxies del entorno;
  el timeout de conexión respeta límites inferiores a dos segundos.
- Se valida el formato del `X-Request-Id` antes de reenviarlo.
- SQLAlchemy recibe una URL estructurada para soportar contraseñas con
  caracteres especiales. La conexión PostgreSQL tiene timeout de cinco segundos.
- Los ejemplos contienen las variables de integración y marcadores de contraseña.
  Compose de productos obtiene credenciales del `.env` y publica solo en loopback;
  conserva imagen, puerto predeterminado, nombre de contenedor y volumen.
- NestJS deja `DB_SYNCHRONIZE=false` por defecto: no altera automáticamente un
  esquema persistido. La creación inicial queda explícita y documentada para
  una base vacía. Se desactiva el log de consultas que puede incluir parámetros.
- Swagger NestJS declara Bearer en rutas protegidas y muestra el cuerpo del login.
- Se corrigieron las pruebas obsoletas de `Hello World!`, se separaron las
  suites unitarias/e2e y se añadieron pruebas de seguridad y una suite real.

## Pruebas ejecutadas en noviembre de 2026

| Ejecución | Resultado real |
|---|---|
| FastAPI: `python -m pytest tests -q --tb=short` | 41 pasaron; 1 omitida explícitamente (suite real sin opt-in) |
| NestJS: `npm test` | 13 pasaron en 2 archivos |
| NestJS: `npm run build` | Correcto, salida 0 |
| TypeScript: `node node_modules/typescript/bin/tsc --noEmit` | Correcto, incluidos archivos de pruebas |
| NestJS: `npm run lint` | Correcto, sin advertencias en la ejecución final |
| NestJS: `npm run test:e2e` | 1 caso falló durante inicialización: PostgreSQL rechazó conexión en 5432 |
| Compose: validación de ambos YAML con `config --quiet` | Correcta, salida 0; mediante el ejecutable Compose de Docker Desktop |
| Prueba real: `RUN_LIVE=1 python -m pytest tests/test_live.py -q --tb=short` | Falló la comprobación inicial: API de usuarios inaccesible en 3001; no hubo login ni mutaciones |
| Inicio NestJS: `node dist/main.js` | Falló: `ECONNREFUSED 127.0.0.1:5432`, tras 5 intentos |
| Inicio FastAPI con Uvicorn | Falló durante `init_db`: timeout al conectar a PostgreSQL en 5433 |
| Utilidad NestJS `test/expired-token.mjs` | Ejecutada capturando el token; firma verificada y expiración rechazada, sin imprimir el JWT |
| Python: `python -m compileall -q app tests` | Correcto |
| Git: `diff --check` en ambos proyectos | Correcto |

Las 41 pruebas Python usan FastAPI y CRUD reales con SQLite temporal y un
transporte HTTPX simulado para User Service: no prueban PostgreSQL ni login real.
Cubren consulta con los tres roles, creaciones, actualizaciones, eliminaciones,
conflictos 409, consulta individual y por relación, 404 tras borrado lógico,
ausencia de Bearer, esquema incorrecto, respuesta 401 remota, contrato inválido,
403, 502, 503, timeouts, multirrol, retirada inmediata de permisos, revalidación
en cada petición, encabezados, `/health`, OpenAPI y cierre del cliente compartido.

Las 13 pruebas NestJS usan Argon2, JWT y Passport reales con persistencia
sustituida. Verifican login de cada rol, contraseña errónea, usuario ausente,
logout, roles actuales, multirrol, usuario desactivado, token firmado expirado,
firma inválida, JWT malformado, issuer/audience incorrectos y tipo de token incorrecto.
La consulta SQL de roles y filtros de usuarios se revisó en el código, pero
requiere PostgreSQL disponible para acreditarse mediante integración real.

Starlette emite una advertencia de deprecación de su adaptador TestClient con
HTTPX 0.28.1. Los casos pasan; no se introdujo otro cliente HTTP para silenciarla.

## Entorno y bloqueos de la verificación inicial

1. El `.venv` original apuntaba al Python 3.13 de Microsoft Store. Su ejecutable
   no se podía iniciar desde la cuenta aislada de esa sesión.
2. Se creó `.venv-verify` ignorado por Git usando Python 3.12.14 disponible.
   La red bloqueó `pip install` (WinError 10013). Para ejecutar las pruebas se
   aprovecharon paquetes ya presentes y ruedas en la caché local, sin cambiar
   `requirements.txt` ni el `.venv` original.
3. Versiones de verificación principales: FastAPI 0.162.0, HTTPX 0.28.1,
   SQLAlchemy 2.1.6 y psycopg 3.3.6 en implementación Python, con `libpq` local.
   La caché suministró Pydantic 2.14.2 / core 2.50.2, AnyIO 4.16.0 y
   typing-inspection 0.4.5; el lock original usa 2.14.1 / 2.50.1, 4.15.1 y
   0.4.4 respectivamente. No se acredita una ejecución con esas versiones exactas.
4. Docker Desktop pudo abrir su proceso, pero el motor no expone
   `//./pipe/docker_engine`. La cuenta de la sesión tampoco puede leer
   `C:\Users\Diany\.docker\config.json`. La instalación tiene el ejecutable
   Compose, utilizado directamente para validar ambos YAML sin imprimir secretos.
   También se intentó abrir Docker Desktop con la habilidad de control de Windows;
   la herramienta agotó el tiempo de aprobación de apertura y no entregó una ventana controlable.
5. Se intentó preparar PostgreSQL temporal sin usar volúmenes existentes.
   `initdb` falló: la instalación local carece de `share/postgres.bki` y reportó
   un error de token restringido de Windows. No se creó una base temporal funcional.
6. Las bases no estaban disponibles en 5432 y 5433 en esa sesión. Ambos
   intentos de arranque finalizaron con error.

Para ejecutar las pruebas unitarias en la ubicación actual, desde la raíz de
`SecureShop`, con el `.venv` de `product-service` creado según la guía:

```powershell
Set-Location .\product-service
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests/test_security.py -q --tb=short
```

`.venv-verify` fue un entorno auxiliar de Codex creado antes de mover
`product-service`. Su `pyvenv.cfg` registra la ruta antigua. Para arrancar la
API y ejecutar pruebas en tu terminal, usa el `.venv` de la carpeta actual.

## Archivos creados y modificados

Nuevos:

- `GUIA_INTEGRACION_JWT.md` y `RESULTADOS_VERIFICACION.md`.
- `product-service/requirements-dev.txt`.
- `product-service/tests/conftest.py`, `test_security.py`, `test_live.py`.
- `ms-users-nestjs/src/auth/auth.security.spec.ts`.
- `ms-users-nestjs/test/expired-token.mjs` (utilidad para la suite real).

Modificados en Product Service:

- `app/clients/user_service.py`, `app/schemas/auth.py`, `app/core/config.py`.
- `app/main.py`, `app/db/session.py`.
- `example.env.dist`, `docker-compose.product-db.yml`, `.gitignore`, `README.md`.

Modificados en NestJS:

- `src/app.module.ts`, `src/config/env.schema.ts`, `example.env.dist`.
- `src/main.ts`, `src/auth/auth.controller.ts`, `src/auth/dto/login.dto/login.dto.ts`.
- Los controladores de `users`, `roles` y `user-roles` (metadatos Swagger).
- `src/app.controller.spec.ts`, `test/app.e2e-spec.ts`.
- `vitest.config.ts`, `vitest.config.e2e.ts`, `README.md`.

## Demostración complementaria del taller JWT

Con ambas bases y APIs en ejecución, inicia sesión en NestJS y consulta
`GET /api/v1/products/` con el token devuelto. Si quieres verificar también la
matriz de permisos y la revocación de tokens, ejecuta `tests/test_live.py` como
indica la guía. La suite usa cuentas de práctica y restaura los cambios
temporales de roles y estado. Esa suite de Productos se conserva como
demostración independiente del flujo de Órdenes. Incluye también los pasos
manuales de caída y timeout del taller JWT.
[Comprobación de arranque](GUIA_INTEGRACION_JWT.md#comprobación-de-arranque-e-integración) · [Pruebas automatizadas](GUIA_INTEGRACION_JWT.md#pruebas-automatizadas)
