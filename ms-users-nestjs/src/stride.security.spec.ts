import 'reflect-metadata';
import { instanceToPlain } from 'class-transformer';
import { ConfigService } from '@nestjs/config';
import { ForbiddenException, UnauthorizedException } from '@nestjs/common';
import { Reflector } from '@nestjs/core';
import type { ExecutionContext } from '@nestjs/common';
import { JwtStrategy } from './auth/strategies/jwt.strategy/jwt.strategy.js';
import { authenticationTracker } from './auth/authentication-tracker.js';
import { User } from './users/entities/user.entity.js';
import type { UsersService } from './users/users.service.js';
import { UserRolesController } from './user-roles/user-roles.controller.js';
import type { UserRolesService } from './user-roles/user-roles.service.js';
import { RolesGuard } from './auth/guards/roles/roles.guard.js';
import type { AuthenticatedUser } from './auth/interfaces/authenticated-user/authenticated-user.interface.js';

function pruebaStride(
  titulo: string, verifica: string, entrada: string, esperado: string,
  ejecutar: () => void | Promise<void>,
) {
  it(titulo, async () => {
    console.info(`${titulo}\nQué verifica: ${verifica}\nEntrada: ${entrada}\nResultado esperado: ${esperado}`);
    try {
      await ejecutar();
      console.info('Resultado: APROBADA');
    } catch (error) {
      console.info('Resultado: FALLIDA');
      throw error;
    }
  });
}

pruebaStride(
  'S1 — Suplantación con una sesión revocada o una cuenta desactivada',
  'la estrategia de autenticación rechaza identidades que ya no son válidas.',
  'versión de sesión vigente, versión revocada y cuenta inexistente o desactivada.',
  'identidad vigente aceptada; los otros casos producen UnauthorizedException.',
  async () => {
  const config = new ConfigService({ JWT_SECRET: 'unit-only-secret-with-32-characters',
    JWT_ISSUER: 'unit', JWT_AUDIENCE: 'unit' });
  const record = { id: 'unit-id', username: 'unit', email: 'unit@example.test', tokenVersion: 1, userRoles: [] };
  const lookup = vi.fn().mockResolvedValue(record);
  const strategy = new JwtStrategy(config, { findActiveWithRoles: lookup } as unknown as UsersService);
  const payload = { sub: record.id, username: record.username, tokenVersion: 1, typ: 'access' as const };
  await expect(strategy.validate(payload)).resolves.toMatchObject({ userId: record.id });
  await expect(strategy.validate({ ...payload, tokenVersion: 0 })).rejects.toBeInstanceOf(UnauthorizedException);
  lookup.mockResolvedValue(null);
  await expect(strategy.validate(payload)).rejects.toBeInstanceOf(UnauthorizedException);
});

pruebaStride(
  'I3 — Divulgación del hash de una contraseña',
  'la serialización excluye el hash aunque exista en la entidad.',
  'entidad de usuario con nombre, correo y hash sensible.',
  'la respuesta conserva el nombre y omite password, passwordHash y el hash sensible.',
  () => {
  const user = Object.assign(new User(), { username: 'unit', email: 'unit@example.test',
    passwordHash: 'sensitive-password-hash' });
  const output = instanceToPlain(user);
  expect(output.username).toBe('unit');
  expect(output).not.toHaveProperty('passwordHash');
  expect(output).not.toHaveProperty('password');
  expect(JSON.stringify(output)).not.toContain('sensitive-password-hash');
});

pruebaStride(
  'D1 — Agotamiento de cuotas compartidas de autenticación',
  'el tracker distingue clientes y rechaza encabezados de identidad no confiables.',
  'dos IP válidas, una clave incorrecta, HTTP y un emisor no autorizado.',
  'clientes válidos separados; los demás casos usan la IP de la conexión.',
  () => {
  const relays = [{ service: 'orders' as const, key: 'a'.repeat(40) }];
  const request = { ip: '192.0.2.1', secure: true, headers: {
    'x-orders-identity-key': 'a'.repeat(40), 'x-orders-client-ip': '192.0.2.20' } };
  const first = authenticationTracker(request, relays);
  expect(first).toBe('orders:192.0.2.20');
  expect(authenticationTracker({ ...request, headers: { ...request.headers,
    'x-orders-client-ip': '192.0.2.21' } }, relays)).not.toBe(first);
  expect(authenticationTracker({ ...request, secure: false }, relays)).toBe(request.ip);
  expect(authenticationTracker({ ...request, headers: { ...request.headers,
    'x-orders-identity-key': 'wrong' } }, relays)).toBe(request.ip);
  expect(authenticationTracker(request, [])).toBe(request.ip);
});

pruebaStride(
  'E3 — Elevación de privilegios al cambiar los propios roles',
  'solo ADMIN gestiona roles y no puede agregarse ni retirarse los propios.',
  'cambios de roles propios, petición de CLIENTE y alta de rol para otro usuario.',
  'cambios propios rechazados sin persistir; CLIENTE bloqueado y ADMIN permitido para otro usuario.',
  async () => {
  const operations = { create: vi.fn(), remove: vi.fn() };
  const controller = new UserRolesController(operations as unknown as UserRolesService);
  const actor: AuthenticatedUser = { userId: 'self', username: 'unit', email: 'unit@example.test', roles: ['ADMIN'] };
  expect(() => controller.create({ userId: 'self', roleId: 'role' }, actor)).toThrow(ForbiddenException);
  await expect(controller.remove('self', 'role', actor)).rejects.toBeInstanceOf(ForbiddenException);
  expect(operations.create).not.toHaveBeenCalled();
  expect(operations.remove).not.toHaveBeenCalled();
  // Exercise the real guard with the controller's real @Roles metadata.
  const guard = new RolesGuard(new Reflector());
  const context = (roles: string[]) => ({ getHandler: () => controller.create,
    getClass: () => UserRolesController,
    switchToHttp: () => ({ getRequest: () => ({ user: { ...actor, roles } }) }),
  }) as unknown as ExecutionContext;
  expect(() => guard.canActivate(context(['CLIENTE']))).toThrow(ForbiddenException);
  expect(guard.canActivate(context(['ADMIN']))).toBe(true);
  controller.create({ userId: 'other', roleId: 'role' }, actor);
  expect(operations.create).toHaveBeenCalledOnce();
});
