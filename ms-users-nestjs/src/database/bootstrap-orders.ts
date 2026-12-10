import { NestFactory } from '@nestjs/core';
import * as argon2 from 'argon2';
import { DataSource } from 'typeorm';
import { AppModule } from '../app.module.js';
import { Role } from '../roles/entities/role.entity.js';
import { UserRole } from '../user-roles/entities/user-role.entity.js';
import { User } from '../users/entities/user.entity.js';

const accounts = [
  {
    username: 'shop-admin', nombres: 'Admin', apellidos: 'SecureShop',
    cedula: '1712345600', telefono: '0997000101', role: 'ADMIN',
    password: process.env.BOOTSTRAP_ADMIN_PASSWORD,
  },
  {
    username: 'shop-recaudador', nombres: 'Recaudador', apellidos: 'SecureShop',
    cedula: '1712345618', telefono: '0997000102', role: 'RECAUDADOR',
    password: process.env.BOOTSTRAP_REVIEWER_PASSWORD,
  },
] as const;

const app = await NestFactory.createApplicationContext(AppModule, { logger: ['error', 'warn'] });
try {
  const source = app.get(DataSource);
  const runner = source.createQueryRunner();
  try {
    const tables = await runner.getTables(['users', 'roles', 'user_roles']);
    if (tables.length === 0) {
      await source.synchronize();
    } else if (tables.length !== 3) {
      throw new Error('El esquema de Usuarios está incompleto');
    }
  } finally {
    await runner.release();
  }
  await source.transaction(async (manager) => {
    const roles = manager.getRepository(Role);
    const users = manager.getRepository(User);
    const rolesByName = new Map<string, Role>();
    for (const name of ['ADMIN', 'CLIENTE', 'OPERADOR', 'RECAUDADOR']) {
      const role = (await roles.findOne({ where: { rol: name }, withDeleted: true }))
        ?? await roles.save(roles.create({ rol: name }));
      rolesByName.set(name, role);
    }
    for (const account of accounts) {
      if (await users.exists({ where: { username: account.username }, withDeleted: true })) {
        continue;
      }
      if (!account.password || account.password.length < 12 || account.password.length > 128) {
        throw new Error(`Configura una contraseña de arranque válida para ${account.username}`);
      }
      const role = rolesByName.get(account.role);
      if (!role || !role.estado || role.fechaEliminacion) {
        throw new Error(`El rol ${account.role} debe estar activo`);
      }
      const user = await users.save(users.create({
        username: account.username, nombres: account.nombres, apellidos: account.apellidos,
        cedula: account.cedula, telefono: account.telefono, fechaNacimiento: '1990-01-01',
        email: `${account.username}@example.test`,
        passwordHash: await argon2.hash(account.password, { type: argon2.argon2id }),
      }));
      await manager.getRepository(UserRole).save({ userId: user.id, roleId: role.id });
    }
  });
} finally {
  await app.close();
}
