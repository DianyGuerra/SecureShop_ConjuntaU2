# Microservicio de Usuarios y autenticación

Usuarios es la fuente de identidad y roles para Productos y Órdenes. Sigue el [README raíz](../README.md#arranque-reproducible) para clonar y levantar el proyecto en Windows o Linux, generar certificados y preparar `.env`.

## Ejecución integrada

Desde la raíz y con la configuración y los certificados preparados:

```sh
docker compose up -d --build --wait
docker compose ps
```

Abre [Swagger del gateway](https://127.0.0.1:8088/docs/) y selecciona **Usuarios**. Traefik conecta por HTTPS a Usuarios, verifica su certificado y reenvía las rutas `/api/v1/auth`, `/users`, `/roles` y `/user-roles`, todas bajo `/api/v1`.

`users-init` ejecuta `bootstrap-orders.js` para preparar el esquema y las cuentas de la demostración. La API se ejecuta con `DB_SYNCHRONIZE=false`. No necesitas ejecutar el seed antiguo con npm para el Compose integrado.

## Cuentas y sesión

| Cuenta | Contraseña inicial | Rol |
| --- | --- | --- |
| shop-admin | BOOTSTRAP_ADMIN_PASSWORD del .env raíz | ADMIN |
| shop-recaudador | BOOTSTRAP_REVIEWER_PASSWORD del .env raíz | RECAUDADOR |

Para iniciar sesión envía en Swagger `POST /api/v1/auth/login` con `identifier` y `password`. Copia `accessToken` en **Authorize**. La ruta `GET /api/v1/auth/me` devuelve la identidad y los roles vigentes. `POST /api/v1/auth/logout` invalida las sesiones anteriores mediante la versión del token.

Usuarios verifica firma, expiración, emisor, audiencia, cuenta activa y versión de sesión. Los roles se obtienen de la base en cada solicitud. Órdenes y Productos aplican además sus propias reglas de acceso.

Las contraseñas iniciales no se reemplazan automáticamente al reutilizar cuentas existentes. Conserva las credenciales del entorno; cambiar solo `.env` no cambia las contraseñas de PostgreSQL ni de una cuenta ya creada.

## Diagnóstico y pruebas

Desde la raíz:

```sh
docker compose logs --tail 100 users users-init
docker compose -f compose.stride.yaml run --rm --build users-tests
```

La salud pública está en `https://127.0.0.1:8088/api/v1/health`. La prueba STRIDE usa Vitest y persistencia sustituida, sin cargar credenciales reales.

Para desarrollo local, con Node/npm instalados, ejecuta desde esta carpeta:

```sh
npm ci
npm test
npm run build
npm run lint
```

`npm run test:e2e` necesita una base y configuración de prueba disponibles. El Compose de esta carpeta y `example.env.dist` son para desarrollo separado. El seed antiguo `npm run seed` puede restablecer contraseñas y datos de las cuentas de práctica: no lo uses para actualizar un Compose con datos que quieras conservar.

[Integración JWT](../docs/GUIA_INTEGRACION_JWT.md) · [Pruebas STRIDE](../PRUEBAS_STRIDE.md) · [Resultados](../RESULTADOS_VERIFICACION.md)
