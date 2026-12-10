// Test helper executed only inside User Service. Never import its secret into
// Product Service. The integration runner captures stdout; do not run directly
// in a terminal or print this helper's output in logs.
import { config } from 'dotenv';
import { JwtService } from '@nestjs/jwt';

config({ quiet: true });
const userId = process.argv[2];
if (!/^[0-9a-f-]{36}$/i.test(userId ?? '') || !process.env.JWT_SECRET) {
  process.stderr.write('Test helper requires a user UUID and User Service .env');
  process.exit(1);
}
const jwt = new JwtService({ secret: process.env.JWT_SECRET });
const token = await jwt.signAsync({ sub: userId, username: 'expired-test',
  tokenVersion: 0, typ: 'access' }, {
  algorithm: 'HS256', issuer: process.env.JWT_ISSUER ?? 'user-service',
  audience: process.env.JWT_AUDIENCE ?? 'secure-shop-api', expiresIn: -1,
});
process.stdout.write(token);
