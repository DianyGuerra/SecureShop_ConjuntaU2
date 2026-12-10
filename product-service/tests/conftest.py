import os

# Unit tests do not use PostgreSQL or depend on a developer's .env.
for key, value in {
    'DB_HOST': '127.0.0.1', 'DB_PORT': '5433', 'DB_NAME': 'unit_test',
    'DB_USER': 'unit_test', 'DB_PASSWORD': 'unused-unit-test-password',
    'ENABLE_SEED': 'false',
}.items():
    os.environ.setdefault(key, value)
