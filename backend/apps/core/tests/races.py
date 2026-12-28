"""Run work on a second database connection, to test what happens when two people act at once.
Use with `@pytest.mark.django_db(transaction=True)`."""

import itertools
import queue
import threading
import time
from contextlib import contextmanager

from django.db import connection, connections, transaction
from django.db.models.signals import post_save


def in_thread(work):
    """Run `work` on its own connection. Returns the thread, its database process and the list
    that gets its result or its error."""
    outcome, pids = [], queue.Queue()

    def run():
        connections.close_all()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid()")
                pids.put(cursor.fetchone()[0])
            outcome.append(work())
        except Exception as error:  # the test asserts on it
            outcome.append(error)
        finally:
            connections.close_all()

    thread = threading.Thread(target=run)
    thread.start()
    return thread, pids.get(timeout=5), outcome


def is_blocked(pid):
    """Wait until the database process `pid` is really waiting for another transaction."""
    for _ in range(500):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT EXISTS (SELECT 1 FROM pg_locks WHERE pid = %s AND NOT granted)", [pid]
            )
            if cursor.fetchone()[0]:
                return True
        time.sleep(0.01)
    return False


def finish(thread):
    thread.join(timeout=10)
    assert not thread.is_alive()


@contextmanager
def after_commit_of_next_save(model, work):
    """In this block, run `work(instance)` as soon as the transaction that first saves a `model`
    has committed."""

    def saved(instance, **_):
        post_save.disconnect(saved, sender=model)
        transaction.on_commit(lambda: work(instance))

    post_save.connect(saved, sender=model, weak=False)
    try:
        yield
    finally:
        post_save.disconnect(saved, sender=model)


@contextmanager
def after_statement(number, work):
    """In this block, run `work` right after this connection's statement with that number, counting
    from one. Yields a list with its result, empty when there were fewer statements."""
    statements, results = itertools.count(1), []

    def run(execute, *args):
        answer = execute(*args)
        if next(statements) == number:
            results.append(work())
        return answer

    with connection.execute_wrapper(run):
        yield results


def at_once(*works):
    """Run each of `works` on its own connection, starting together; returns their results."""
    barrier = threading.Barrier(len(works))

    def together(work):
        barrier.wait(timeout=5)
        return work()

    runs = [in_thread(lambda work=work: together(work)) for work in works]
    for thread, _, _ in runs:
        finish(thread)
    return [outcome[0] for _, _, outcome in runs]
