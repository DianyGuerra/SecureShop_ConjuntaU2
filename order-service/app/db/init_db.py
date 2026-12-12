from os import environ
from secrets import compare_digest

from sqlalchemy import Engine, URL, create_engine, text

from app.models import Base


def init_db(engine: Engine, runtime_password: str | None = None) -> None:
    with engine.begin() as connection:
        if connection.dialect.name == "postgresql":
            if not runtime_password:
                raise ValueError("Se requiere una contraseña para el rol de ejecución")
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(728454)")
        Base.metadata.create_all(connection)
        if connection.dialect.name == "postgresql":
            connection.exec_driver_sql("ALTER TABLE order_events ADD COLUMN IF NOT EXISTS request_id VARCHAR(64)")
            connection.exec_driver_sql("""
                CREATE OR REPLACE FUNCTION reject_order_event_changes() RETURNS trigger
                LANGUAGE plpgsql AS $$
                BEGIN
                    RAISE EXCEPTION 'Order audit events are append-only';
                END;
                $$
                """)
            connection.exec_driver_sql("""
                CREATE OR REPLACE TRIGGER order_events_append_only
                BEFORE UPDATE OR DELETE OR TRUNCATE ON order_events
                FOR EACH STATEMENT EXECUTE FUNCTION reject_order_event_changes()
                """)
            connection.execute(
                text("SELECT set_config('secureshop.runtime_password', :password, true)"),
                {"password": runtime_password},
            )
            connection.exec_driver_sql("""
                DO $$
                BEGIN
                    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'order_runtime') THEN
                        CREATE ROLE order_runtime;
                    END IF;
                    EXECUTE
                        'ALTER ROLE order_runtime LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE '
                        'NOINHERIT NOREPLICATION NOBYPASSRLS PASSWORD '
                        || quote_literal(current_setting('secureshop.runtime_password'));
                END
                $$
                """)
            connection.exec_driver_sql("REVOKE CREATE ON SCHEMA public FROM PUBLIC, order_runtime")
            connection.exec_driver_sql("GRANT USAGE ON SCHEMA public TO order_runtime")
            connection.exec_driver_sql("""
                REVOKE ALL ON customers, orders, order_items, order_events FROM PUBLIC, order_runtime
                """)
            connection.exec_driver_sql("GRANT SELECT, INSERT, UPDATE ON customers, orders TO order_runtime")
            connection.exec_driver_sql("GRANT SELECT, INSERT ON order_items, order_events TO order_runtime")
            connection.exec_driver_sql("""
                REVOKE ALL ON SEQUENCE order_items_id_seq, order_events_id_seq FROM PUBLIC, order_runtime
                """)
            connection.exec_driver_sql("GRANT USAGE ON SEQUENCE order_items_id_seq, order_events_id_seq TO order_runtime")


if __name__ == "__main__":
    owner_password = environ["ORDERS_DB_OWNER_PASSWORD"]
    runtime_password = environ["ORDERS_DB_RUNTIME_PASSWORD"]
    if len(runtime_password) < 16 or compare_digest(runtime_password.encode(), owner_password.encode()):
        raise ValueError("La contraseña de ejecución debe ser distinta y tener al menos 16 caracteres")
    url = URL.create(
        "postgresql+psycopg", username="order_app", password=owner_password,
        host=environ["DB_HOST"], port=int(environ["DB_PORT"]), database=environ["DB_NAME"],
    )
    engine = create_engine(url, hide_parameters=True, connect_args={"connect_timeout": 5})
    try:
        init_db(engine, runtime_password)
    finally:
        engine.dispose()
