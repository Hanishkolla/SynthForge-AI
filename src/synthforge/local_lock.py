"""Cross-platform advisory lock for a single local workspace writer."""
from __future__ import annotations
import os
from pathlib import Path


class LocalLock:
    """Keep an OS lock on an existing file until close; crash releases it.

    The lock file is deliberately not removed: unlinking it while another
    process holds an open handle would undermine process exclusion.
    """
    def __init__(self, path: Path):
        path=Path(path)
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError("invalid workspace lock file")
        self.handle=path.open("a+b")
        try:
            if self.handle.seek(0,os.SEEK_END)==0:
                self.handle.write(b"\0");self.handle.flush()
            self.handle.seek(0)
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(self.handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            self.handle.close()
            raise ValueError("workspace already in use; stop the other server or select a new workspace") from exc

    def close(self):
        if self.handle.closed:return
        try:
            self.handle.seek(0)
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(self.handle.fileno(),msvcrt.LK_UNLCK,1)
            else:
                import fcntl
                fcntl.flock(self.handle.fileno(),fcntl.LOCK_UN)
        finally:
            self.handle.close()
