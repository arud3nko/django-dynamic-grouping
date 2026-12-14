"""This module contains decorators"""

from functools import wraps

from django.db import connection, transaction


def on_transaction_commit(f):
    """Dispatch provided method on transaction commit if the method is called from atomic block"""

    @wraps(f)
    def wrapper(*args, **kwargs):
        if connection.in_atomic_block:
            transaction.on_commit(lambda: f(*args, **kwargs))
            return

        f(*args, **kwargs)

    return wrapper
