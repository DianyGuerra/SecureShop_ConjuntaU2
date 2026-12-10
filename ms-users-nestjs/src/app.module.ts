import { MiddlewareConsumer, Module, NestModule } from '@nestjs/common';
import { ConfigModule, ConfigService } from '@nestjs/config';
import { APP_GUARD } from '@nestjs/core';
import { ThrottlerGuard, ThrottlerModule } from '@nestjs/throttler';
import { TypeOrmModule } from '@nestjs/typeorm';
import { AuthController } from './auth/auth.controller.js';
import { authenticationTracker } from './auth/authentication-tracker.js';
import { envSchema } from './config/env.schema.js';
import { RolesModule } from './roles/roles.module.js';
import { UserRolesModule } from './user-roles/user-roles.module.js';
import { UsersModule } from './users/users.module.js';
import { RequestIdMiddleware } from './common/middleware/request-id/request-id.middleware.js';
import { AuthModule } from './auth/auth.module.js';
import { JwtAuthGuard } from './auth/guards/jwt-auth/jwt-auth.guard.js';
import { RolesGuard } from './auth/guards/roles/roles.guard.js';
import { AppController } from './app.controller.js';

@Module({
  imports: [
    ConfigModule.forRoot({
      isGlobal: true,
      cache: true,
      validationSchema: envSchema,
    }),

    TypeOrmModule.forRootAsync({
      inject: [ConfigService],

      useFactory: (config: ConfigService) => ({
        type: 'postgres',
        host: config.getOrThrow<string>('DB_HOST'),
        port: Number(config.getOrThrow('DB_PORT')),
        username: config.getOrThrow<string>('DB_USERNAME'),
        password: config.getOrThrow<string>('DB_PASSWORD'),
        database: config.getOrThrow<string>('DB_DATABASE'),
        autoLoadEntities: true,

        /*
         * Secure by Design:
         * nunca modificar automáticamente
         * el esquema.
         */
        synchronize: config.get<string>('DB_SYNCHRONIZE') === 'true',
        retryAttempts: 5,
        retryDelay: 2000,
        // Query errors may contain parameters such as password hashes.
        logging: false,
        ssl:
          config.get<string>('DB_SSL') === 'true'
            ? {
                rejectUnauthorized: true,
              }
            : false,
        extra: {
          max: 10,
          connectionTimeoutMillis: 5000,
          idleTimeoutMillis: 30000,
        },
      }),
    }),

    ThrottlerModule.forRootAsync({
      inject: [ConfigService],
      useFactory: (config: ConfigService) => {
        const orders = { service: 'orders' as const, key: config.get<string>('ORDERS_IDENTITY_KEY') };
        const products = { service: 'products' as const, key: config.get<string>('PRODUCTS_IDENTITY_KEY') };
        if (orders.key && orders.key === products.key) {
          throw new Error('Usuarios requiere claves distintas para Órdenes y Productos');
        }
        return [{
          ttl: Number(config.getOrThrow('RATE_LIMIT_TTL_MS')),
          limit: Number(config.getOrThrow('RATE_LIMIT_MAX')),
          blockDuration: Number(config.getOrThrow('RATE_LIMIT_BLOCK_MS')),
          getTracker: (request, context) => {
            const handler = context.getHandler();
            const relays = context.getClass() === AuthController
              ? handler === AuthController.prototype.me
                ? [orders, products]
                : handler === AuthController.prototype.login ? [orders] : []
              : [];
            return authenticationTracker(
              { headers: request.headers, ip: request.ip, secure: request.secure },
              relays,
            );
          },
        }];
      },
    }),
    UsersModule,
    RolesModule,
    UserRolesModule,
    AuthModule,
  ],
  controllers: [AppController],
  providers: [
    /*
     * 1. Rate Limiting
     */
    {
      provide: APP_GUARD,

      useClass: ThrottlerGuard,
    },

    /*
     * 2. Autenticación JWT
     */
    {
      provide: APP_GUARD,

      useClass: JwtAuthGuard,
    },

    /*
     * 3. Autorización por roles
     */
    {
      provide: APP_GUARD,

      useClass: RolesGuard,
    },
  ],
})
export class AppModule implements NestModule {
  configure(consumer: MiddlewareConsumer) {
    consumer.apply(RequestIdMiddleware).forRoutes('*');
  }
}
