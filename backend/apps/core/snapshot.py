"""Reading in several statements as if in one."""

from contextlib import contextmanager

from django.db import connection, transaction


@contextmanager
def snapshot():
    """Every statement in this block sees the database as the first one does, whatever others
    commit meanwhile. For answers made of several reads: evaluate them in the block. It refuses to
    run inside a transaction, which would decide by itself what it sees; only tests have one."""
    in_a_test = connection.in_atomic_block
    with transaction.atomic(durable=True):
        if not in_a_test:
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        yield
