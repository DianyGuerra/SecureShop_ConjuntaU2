import { normalizeIp } from '@nestjs/throttler';
import { timingSafeEqual } from 'node:crypto';
import { isIP } from 'node:net';
import type { Request } from 'express';

type Relay = { service: 'orders' | 'products'; key?: string };

export function authenticationTracker(
  request: Pick<Request, 'headers' | 'ip' | 'secure'>,
  relays: ReadonlyArray<Relay>,
): string {
  if (request.secure) {
    for (const { service, key } of relays) {
      const presented = request.headers[`x-${service}-identity-key`];
      const clientIp = request.headers[`x-${service}-client-ip`];
      if (
        key && key.length >= 32 &&
        typeof presented === 'string' &&
        typeof clientIp === 'string' &&
        isIP(clientIp)
      ) {
        const expected = Buffer.from(key);
        const received = Buffer.from(presented);
        if (received.length === expected.length && timingSafeEqual(received, expected)) {
          return `${service}:${normalizeIp(clientIp)}`;
        }
      }
    }
  }
  return normalizeIp(request.ip ?? '');
}
