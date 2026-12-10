# Taller JWT: ejecución y demostración en Windows

Para levantar Usuarios, Productos y Órdenes juntos, sigue el
[arranque unificado de SecureShop](order-service/README.md#arranque-unificado-desde-la-raíz-de-secureshop).
Los pasos de abajo también sirven para ejecutar Usuarios y Productos por separado.

Especificación principal: `product-service/TallerJWT.md`. También se revisaron
`ms-users-nestjs/info/taller.md` e `info/taller-jwt.md`.
Consulta [los resultados de verificación](RESULTADOS_VERIFICACION.md) para ver
qué pruebas se ejecutaron y qué queda por comprobar con ambas APIs.

## Directorios y puertos

Abre PowerShell en la raíz de `SecureShop`. En este equipo la ruta actual es:

```powershell
Set-Location 'C:\Users\Diany\Documents\ESPE\7mo semestre\Software Seguro\P2\SecureShop'
```

| Carpeta | Base en Docker | API ejecutada desde PowerShell | Compose |
|---|---|---|---|
| `ms-users-nestjs` | PostgreSQL en `5432` | NestJS en `3001` | `docker-compose.yml` |
| `product-service` | PostgreSQL en `5433` | FastAPI en `8000` | `docker-compose.product-db.yml` |

Necesitas Docker Desktop en ejecución, Node.js con npm y Python 3.12 para
productos. Compose levanta las dos bases mediante comandos independientes.
Arranca primero usuarios y después productos. Cada API se queda ejecutándose
en su propia terminal.

## Comunicación y contrato

El cliente inicia sesión en NestJS (`POST /api/v1/auth/login`) y envía el
`accessToken` a FastAPI con `Authorization: Bearer TOKEN`. FastAPI extrae el
Bearer con `HTTPBearer` y consulta `GET /api/v1/auth/me` usando un único
`httpx.AsyncClient`, creado en el lifespan y cerrado al terminar.

NestJS valida firma HS256, emisor, audiencia, expiración, usuario activo y
`tokenVersion`. Consulta `users -> user_roles -> roles` en cada solicitud;
solo devuelve asignaciones y roles activos, sin eliminación lógica. FastAPI
valida ese contrato con `AuthenticatedUser` y `require_roles()` acepta cualquiera
de los roles requeridos. No comparte el secreto, no descifra el JWT, no mantiene
caché de identidad o roles y no crea tablas de usuarios en Product Service.

Respuesta contractual de `/auth/me`:

```json
{
  "userId": "ddab9f19-7443-4d23-a921-17371e9e187f",
  "username": "jperez",
  "email": "jperez@example.com",
  "roles": ["ADMIN"]
}
```

| Recurso | Operación | ADMIN | OPERADOR | CLIENTE |
|---|---|---|---|---|
| Productos | Consultar/listar | Sí | Sí | Sí |
| Productos | Crear/actualizar | Sí | Sí | No |
| Productos | Eliminar | Sí | No | No |
| Categorías | Consultar/listar | Sí | Sí | Sí |
| Categorías | Crear/actualizar/eliminar | Sí | No | No |
| Producto-categoría | Consultar/listar/por producto/por categoría | Sí | Sí | Sí |
| Producto-categoría | Asignar/actualizar/eliminar | Sí | Sí | No |

| Situación | HTTP |
|---|---|
| Bearer ausente o esquema incorrecto | 401 + `WWW-Authenticate: Bearer` |
| NestJS rechaza JWT inválido, expirado, revocado o usuario inactivo | 401 |
| Identidad válida con roles insuficientes o lista vacía | 403 |
| Conexión, timeout, NestJS 429 o 5xx | 503 |
| Respuesta HTTP malformada, redirección, estado inesperado o JSON/contrato inválido | 502 |
| Identidad autorizada | Resultado normal del CRUD |

Un 403 de `/auth/me` es inesperado: ese endpoint autentica sin exigir un rol.
FastAPI lo convierte a 502; el 403 local se emite después de validar la identidad.
No se siguen redirecciones ni se usan proxies de variables del sistema para
reenviar credenciales. El identificador de petición solo se propaga si contiene
1–64 caracteres alfanuméricos, punto, guion o guion bajo.

## Configuración local

Cada microservicio tiene su propio `.env`. Compose toma de ese archivo el
usuario, la contraseña y el nombre de su base. La API también lee esos valores
desde el `.env` de su carpeta.

| Variable | Usuarios | Productos |
|---|---|---|
| Host y puerto de PostgreSQL | `DB_HOST=127.0.0.1`, `DB_PORT=5432` | `DB_HOST=127.0.0.1`, `DB_PORT=5433` |
| Usuario y base de ejemplo | `DB_USERNAME=user_app`, `DB_DATABASE=user_db` | `DB_USER=product_user`, `DB_NAME=product_db` |
| Contraseña de PostgreSQL | `DB_PASSWORD` | `DB_PASSWORD` |
| Inicialización habitual | `DB_SYNCHRONIZE=false` | `ENABLE_SEED=false` |

En `product-service/.env`, la conexión con la API de usuarios queda así:

```dotenv
USER_SERVICE_URL=http://127.0.0.1:3001
USER_SERVICE_AUTH_ME_PATH=/api/v1/auth/me
USER_SERVICE_TIMEOUT_SECONDS=3.0
```

Guarda `JWT_SECRET` únicamente en `ms-users-nestjs/.env`. Para una instalación
nueva, genera el valor con este comando:

```powershell
node -e "console.log(require('node:crypto').randomBytes(48).toString('base64url'))"
```

## Arranque desde cero

Usa estos pasos si vas a inicializar bases nuevas. Si los contenedores fueron
eliminados pero los volúmenes siguen existiendo, usa el apartado de bases existentes.

### 1. Usuarios con una base nueva

Desde la raíz de `SecureShop`, entra en la carpeta de usuarios. El comando copia
la plantilla solo cuando falta `.env`.

```powershell
Set-Location .\ms-users-nestjs
if (!(Test-Path .env)) { Copy-Item example.env.dist .env }
```

Antes de levantar PostgreSQL, reemplaza el marcador de `DB_PASSWORD` con una
contraseña de al menos 12 caracteres y configura `JWT_SECRET` si aún contiene
el marcador. Deja `DB_SYNCHRONIZE=false` en el archivo.

```powershell
docker compose up -d --wait
npm.cmd ci
```

Con la **base de usuarios nueva y vacía**, crea las tablas y carga las cuentas
de práctica una sola vez. La variable de PowerShell cambia solo para el seed.

```powershell
$env:DB_SYNCHRONIZE = 'true'
try { npm.cmd run seed } finally { $env:DB_SYNCHRONIZE = 'false' }
```

Cuando termine el seed, inicia la API y deja abierta esta terminal:

```powershell
npm.cmd run start:dev
```

### 2. Productos con una base nueva

Abre otra terminal en la raíz de `SecureShop` y entra en productos:

```powershell
Set-Location .\product-service
if (!(Test-Path .env)) { Copy-Item example.env.dist .env }
```

Reemplaza el marcador de `DB_PASSWORD` y comprueba `USER_SERVICE_URL`. Luego
inicia PostgreSQL, crea el entorno de Python e instala las dependencias de la API:

```powershell
docker compose -f docker-compose.product-db.yml up -d --wait
if (!(Test-Path .venv)) { py -3.12 -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

FastAPI crea las tablas al iniciar. Con `ENABLE_SEED=false`, el catálogo empieza
vacío. Si quieres datos de práctica en una base nueva, configura `ENABLE_SEED=true`
antes del primer arranque y vuelve a `false` después de la carga. Instala
`requirements-dev.txt` únicamente si también vas a ejecutar las pruebas.

## Arranque con bases existentes

Conserva los `.env` y usa las credenciales asociadas a cada volumen. Si falta
un `.env`, copia `example.env.dist` en esa carpeta y coloca las credenciales
con las que se inicializó la base. Para usuarios, configura también `JWT_SECRET`.
Si moviste la carpeta, comprueba con los comandos `ps` que Compose está usando
el proyecto esperado. Si tienes dudas sobre el esquema de usuarios, lista las tablas con
`docker compose exec postgres psql -U user_app -d user_db -c '\dt'` desde
`ms-users-nestjs`, usando los valores de tu `.env` si son distintos.

**Terminal de usuarios**, empezando en la raíz de `SecureShop`:

```powershell
Set-Location .\ms-users-nestjs
docker compose up -d --wait
if (!(Test-Path node_modules)) { npm.cmd ci }
$env:DB_SYNCHRONIZE = 'false'
npm.cmd run start:dev
```

Omite el seed cuando ya hay tablas y datos de usuarios. El seed puede restablecer
contraseñas y asignaciones de roles de las cuentas de práctica.

**Terminal de productos**, empezando también en la raíz:

```powershell
Set-Location .\product-service
docker compose -f docker-compose.product-db.yml up -d --wait
if (!(Test-Path .venv)) { py -3.12 -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:ENABLE_SEED = 'false'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Puedes omitir la instalación de paquetes si el `.venv` ya funciona y tiene las
dependencias actualizadas. FastAPI conserva las tablas existentes y crea las
que falten. Para ambos servicios, `--wait` espera a que PostgreSQL esté `healthy`.
Si usas solo `up -d`, comprueba el estado con `docker compose ps` para usuarios
o `docker compose -f docker-compose.product-db.yml ps` para productos.

### Si cambiaste la contraseña después de crear el volumen

PostgreSQL aplica las credenciales de Compose durante la inicialización del
volumen. Si recreas el contenedor con un `.env` nuevo, conserva las credenciales
anteriores. Ante `password authentication failed`, usa la contraseña original
en el `.env` o cámbiala dentro de PostgreSQL conservando los datos. Por ejemplo,
desde `ms-users-nestjs`, entra con los valores de usuario y base existentes:

```powershell
docker compose exec postgres psql -U user_app -d user_db
```

En `psql`, ejecuta `\password user_app`, ingresa dos veces el valor nuevo y sal
con `\q`. Mantén ese valor en `DB_PASSWORD` y reinicia la API. Si la API sigue
leyendo otra contraseña, revisa si tu terminal tiene una variable de entorno
`DB_PASSWORD` que tiene prioridad sobre el `.env` con `Test-Path Env:DB_PASSWORD`.

### Si se movió `product-service` y falla `pip.exe`

El lanzador de `pip` puede conservar la ruta antigua del entorno. Prueba primero
`.\.venv\Scripts\python.exe -m pip install -r requirements.txt`. Si tampoco
arranca el ejecutable de Python, sal del entorno con `deactivate` si está activo,
renombra `.venv` a `.venv-anterior` y créalo de nuevo con `py -3.12 -m venv .venv`.
Instala los requisitos en el entorno nuevo. Los comandos de esta guía invocan
el Python del entorno directamente, así que puedes dejarlo sin activar.

## Comprobación de arranque e integración

Desde una tercera terminal, comprueba que las dos APIs respondan:

```powershell
Invoke-RestMethod http://127.0.0.1:3001/api/v1/health
Invoke-RestMethod http://127.0.0.1:8000/health
```

En [Swagger de usuarios](http://127.0.0.1:3001/docs), ejecuta
`POST /api/v1/auth/login` con un usuario activo que tenga un rol de lectura.
Copia `accessToken`, abre [Swagger de productos](http://127.0.0.1:8000/docs),
pulsa **Authorize** y pega el token. Ejecuta `GET /api/v1/products/`. Un 200
confirma la integración para esa consulta, incluso si el catálogo está vacío.

## Solicitudes PowerShell

Usuarios ya definidos en el seed:

| Usuario | Roles |
|---|---|
| jperez | ADMIN |
| amendoza | OPERADOR |
| mgomez | CLIENTE |
| cvega | CLIENTE y OPERADOR |

La contraseña didáctica definida en el seed es `ClaveSegura2026!`. Una base
preexistente puede tener contraseñas o roles diferentes. No se modificaron
usuarios durante esta sesión.

```powershell
$clave = Read-Host 'Contraseña' -AsSecureString
$login = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:3001/api/v1/auth/login' -ContentType 'application/json' -Body (@{identifier='jperez';password=([System.Net.NetworkCredential]::new('', $clave).Password)} | ConvertTo-Json)
$headers = @{Authorization="Bearer $($login.accessToken)"}
Invoke-RestMethod 'http://127.0.0.1:3001/api/v1/auth/me' -Headers $headers
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/products/' -Headers $headers
$body = @{sku=('DEMO-'+[guid]::NewGuid().ToString('N').Substring(0,8));nombre='Monitor demo';precio_venta=249.99;stock=10;stock_minimo=2} | ConvertTo-Json
$producto = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/v1/products/' -Headers $headers -ContentType 'application/json' -Body $body
Invoke-RestMethod -Method Patch -Uri "http://127.0.0.1:8000/api/v1/products/$($producto.id)" -Headers $headers -ContentType 'application/json' -Body '{"stock":12}'
```

Los comandos son compatibles con Windows PowerShell 5.1 y PowerShell 7.
El login devuelve `accessToken`,
`tokenType: "Bearer"`, `expiresIn` y `user` con identidad y roles; el token no
debe imprimirse en logs. Crear producto devuelve 201 y su `id`; consultar y
actualizar devuelven 200. Las eliminaciones de productos y categorías son
lógicas (200); la relación producto-categoría se elimina físicamente (204).

## Secuencia de demostración en Swagger o Postman

1. En Swagger NestJS ejecuta `POST /api/v1/auth/login` como `jperez`.
   Copia solo `accessToken` en **Authorize** de ambos Swagger. El campo recibe
   el token sin anteponer `Bearer`; Postman usa Authorization → Bearer Token.
2. Consulta productos y crea uno con los campos del ejemplo. Crea una categoría
   con `{"codigo":"DEMO-CAT","nombre":"Categoria demo"}`. Guarda sus UUID.
3. Inicia sesión como `amendoza`, cambia el token de FastAPI: consulta, crea y
   actualiza productos (200/201). Eliminar producto y crear/editar/eliminar
   categorías deben dar 403.
4. Asigna la categoría al producto con
   `{"product_id":"UUID_PRODUCTO","category_id":"UUID_CATEGORIA"}` en
   `POST /api/v1/product-categories/`. Consulta la relación, sus rutas
   `by-product` y `by-category`; actualiza con `{"estado":false}` y elimina
   la relación (204). ADMIN y OPERADOR pueden ejecutar estas operaciones.
5. Usa `mgomez`: GET de los tres recursos da 200; POST/PATCH/DELETE da 403.
   Usa `cvega` para mostrar que CLIENTE + OPERADOR conserva permisos de escritura.
6. En **Authorize → Logout** de Swagger quita el token y consulta productos:
   debe dar 401. Un texto inválido como token también da 401. Ese botón solo
   borra el token del navegador: no equivale al endpoint de logout de NestJS.
7. Revocación real de sesión: con un JWT válido llama
   `POST /api/v1/auth/logout` en NestJS (204). Reutiliza exactamente ese JWT
   en `/auth/me` y en productos: ambos deben dar 401. Un login posterior
   devuelve un token nuevo. Logout invalida todas las sesiones anteriores del usuario.
8. Revocación de rol: conserva el JWT de `amendoza`. Con JWT ADMIN consulta
   `GET /api/v1/user-roles/user/UUID_OPERADOR`; guarda `roleId` de OPERADOR.
   Ejecuta `DELETE /api/v1/user-roles/UUID_OPERADOR/UUID_ROL`. Con el mismo JWT
   de `amendoza`, `/auth/me` sigue dando 200 pero ya no incluye OPERADOR;
   PATCH de productos da 403. Restituye con
   `POST /api/v1/user-roles` y `{"userId":"UUID_OPERADOR","roleId":"UUID_ROL"}`:
   el mismo JWT recupera permisos. No retires ADMIN al usuario que usas para restaurar.
9. Expiración: conserva un token hasta que supere `expiresIn` y comprueba 401.
   La suite real también genera un token firmado ya expirado con una utilidad
   ejecutada dentro del directorio de NestJS; su secreto permanece allí.
10. Detén solo NestJS con Ctrl+C. FastAPI debe responder 503 a productos y
    200 a `/health`. Reinicia NestJS. Para timeout real, en la terminal de
    FastAPI configura temporalmente `USER_SERVICE_TIMEOUT_SECONDS=0.001` y
    reinicia: una petición cuya introspección exceda ese plazo devuelve 503.
    Restaura 3.0 y reinicia; la simulación determinista de timeout está cubierta
    por la prueba unitaria.
11. Con ADMIN elimina únicamente los recursos creados para la demostración.

## Pruebas automatizadas

Desde la raíz de `SecureShop`:

```powershell
Push-Location .\ms-users-nestjs
npm.cmd test
npm.cmd run build
npm.cmd run lint
# Requiere PostgreSQL de usuarios disponible:
npm.cmd run test:e2e
Pop-Location

Set-Location .\product-service
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests/test_security.py -q
```

Las pruebas unitarias Python ejecutan rutas, dependencias y CRUD reales sobre
SQLite desechable y sustituyen exclusivamente el servicio remoto con
`httpx.MockTransport`. Comprueban toda la matriz, contratos inválidos, 401/403,
502/503, expiración/revocación reportada por NestJS, salud pública, OpenAPI,
consultas repetidas y cierre del cliente. No acreditan conectividad PostgreSQL/NestJS.
Las unitarias NestJS usan Argon2, firma y validación Passport reales, con
persistencia sustituida; sí comprueban expiración criptográfica y revocación.

Desde `product-service`, ejecuta la suite real con ambas APIs y bases disponibles
y los usuarios del seed ya presentes:

```powershell
$env:RUN_LIVE='1'
$clave = Read-Host 'Contraseña de los usuarios del seed' -AsSecureString
$env:TEST_SEED_PASSWORD=[System.Net.NetworkCredential]::new('', $clave).Password
try {
    .\.venv\Scripts\python.exe -m pytest tests/test_live.py -q
} finally {
    Remove-Item Env:RUN_LIVE -ErrorAction SilentlyContinue
    Remove-Item Env:TEST_SEED_PASSWORD -ErrorAction SilentlyContinue
}
```

La suite real no usa mocks. Incluye login de cuatro usuarios, CRUD/RBAC,
token inválido, token realmente expirado, usuario desactivado, multirrol,
logout y revocación/restauración de OPERADOR con el mismo token. Respeta
el rate limit mediante pausas de 0.75 s (aproximadamente dos minutos en total).
Opcionalmente configura `TEST_USER_SERVICE_URL` y `TEST_PRODUCT_SERVICE_URL`.

La ejecución modifica temporalmente el estado de `mgomez` y la asignación de
OPERADOR de `amendoza`, restaurándolos con `finally`, y cierra sesión de `cvega`.
Usa cuentas de práctica sin actividad concurrente. Crea recursos con un prefijo
UUID y elimina únicamente esos recursos mediante la API. El borrado lógico
conserva esos registros de prueba como exige el CRUD existente. Si se interrumpe
el proceso o cae NestJS durante la restauración, aplica manualmente el paso 8 y
`PATCH /api/v1/users/UUID_CLIENTE` con `{"estado":true}`.

La suite real no apaga servicios compartidos: caída y timeout se comprueban
unitariamente y con el paso 10 en la demostración. No se ejecutaron migraciones
destructivas, borrados de volúmenes, commits ni operaciones remotas.
