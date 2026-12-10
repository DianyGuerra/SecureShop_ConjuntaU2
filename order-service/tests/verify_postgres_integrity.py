"""Verify order constraints and transaction rollback in a disposable PostgreSQL database."""

from os import environ
from uuid import uuid4

import psycopg
from psycopg import Connection


def insert_customer(db, customer_id):
    db.execute(
        "INSERT INTO customers (user_id, name, address) VALUES (%s, %s, %s)",
        (customer_id, "Cliente sintético", "Dirección de prueba"),
    )


def insert_order(db, order_id, customer_id, *, status="PENDING", total=20):
    db.execute(
        """
        INSERT INTO orders (
            id, user_id, customer_name, customer_email, customer_address,
            company_name, company_tax_id, company_address, currency, total, status, created_at
        ) VALUES (
            %s, %s, 'Cliente sintético', 'cliente@example.test', 'Dirección de prueba',
            'SecureShop Demo', 'DEMO-001', 'Quito', 'USD', %s, %s, now()
        )
        """,
        (order_id, customer_id, total, status),
    )


def insert_item(db, order_id, product_id, *, quantity=2, unit_price=10, subtotal=20):
    db.execute(
        """
        INSERT INTO order_items (order_id, product_id, sku, name, quantity, unit_price, subtotal)
        VALUES (%s, %s, 'INTEGRITY-01', 'Producto sintético', %s, %s, %s)
        """,
        (order_id, product_id, quantity, unit_price, subtotal),
    )


def insert_event(db, order_id, customer_id):
    db.execute(
        """
        INSERT INTO order_events (order_id, actor_id, action, status, created_at)
        VALUES (%s, %s, 'CREATED', 'PENDING', now())
        """,
        (order_id, customer_id),
    )


def state(db, customer_id, order_id):
    return db.execute(
        """
        SELECT
            (SELECT count(*) FROM customers WHERE user_id = %s),
            (SELECT count(*) FROM orders WHERE id = %s),
            (SELECT count(*) FROM order_items WHERE order_id = %s),
            (SELECT count(*) FROM order_events WHERE order_id = %s)
        """,
        (customer_id, order_id, order_id, order_id),
    ).fetchone()


def expect_rejection(db, label, sqlstate, operation, constraint=None):
    try:
        with db.transaction():
            operation()
    except psycopg.Error as error:
        if error.sqlstate != sqlstate or (constraint and error.diag.constraint_name != constraint):
            raise AssertionError(
                f"{label}: se esperaba {sqlstate}/{constraint or '*'}, "
                f"se obtuvo {error.sqlstate}/{error.diag.constraint_name}"
            ) from error
    else:
        raise AssertionError(f"{label}: PostgreSQL aceptó la operación")


def verify(db: Connection, observer: Connection):
    customer_id, order_id, product_id = uuid4(), uuid4(), uuid4()
    orphan_order_id, missing_customer_id, missing_order_id = uuid4(), uuid4(), uuid4()
    empty = (0, 0, 0, 0)
    valid = (1, 1, 1, 1)
    if db.execute("SELECT current_user").fetchone() != ("order_runtime",):
        raise AssertionError("La suite requiere el rol order_runtime")
    print("PostgreSQL", db.execute("SHOW server_version").fetchone()[0], "| rol order_runtime")

    with db.transaction(force_rollback=True):
        insert_customer(db, customer_id)
        insert_order(db, order_id, customer_id)
        insert_item(db, order_id, product_id)
        insert_event(db, order_id, customer_id)
        assert state(db, customer_id, order_id) == valid
        print("PG-01 PASS | escritura válida | cliente=1 orden=1 ítem=1 evento=1")

        cases = [
            ("PG-02", "CHECK cantidad", "23514", "order_items_valid_quantity",
             lambda: insert_item(db, order_id, uuid4(), quantity=0, subtotal=0)),
            ("PG-03", "CHECK precio unitario", "23514", "order_items_valid_amount",
             lambda: insert_item(db, order_id, uuid4(), unit_price=0, subtotal=0)),
            ("PG-04", "CHECK subtotal", "23514", "order_items_valid_amount",
             lambda: insert_item(db, order_id, uuid4(), subtotal=19)),
            ("PG-05", "CHECK total", "23514", "orders_positive_total",
             lambda: insert_order(db, orphan_order_id, customer_id, total=0)),
            ("PG-06", "CHECK estado", "23514", "orders_valid_status",
             lambda: insert_order(db, orphan_order_id, customer_id, status="INVALID")),
            ("PG-07", "NOT NULL cantidad", "23502", None,
             lambda: insert_item(db, order_id, uuid4(), quantity=None)),
            ("PG-08", "UNIQUE producto por orden", "23505", None,
             lambda: insert_item(db, order_id, product_id)),
            ("PG-09", "FK ítem a orden", "23503", None,
             lambda: insert_item(db, missing_order_id, uuid4())),
            ("PG-10", "FK orden a cliente", "23503", None,
             lambda: insert_order(db, orphan_order_id, missing_customer_id)),
            ("PG-11", "PK orden", "23505", "orders_pkey",
             lambda: insert_order(db, order_id, customer_id)),
            ("PG-12", "auditoría de solo inserción", "42501", None,
             lambda: db.execute("UPDATE order_events SET action = %s WHERE order_id = %s",
                                ("UPDATED", order_id))),
        ]
        for case_id, label, sqlstate, constraint, operation in cases:
            expect_rejection(db, label, sqlstate, operation, constraint)
            assert state(db, customer_id, order_id) == valid
            assert state(db, missing_customer_id, orphan_order_id) == empty
            assert state(db, missing_customer_id, missing_order_id) == empty
            assert db.execute("SELECT action FROM order_events WHERE order_id = %s", (order_id,)).fetchone() == (
                "CREATED",
            )
            print(f"{case_id} PASS | {label} | SQLSTATE {sqlstate} | estado anterior preservado")

    assert state(observer, customer_id, order_id) == empty

    def write_then_fail():
        insert_customer(db, customer_id)
        insert_order(db, order_id, customer_id)
        insert_item(db, order_id, product_id)
        insert_event(db, order_id, customer_id)
        assert state(db, customer_id, order_id) == valid
        insert_item(db, order_id, uuid4(), quantity=0, subtotal=0)

    expect_rejection(db, "reversión completa", "23514", write_then_fail, "order_items_valid_quantity")
    assert state(observer, customer_id, order_id) == empty
    print("PG-13 PASS | reversión completa | SQLSTATE 23514 | cliente=0 orden=0 ítems=0 eventos=0")
    print("13 pruebas PostgreSQL pasaron. Ninguna fila sintética quedó persistida.")


if __name__ == "__main__":
    if environ.get("VERIFY_DISPOSABLE_STACK") != "1":
        raise SystemExit("Configura VERIFY_DISPOSABLE_STACK=1 solo en un Compose desechable.")
    options = {
        "host": environ["DB_HOST"],
        "port": int(environ["DB_PORT"]),
        "dbname": environ["DB_NAME"],
        "user": environ["DB_USER"],
        "password": environ["DB_PASSWORD"],
        "connect_timeout": 5,
        "autocommit": True,
    }
    with psycopg.connect(**options) as connection, psycopg.connect(**options) as observer:
        verify(connection, observer)
