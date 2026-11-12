"""Cross-instance transaction advisory locks, including transaction pooler support."""
import hashlib
from threading import Lock

from .storage import cloud_storage, connection


class ApplicationLock:
    def __init__(self, name):
        self.name = name
        self.key = int.from_bytes(hashlib.sha256(('requirement-reviewer:' + name).encode()).digest()[:8], 'big', signed=True)
        self.local = Lock()
        self.context = None

    def acquire(self, blocking=True):
        if not self.local.acquire(blocking=blocking):
            return False
        if not cloud_storage():
            return True
        context = connection()
        try:
            db = context.__enter__()
            # Transaction locks remain safe behind a transaction-mode pooler.
            sql = 'SELECT pg_advisory_xact_lock(%s)' if blocking else 'SELECT pg_try_advisory_xact_lock(%s)'
            acquired = db.execute(sql, (self.key,)).fetchone()[0]
            if not blocking and not acquired:
                context.__exit__(None, None, None)
                self.local.release()
                return False
            self.context = context
            return True
        except BaseException:
            context.__exit__(*__import__('sys').exc_info())
            self.local.release()
            raise

    def release(self):
        try:
            if self.context:
                context, self.context = self.context, None
                context.__exit__(None, None, None)
        finally:
            self.local.release()

    def locked(self):
        if self.local.locked():
            return True
        if not cloud_storage():
            return False
        with connection() as db:
            return not db.execute('SELECT pg_try_advisory_xact_lock(%s)', (self.key,)).fetchone()[0]

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *args):
        self.release()
