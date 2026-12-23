# Trava de arquivo que vale entre programas (servidor e publicar.bat); o sistema a solta se o programa cair.
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO


def _try_lock(file: BinaryIO) -> bool:
    try:
        if os.name == "nt":
            import msvcrt

            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _unlock(file: BinaryIO) -> None:
    if os.name == "nt":
        import msvcrt

        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(file.fileno(), fcntl.LOCK_UN)


@contextmanager
def file_lock(path: Path, timeout: float | None = None) -> Iterator[bool]:
    """Entrega True se conseguiu a trava. Sem `timeout` espera o quanto for preciso."""
    path.parent.mkdir(parents=True, exist_ok=True)
    limit = None if timeout is None else time.monotonic() + timeout
    with path.open("a+b") as file:
        locked = _try_lock(file)
        while not locked and (limit is None or time.monotonic() < limit):
            time.sleep(0.05)
            locked = _try_lock(file)
        try:
            yield locked
        finally:
            if locked:
                _unlock(file)
