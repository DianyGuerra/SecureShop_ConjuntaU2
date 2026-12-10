import { expect, it } from 'vitest';
import { authenticationTracker } from './authentication-tracker.js';

it('separates trusted HTTPS clients and ignores untrusted forwarding headers', () => {
  const key = 'a'.repeat(32);
  const orders = [{ service: 'orders', key }] as const;
  const productsKey = 'b'.repeat(32);
  const products = { service: 'products', key: productsKey } as const;
  const request = {
    ip: '192.0.2.10',
    secure: true,
    headers: {
      'x-orders-identity-key': key,
      'x-orders-client-ip': '192.0.2.20',
    },
  };
  expect(authenticationTracker(request, orders)).toBe('orders:192.0.2.20');
  const otherClient = { ...request, headers: { ...request.headers, 'x-orders-client-ip': '192.0.2.21' } };
  expect(authenticationTracker(otherClient, orders)).toBe('orders:192.0.2.21');
  expect(authenticationTracker(request, [{ service: 'orders', key: productsKey }])).toBe('192.0.2.10');
  expect(authenticationTracker({ ...request, secure: false }, orders)).toBe('192.0.2.10');
  const invalidIp = { ...request, headers: { ...request.headers, 'x-orders-client-ip': '192.0.2.20, 192.0.2.21' } };
  expect(authenticationTracker(invalidIp, orders)).toBe('192.0.2.10');
  const forwardedByProducts = {
    ...request,
    headers: { 'x-products-identity-key': productsKey, 'x-products-client-ip': '192.0.2.20' },
  };
  expect(authenticationTracker(forwardedByProducts, [...orders, products])).toBe('products:192.0.2.20');
  expect(authenticationTracker(forwardedByProducts, orders)).toBe('192.0.2.10');
});
