# SecureShop · Evaluación Conjunta U2

SecureShop integra Usuarios, Productos y Órdenes. Órdenes registra un comprobante con los datos de facturación, calcula los importes con precios de catálogo y conserva el historial de decisiones del recaudador.

## Integrantes

- Diany Guerra ([DianyGuerra](https://github.com/DianyGuerra)).
- Paul Sebastián Moreno Navarrete ([PaulMoreno21](https://github.com/PaulMoreno21)),
Aportes: creación e integración del API gateway con Traefik, desarrollo de las pruebas unitarias y contribución en la matriz STRIDE.


## Arranque reproducible

### Requisitos

- Windows: Git, Docker Desktop iniciado con contenedores Linux y OpenSSL 3 disponible en el PATH de PowerShell.
- Linux: Git, Docker Engine con el plugin Docker Compose v2 y OpenSSL 3. El usuario debe poder ejecutar Docker.
- Acceso a Internet durante la primera construcción para descargar imágenes y dependencias. Puerto local 8088 disponible.

Comprueba `docker compose version` y `openssl version`. No necesitas instalar Node, Python ni PostgreSQL en el equipo para levantar las APIs: se ejecutan en contenedores. Python 3.12 solo es necesario si ejecutas las pruebas Python directamente en el host.

### Windows · PowerShell

```powershell
git clone https://github.com/DianyGuerra/SecureShop_ConjuntaU2.git
cd SecureShop_ConjuntaU2
Copy-Item .env.example .env
notepad .env
```

Completa todas las variables vacías antes de continuar. Ejecuta `openssl rand -hex 32` una vez por cada contraseña o clave y pega un valor distinto en cada variable. `BOOTSTRAP_ADMIN_PASSWORD` y `BOOTSTRAP_REVIEWER_PASSWORD` son las contraseñas iniciales de `shop-admin` y `shop-recaudador`.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\order-service\New-ComposeTls.ps1
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
```

La opción de ejecución de PowerShell solo se aplica a ese proceso. El generador crea la CA y certificados separados para Usuarios, Productos, Órdenes y Traefik. Si ya tienes una CA local, sigue los [pasos de actualización de certificados](api-gateway/README.md#actualizar-los-certificados).

### Linux · Terminal

```sh
git clone https://github.com/DianyGuerra/SecureShop_ConjuntaU2.git
cd SecureShop_ConjuntaU2
cp .env.example .env
nano .env
```

Completa todas las variables vacías con valores distintos generados mediante `openssl rand -hex 32`, igual que en Windows. Puedes utilizar otro editor en lugar de `nano`.

```sh
chmod 600 .env
sh order-service/New-ComposeTls.sh
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
```

La carpeta `.tls` queda restringida al usuario que genera los certificados. No generes los certificados con `sudo` si luego ejecutarás Compose como otro usuario. En distribuciones con SELinux, los montajes de archivos locales pueden requerir configuración adicional de etiquetas.

### Probar el proyecto

Compose arranca las tres bases. `users-init` prepara las cuentas y roles de prueba, `orders-init` prepara el esquema y la cuenta de ejecución de Órdenes, y Productos carga el catálogo de ejemplo. Abre [Swagger del gateway](https://127.0.0.1:8088/docs/) y selecciona Usuarios, Productos u Órdenes.

Importa únicamente el certificado público `.tls/ca.crt` como autoridad de confianza: en Windows, en el almacén de entidades raíz del usuario actual; en Linux, en el almacén de autoridades que utilice tu navegador. No importes ni compartas las claves `.key`. Como comprobación de terminal, Windows puede usar `curl.exe --cacert .tls/ca.crt https://127.0.0.1:8088/api/v1/health`; Linux puede usar `curl --cacert .tls/ca.crt https://127.0.0.1:8088/api/v1/health`.

En Usuarios, ejecuta `POST /api/v1/auth/login` con `identifier: shop-admin` y la contraseña configurada en `BOOTSTRAP_ADMIN_PASSWORD`. Copia `accessToken` en **Authorize**, sin escribir `Bearer`. El administrador registra compradores; un comprador crea órdenes y `shop-recaudador` las decide. Consulta el [plan de pruebas](PLAN_PRUEBAS_SEGURIDAD.md) para el flujo completo.

Traefik es la única entrada publicada por defecto. Consulta [rutas, seguridad y verificación del gateway](api-gateway/README.md). Para usar los puertos independientes del plan manual, habilita `compose.direct.yaml`.

### Reinicio, diagnóstico y conservación de datos

Estos comandos sirven en ambos sistemas desde la raíz del repositorio:

```sh
docker compose up -d --wait
docker compose logs --tail 100 gateway users products orders
docker compose down
```

`down` conserva los volúmenes. No uses `down --volumes` si quieres conservar las bases. En una instalación existente conserva el `.env` y los certificados: cambiar las contraseñas del archivo no cambia las de una base ya inicializada. Para incorporar cambios de código utiliza `docker compose up -d --build --wait`.

Si 8088 está ocupado, cambia `GATEWAY_PORT` en `.env` y en la URL del navegador. Si Docker informa un solapamiento de redes, cambia juntos `GATEWAY_SUBNET` y `GATEWAY_IP` para usar una red libre. Si vienes del Compose anterior, ejecuta `docker compose down` antes de levantar la nueva red.

Cada máquina genera su propio `.env` y `.tls`: están excluidos de Git. Las instrucciones se aplican a una copia que incluya los archivos actuales del gateway; los cambios locales deben estar publicados en el repositorio para que otra persona los obtenga con `git clone`.

## Demostración y verificaciones

- [Suite unitaria de los 18 casos STRIDE](PRUEBAS_STRIDE.md): `docker compose -f compose.stride.yaml up --build --abort-on-container-failure`. Funciona sin levantar las APIs ni cargar datos.

- [Plan de pruebas de seguridad](PLAN_PRUEBAS_SEGURIDAD.md) con la secuencia manual, cuerpos de ejemplo, estados esperados y consultas de evidencia.
- [Matriz STRIDE](STRIDE_ORDER_SERVICE.md) y [resultados registrados](RESULTADOS_VERIFICACION.md).
- `python order-service/tests/verify_local_swagger.py` comprueba la documentación de las tres APIs y el requisito de JWT en sus rutas protegidas.
- La [seed de Órdenes](order-service/README.md#seed-de-órdenes-para-la-demo) prepara al comprador de prueba y dos órdenes pendientes por la API después de que estén listos Usuarios y Productos. Las mismas dos órdenes se recuperan en cada ejecución.
- En un Compose desechable, [verify_live.py](order-service/tests/verify_live.py) verifica alta, roles, autorización, inventario, auditoría y revocación.
- Pruebas locales de desarrollo: `python -m unittest discover -s tests -p test_orders.py` en `order-service`, `python -m pytest tests -q` en `product-service` y `npm test` en `ms-users-nestjs`.

## Estado de la entrega

La matriz documenta 18 amenazas de Órdenes, tres por cada categoría STRIDE, incluyendo el efecto de sus dependencias de identidad, catálogo e inventario. La [suite de integridad](RESULTADOS_VERIFICACION.md#integridad-y-reversión-en-postgresql) ejecutó 13 verificaciones directas en PostgreSQL, incluida una reversión observada desde una conexión independiente. La [salida de PostgreSQL](evidencias/postgres-integridad.txt) acompaña el código de prueba. El Compose publica únicamente el gateway Traefik en loopback. Su incorporación es una decisión de arquitectura; el PDF no lo exige.

Los valores de ejemplo se mantienen en `.env.example`. Los archivos `.env`, las claves TLS y los volúmenes locales se generan en cada entorno.
