# Microservicio de Autenticación

Consulta [la guía de integración JWT](../GUIA_INTEGRACION_JWT.md) para levantar
ambos servicios y demostrar RBAC, logout y revocación de roles.
La sincronización automática del esquema está desactivada por defecto
(`DB_SYNCHRONIZE=false`). Conserva las tablas existentes.
Ejecuta el seed solo al preparar una base nueva para la práctica: el seed actual
restablece contraseñas y datos de usuarios existentes.
Consulta [los resultados de verificación](../RESULTADOS_VERIFICACION.md).

Clonar el repositorio

```
git clone tu_repo
cd tu repo
```

Levantar la base de datos
```
docker compose up -d
```

Ejecutar el archivo de siembra

```
npm run seed
```

Levantar la aplicación:
```
npm run start:dev
```

Acceder a la aplicación:

`User Service: http://localhost:3001/api/v1`

`User Service: http://localhost:3001/api/v1`
