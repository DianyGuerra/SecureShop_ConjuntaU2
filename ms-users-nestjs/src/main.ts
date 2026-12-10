import {
  ClassSerializerInterceptor,
  ValidationPipe,
  VersioningType,
} from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { Reflector } from '@nestjs/core';
import { NestFactory } from '@nestjs/core';
import { NestExpressApplication } from '@nestjs/platform-express';
import { DocumentBuilder, SwaggerModule } from '@nestjs/swagger';
import { readFileSync } from 'node:fs';
import { AppModule } from './app.module.js';
import { AllExceptionsFilter } from './common/filters/all-exceptions/all-exceptions.filter.js';

async function bootstrap() {
  const cert = process.env.TLS_CERT_FILE;
  const key = process.env.TLS_KEY_FILE;
  if (Boolean(cert) !== Boolean(key)) {
    throw new Error('TLS_CERT_FILE y TLS_KEY_FILE se deben configurar juntos');
  }
  const httpsOptions = cert && key ? { cert: readFileSync(cert), key: readFileSync(key) } : undefined;
  const app = await NestFactory.create<NestExpressApplication>(AppModule, { httpsOptions });
  const config = app.get(ConfigService);
  const nodeEnv = config.get<string>('NODE_ENV');
  const swaggerSetting = config.get<string>('SWAGGER_ENABLED');
  const swaggerEnabled = swaggerSetting === undefined ? nodeEnv !== 'production' : swaggerSetting === 'true';

  /*
   * Encabezados HTTP de seguridad.
   */
  app.useSecurityHeaders();

  /*
   * Solamente confiar en un proxy
   * expresamente configurado.
   */
  const trustProxy = config.get<string>('TRUST_PROXY');

  if (trustProxy) {
    app.set('trust proxy', trustProxy);
  }

  /*
   * CORS restrictivo.
   */
  const origins = config
    .getOrThrow<string>('CORS_ORIGINS')
    .split(',')
    .map((origin) => origin.trim());

  app.enableCors({
    origin: origins,
    methods: ['GET', 'POST', 'PATCH', 'DELETE'],
    allowedHeaders: ['Content-Type', 'Accept', 'Authorization', 'X-Request-Id'],
    credentials: false,
    maxAge: 86400,
  });

  /*
   * Rechazar propiedades no declaradas.
   */
  app.useGlobalPipes(
    new ValidationPipe({
      whitelist: true,
      forbidNonWhitelisted: true,
      forbidUnknownValues: true,
      transform: true,
      validationError: {
        target: false,
        value: false,
      },
      disableErrorMessages: nodeEnv === 'production',
    }),
  );

  /*
   * Defensa adicional para campos
   * @Exclude().
   */
  app.useGlobalInterceptors(new ClassSerializerInterceptor(app.get(Reflector)));
  app.useGlobalFilters(new AllExceptionsFilter());

  /*
   * /api/v1/...
   */
  app.setGlobalPrefix('api');

  app.enableVersioning({
    type: VersioningType.URI,

    defaultVersion: '1',
  });

  // El Compose local habilita la documentación explícitamente.
  if (swaggerEnabled) {
    const swaggerConfig = new DocumentBuilder()
      .setTitle('User Service')
      .setDescription('Microservicio de usuarios y roles')
      .setVersion('1.0')
      .addBearerAuth()
      .build();

    const document = SwaggerModule.createDocument(app, swaggerConfig);
    const aggregate = config.get<string>('SWAGGER_AGGREGATE') === 'true';
    SwaggerModule.setup('docs', app, document, {
      explorer: aggregate,
      swaggerOptions: aggregate ? {
        spec: null,
        urls: [
          { name: 'Usuarios', url: '/docs-json' },
          { name: 'Productos', url: '/docs/products/openapi.json' },
          { name: 'Órdenes', url: '/docs/orders/openapi.json' },
        ],
        'urls.primaryName': 'Usuarios',
      } : {},
    });
  }

  app.enableShutdownHooks();
  const port = config.get<number>('PORT') ?? 3001;
  await app.listen(port);
  const baseUrl = `${httpsOptions ? 'https' : 'http'}://localhost:${port}`;
  console.log(`User Service: ${baseUrl}/api/v1`);
  if (swaggerEnabled) {
    console.log(`Swagger: ${baseUrl}/docs`);
    console.log(`Login: ${baseUrl}/api/v1/auth/login`);
    console.log(`Health: ${baseUrl}/api/v1/health`);
  }
}

await bootstrap();
