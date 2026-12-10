import { ConfigService } from '@nestjs/config';
import { JwtService } from '@nestjs/jwt';
import { UnauthorizedException } from '@nestjs/common';
import * as argon2 from 'argon2';
import { AuthService } from './auth.service.js';
import { JwtStrategy } from './strategies/jwt.strategy/jwt.strategy.js';
import { UsersService } from '../users/users.service.js';

// Unit tests use the actual Argon2, JWT signing and Passport signature/expiry
// validation; only persistence is replaced. No production secret is loaded.
const secret = 'unit-test-only-secret-at-least-32-characters';
const config = new ConfigService({ JWT_SECRET: secret, JWT_ISSUER: 'test-users',
  JWT_AUDIENCE: 'test-api', JWT_EXPIRES_IN_SECONDS: 900 });
const jwt = new JwtService({ secret, signOptions: {
  algorithm: 'HS256', issuer: 'test-users', audience: 'test-api', expiresIn: 900,
} });
const id = 'ddab9f19-7443-4d23-a921-17371e9e187f';
let user: any;
let users: UsersService;
let service: AuthService;
let findActiveWithRoles: ReturnType<typeof vi.fn>;

async function authenticate(token: string): Promise<any> {
  const strategy = new JwtStrategy(config, users);
  return new Promise((resolve, reject) => {
    strategy.success = (identity) => resolve(identity);
    strategy.fail = () => reject(new UnauthorizedException());
    strategy.error = (error) => reject(error);
    strategy.authenticate({ headers: { authorization: `Bearer ${token}` } } as any);
  });
}

beforeEach(async () => {
  user = { id, username: 'unit-user', email: 'unit@example.com', tokenVersion: 0,
    passwordHash: await argon2.hash('unit-test-password'),
    userRoles: [{ estado: true, role: { estado: true, rol: 'OPERADOR' } },
      { estado: true, role: { estado: true, rol: 'CLIENTE' } },
      { estado: false, role: { estado: true, rol: 'ADMIN' } },
      { estado: true, role: { estado: false, rol: 'ADMIN' } }],
  };
  findActiveWithRoles = vi.fn(async () => user);
  users = {
    findForAuthentication: vi.fn(async () => user),
    findActiveWithRoles,
    incrementTokenVersion: vi.fn(async () => { user.tokenVersion += 1; }),
  } as unknown as UsersService;
  service = new AuthService(users, jwt, config);
  await service.onModuleInit();
});

it.each(['ADMIN', 'OPERADOR', 'CLIENTE'])('logs in %s without embedding roles in JWT', async (role) => {
  user.userRoles = [{ estado: true, role: { estado: true, rol: role } }];
  const result = await service.login({ identifier: 'unit-user', password: 'unit-test-password' });
  expect(result.user.roles).toEqual([role]);
  const payload = jwt.verify(result.accessToken);
  expect(payload.roles).toBeUndefined();
  expect(payload.sub).toBe(id);
  expect((await authenticate(result.accessToken)).roles).toEqual([role]);
});

it('rejects incorrect passwords and nonexistent or disabled users', async () => {
  await expect(service.login({ identifier: 'unit-user', password: 'wrong' }))
    .rejects.toBeInstanceOf(UnauthorizedException);
  user = null; // findForAuthentication excludes inactive / deleted users in DB.
  await expect(service.login({ identifier: 'missing', password: 'wrong' }))
    .rejects.toBeInstanceOf(UnauthorizedException);
});

it('revokes the same signed token immediately after logout', async () => {
  const { accessToken } = await service.login({ identifier: 'unit-user', password: 'unit-test-password' });
  expect((await authenticate(accessToken)).userId).toBe(id);
  await service.logout(id);
  await expect(authenticate(accessToken)).rejects.toBeInstanceOf(UnauthorizedException);
});

it('loads current roles each time and accepts multiple active roles', async () => {
  const token = await jwt.signAsync({ sub: id, tokenVersion: 0, typ: 'access', roles: ['ADMIN'] });
  expect((await authenticate(token)).roles).toEqual(['OPERADOR', 'CLIENTE']);
  user.userRoles = [{ estado: true, role: { estado: true, rol: 'CLIENTE' } }];
  expect((await authenticate(token)).roles).toEqual(['CLIENTE']);
  expect(findActiveWithRoles).toHaveBeenCalledTimes(2);
});

it('rejects a deactivated user with a still valid JWT', async () => {
  const token = await jwt.signAsync({ sub: id, tokenVersion: 0, typ: 'access' });
  user = null;
  await expect(authenticate(token)).rejects.toBeInstanceOf(UnauthorizedException);
});

it('rejects a genuinely expired, correctly signed JWT', async () => {
  const token = await jwt.signAsync({ sub: id, tokenVersion: 0, typ: 'access' }, { expiresIn: -1 });
  await expect(authenticate(token)).rejects.toBeInstanceOf(UnauthorizedException);
  expect(findActiveWithRoles).not.toHaveBeenCalled();
});

it('rejects invalid signatures and malformed JWTs', async () => {
  const token = await jwt.signAsync({ sub: id, tokenVersion: 0, typ: 'access' },
    { secret: 'different-unit-test-secret-with-32-characters' });
  await expect(authenticate(token)).rejects.toBeInstanceOf(UnauthorizedException);
  await expect(authenticate('invalid')).rejects.toBeInstanceOf(UnauthorizedException);
});

it.each([{ issuer: 'wrong' }, { audience: 'wrong' }])('rejects incorrect JWT context %j', async (options) => {
  const token = await jwt.signAsync({ sub: id, tokenVersion: 0, typ: 'access' }, options);
  await expect(authenticate(token)).rejects.toBeInstanceOf(UnauthorizedException);
});

it('rejects tokens of the wrong type', async () => {
  const token = await jwt.signAsync({ sub: id, tokenVersion: 0, typ: 'refresh' });
  await expect(authenticate(token)).rejects.toBeInstanceOf(UnauthorizedException);
});
