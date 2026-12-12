# SecureShop · Evaluación Conjunta U2

SecureShop integra Usuarios, Productos y Órdenes. Órdenes registra un comprobante con los datos de facturación, calcula los importes con precios de catálogo y conserva el historial de decisiones del recaudador.

## Integrantes

- Diany Guerra ([DianyGuerra](https://github.com/DianyGuerra)).
- Paul Sebastián Moreno Navarrete ([PaulMoreno21](https://github.com/PaulMoreno21)).

## Aportes individuales

### Diany Guerra

- Creación del microservicio de Órdenes.
- Implementación de los certificados TLS.
- Desarrollo de las suites de pruebas de Postman y PostgreSQL.
- Contribución en la matriz STRIDE.

### Paul Sebastián Moreno Navarrete

- Creación e integración del API gateway con Traefik.
- Creación y ejecución de las pruebas unitarias.
- Contribución en la matriz STRIDE.

## Arranque reproducible

Elige **una sola sección**, según tu sistema: [Windows](#ejecutar-en-windows) o [Linux](#ejecutar-en-linux). Cada una incluye preparación del `.env`, certificados, arranque, comprobación y actualización.

Se requiere acceso a Internet para descargar imágenes y dependencias. El puerto 8088 debe estar libre. Las APIs y PostgreSQL se ejecutan en contenedores; no necesitas instalar Node, Python ni PostgreSQL en el host para levantar el proyecto.

### Ejecutar en Windows

Necesitas Git, Docker Desktop iniciado con contenedores Linux y OpenSSL 3 en el PATH de PowerShell.

**1. Comprueba las herramientas.**

```powershell
git --version
docker compose version
openssl version
```

Si OpenSSL está instalado con Git pero no aparece en PowerShell, agrega su ubicación habitual a esta terminal y repite la comprobación:

```powershell
$env:Path = 'C:\Program Files\Git\usr\bin;' + $env:Path
openssl version
```

Si Git está instalado en otra ubicación, utiliza la ruta real de su carpeta `usr\bin` o la de tu instalación de OpenSSL 3.

**2. Clona el proyecto y copia la plantilla de configuración.**

```powershell
git clone https://github.com/DianyGuerra/SecureShop_ConjuntaU2.git
cd SecureShop_ConjuntaU2
Copy-Item .env.example .env
notepad .env
```

Completa todas las variables vacías y guarda el archivo antes de continuar. Genera un valor distinto para cada clave o contraseña con `openssl rand -hex 32`. Las variables `BOOTSTRAP_ADMIN_PASSWORD` y `BOOTSTRAP_REVIEWER_PASSWORD` definen las contraseñas iniciales de `shop-admin` y `shop-recaudador`.

Si ya tienes un `.env` configurado, consérvalo y añade solo las variables que falten.

**3. Genera los certificados y levanta el proyecto.**

Estos comandos son para una instalación sin carpeta `.tls`. Si ya existe, consulta la actualización de certificados de Windows más abajo.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\order-service\New-ComposeTls.ps1
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
```

La opción de ejecución de PowerShell solo se aplica a ese proceso. El generador prepara la CA y los certificados separados de Usuarios, Productos, Órdenes y Traefik.

**4. Comprueba HTTPS y abre Swagger.**

```powershell
curl.exe --cacert .tls/ca.crt https://127.0.0.1:8088/api/v1/health
curl.exe --cacert .tls/ca.crt https://127.0.0.1:8088/api/v1/health/products
curl.exe --cacert .tls/ca.crt https://127.0.0.1:8088/health
```

Importa únicamente `.tls\ca.crt` como autoridad raíz de confianza del usuario actual. No importes claves privadas. Abre [Swagger](https://127.0.0.1:8088/docs/) y sigue [Probar el proyecto](#probar-el-proyecto).

**5. Ejecuta las pruebas unitarias cuando quieras comprobar los 18 casos STRIDE.**

```powershell
docker compose -f compose.stride.yaml up --build --abort-on-container-failure
```

Estas pruebas no necesitan las APIs ni modifican sus bases. [Guía de pruebas](PRUEBAS_STRIDE.md).

**Reinicio y diagnóstico en Windows.** Desde la raíz, usa el comando correspondiente a la operación que necesites:

```powershell
# Iniciar de nuevo
docker compose up -d --wait

# Consultar errores
docker compose logs --tail 100 gateway users products orders

# Detener conservando las bases
docker compose down
```

#### Actualizar certificados en Windows

Si ya existen los nueve archivos TLS y siguen vigentes, no los generes otra vez. Si faltan los pares de Órdenes o Traefik y conservas la clave privada que corresponde a `.tls/ca.crt`, puedes añadirlos sin reemplazar los demás:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\order-service\New-ComposeTls.ps1 -CaKeyFile 'C:\ruta\privada\ca.key'
docker compose up -d --build --wait
```

Reemplaza la ruta por la real. La clave de la CA no es la clave de una API.

Si no tienes la clave de firma, genera un juego completo nuevo:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\order-service\New-ComposeTls.ps1 -OutputDirectory .tls-nueva
```

Solo si la generación termina correctamente, reemplaza el juego completo conservando el anterior como respaldo:

```powershell
docker compose stop users products orders gateway
Rename-Item .tls ".tls-respaldo-$(Get-Date -Format yyyyMMddHHmmss)"
Rename-Item .tls-nueva .tls
docker compose up -d --build --wait
```

Importa el nuevo `.tls\ca.crt` en el almacén de confianza. Las bases y sus volúmenes se conservan.

### Ejecutar en Linux

Necesitas Git, Docker Engine con el plugin Docker Compose v2 y OpenSSL 3. Tu usuario debe poder ejecutar Docker.

**1. Comprueba las herramientas.**

```sh
git --version
docker compose version
openssl version
```

**2. Clona el proyecto y copia la plantilla de configuración.**

```sh
git clone https://github.com/DianyGuerra/SecureShop_ConjuntaU2.git
cd SecureShop_ConjuntaU2
cp .env.example .env
chmod 600 .env
nano .env
```

Puedes usar otro editor. Completa todas las variables vacías y guarda el archivo antes de continuar. Genera un valor distinto para cada clave o contraseña con `openssl rand -hex 32`. Las variables `BOOTSTRAP_ADMIN_PASSWORD` y `BOOTSTRAP_REVIEWER_PASSWORD` definen las contraseñas iniciales de `shop-admin` y `shop-recaudador`.

Si ya tienes un `.env` configurado, consérvalo y añade solo las variables que falten.

**3. Genera los certificados y levanta el proyecto.**

Estos comandos son para una instalación sin carpeta `.tls`. Si ya existe, consulta la actualización de certificados de Linux más abajo.

```sh
sh order-service/New-ComposeTls.sh
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
```

El generador prepara la CA y los certificados separados de Usuarios, Productos, Órdenes y Traefik. La carpeta `.tls` queda restringida al usuario que la genera. No uses `sudo` para generarlos si después ejecutarás Compose como otro usuario. En distribuciones con SELinux, los montajes locales pueden requerir configuración adicional de etiquetas.

**4. Comprueba HTTPS y abre Swagger.**

```sh
curl --cacert .tls/ca.crt https://127.0.0.1:8088/api/v1/health
curl --cacert .tls/ca.crt https://127.0.0.1:8088/api/v1/health/products
curl --cacert .tls/ca.crt https://127.0.0.1:8088/health
```

Importa únicamente `.tls/ca.crt` como autoridad de confianza en el almacén utilizado por tu navegador. No importes claves privadas. Abre [Swagger](https://127.0.0.1:8088/docs/) y sigue [Probar el proyecto](#probar-el-proyecto).

**5. Ejecuta las pruebas unitarias cuando quieras comprobar los 18 casos STRIDE.**

```sh
docker compose -f compose.stride.yaml up --build --abort-on-container-failure
```

Estas pruebas no necesitan las APIs ni modifican sus bases. [Guía de pruebas](PRUEBAS_STRIDE.md).

**Reinicio y diagnóstico en Linux.** Desde la raíz, usa el comando correspondiente a la operación que necesites:

```sh
# Iniciar de nuevo
docker compose up -d --wait

# Consultar errores
docker compose logs --tail 100 gateway users products orders

# Detener conservando las bases
docker compose down
```

#### Actualizar certificados en Linux

Si ya existen los nueve archivos TLS y siguen vigentes, no los generes otra vez. Si faltan los pares de Órdenes o Traefik y conservas la clave privada que corresponde a `.tls/ca.crt`, puedes añadirlos sin reemplazar los demás:

```sh
sh order-service/New-ComposeTls.sh .tls /ruta/privada/ca.key
docker compose up -d --build --wait
```

Reemplaza la ruta por la real. La clave de la CA no es la clave de una API.

Si no tienes la clave de firma, genera un juego completo nuevo:

```sh
sh order-service/New-ComposeTls.sh .tls-nueva
```

Solo si la generación termina correctamente, reemplaza el juego completo conservando el anterior como respaldo:

```sh
docker compose stop users products orders gateway
mv .tls ".tls-respaldo-$(date +%Y%m%d%H%M%S)"
mv .tls-nueva .tls
docker compose up -d --build --wait
```

Importa el nuevo `.tls/ca.crt` en el almacén de confianza del navegador. Las bases y sus volúmenes se conservan.

### API gateway y certificados TLS

Traefik es la única entrada pública en `https://127.0.0.1:8088`. Presenta su propio certificado y conecta por HTTPS a Usuarios, Productos y Órdenes, verificando la CA interna y el nombre de cada servicio. Los JWT y permisos se validan en las APIs. Las bases no publican puertos.

| Archivo en .tls | Uso |
| --- | --- |
| ca.crt | CA pública para verificar los certificados del entorno. |
| users.crt, users.key | Certificado y clave de Usuarios. |
| products.crt, products.key | Certificado y clave de Productos. |
| orders.crt, orders.key | Certificado y clave de Órdenes. |
| gateway.crt, gateway.key | Certificado y clave de Traefik. |

Los scripts y la configuración se versionan; los nueve archivos TLS se generan en cada máquina y no se descargan con `git pull`. Las carpetas `.tls` y `.tls-*` de la raíz están excluidas de Git.

### Actualizar una instalación existente

Conserva el `.env` y los volúmenes. Para completar o rotar certificados sigue solo la sección de tu sistema: [Windows](#actualizar-certificados-en-windows) o [Linux](#actualizar-certificados-en-linux). La [guía TLS](api-gateway/README.md#actualizar-los-certificados) explica cómo conservar una clave de firma cifrada fuera del repositorio.

Cambiar una contraseña en `.env` no cambia una base ya inicializada. No uses `down --volumes` para reiniciar conservando datos. Para incorporar código actualizado utiliza `docker compose up -d --build --wait`.

Si 8088 está ocupado, cambia `GATEWAY_PORT` y la URL del navegador. Si Docker informa un solapamiento de redes, cambia juntos `GATEWAY_SUBNET` y `GATEWAY_IP` para usar una red libre. Si cambias la red de un Compose existente, detenlo con `docker compose down` antes de recrearla.

### Probar el proyecto

Compose arranca las tres bases. `users-init` prepara las cuentas y roles, `orders-init` prepara el esquema y el rol limitado de Órdenes y Productos carga el catálogo.

En [Swagger](https://127.0.0.1:8088/docs/), selecciona Usuarios y ejecuta `POST /api/v1/auth/login` con `identifier: shop-admin` y la contraseña configurada en `BOOTSTRAP_ADMIN_PASSWORD`. Copia `accessToken` en **Authorize**, sin escribir Bearer. Selecciona la API que quieras probar y autoriza también si es necesario.

El administrador registra compradores; un comprador crea órdenes y `shop-recaudador` las decide. El [plan de seguridad](docs/PLAN_PRUEBAS_SEGURIDAD.md) contiene el flujo completo; la [seed de Órdenes](order-service/README.md#seed-de-órdenes-para-la-demo) crea dos pedidos para demostrar ambas decisiones.

Consulta [rutas y seguridad del gateway](api-gateway/README.md). `compose.direct.yaml` habilita puertos independientes solo para diagnóstico.

Cada máquina genera su `.env` y certificados. Los cambios actuales deben publicarse en el repositorio para que otra persona los reciba al clonar.

## Demostración y verificaciones

- [Suite unitaria de los 18 casos STRIDE](PRUEBAS_STRIDE.md): `docker compose -f compose.stride.yaml up --build --abort-on-container-failure`. Funciona sin levantar las APIs ni cargar datos.

- [Plan de pruebas de seguridad](docs/PLAN_PRUEBAS_SEGURIDAD.md) con la secuencia manual, cuerpos de ejemplo, estados esperados y consultas de evidencia.
- [Matriz STRIDE](STRIDE_ORDER_SERVICE.md) y [resultados registrados](RESULTADOS_VERIFICACION.md).
- `python order-service/tests/verify_local_swagger.py` comprueba la documentación de las tres APIs y el requisito de JWT en sus rutas protegidas.
- La [seed de Órdenes](order-service/README.md#seed-de-órdenes-para-la-demo) prepara al comprador de prueba y dos órdenes pendientes por la API después de que estén listos Usuarios y Productos. Las mismas dos órdenes se recuperan en cada ejecución.
- En un Compose desechable, [verify_live.py](order-service/tests/verify_live.py) verifica alta, roles, autorización, inventario, auditoría y revocación.
- Pruebas locales de desarrollo: `python -m unittest discover -s tests -p test_orders.py` en `order-service`, `python -m pytest tests -q` en `product-service` y `npm test` en `ms-users-nestjs`.

- El flujo [security-tests.yml](.github/workflows/security-tests.yml) ejecuta las 18 pruebas STRIDE y las regresiones de Órdenes en cada push y pull request. Para repetir sus comandos localmente, usa los indicados en [Pruebas STRIDE](PRUEBAS_STRIDE.md).

## Estado de la entrega

El procedimiento se comprobó desde una copia sin `.env`, certificados ni bases previas: generación de los nueve archivos TLS, arranque de las APIs y Traefik, Swagger y flujo de compra satisfactorios. El generador PowerShell se ejecutó en Windows PowerShell 5.1 y el de Linux dentro de un contenedor Linux. El alcance y los resultados actuales están en [RESULTADOS_VERIFICACION.md](RESULTADOS_VERIFICACION.md) y en la [evidencia de reproducción](evidencias/reproducibilidad.txt). No se requiere reutilizar certificados ni credenciales de otra máquina.

La matriz documenta 18 amenazas de Órdenes, tres por cada categoría STRIDE, incluyendo el efecto de sus dependencias de identidad, catálogo e inventario. La [suite de integridad](RESULTADOS_VERIFICACION.md#integridad-y-reversión-en-postgresql) ejecutó 13 verificaciones directas en PostgreSQL, incluida una reversión observada desde una conexión independiente. La [salida de PostgreSQL](evidencias/postgres-integridad.txt) acompaña el código de prueba. El Compose publica únicamente el gateway Traefik en loopback. Su incorporación es una decisión de arquitectura; el PDF no lo exige.

Los valores de ejemplo se mantienen en `.env.example`. Los archivos `.env`, las claves TLS y los volúmenes locales se generan en cada entorno.
