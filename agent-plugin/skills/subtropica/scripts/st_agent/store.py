"""Files of the plugin's data directory: safe reads and writes, job directories, identifiers.

Every file of a job is opened without following a symbolic link, and must be a regular file
of this user.  The data directory should not be writable from an agent's sandbox, and these
checks limit the damage where it is.
"""

import json
import os
import re
import secrets
import stat
import tempfile
from typing import Any, Optional

from .errors import RequestError

_JOB_ID = re.compile(r"[0-9a-f]{32}")
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
MAX_JSON_BYTES = 20 * 2 ** 20


def open_regular(path: str, flags: int, mode: int = 0o600) -> int:
    """Open a file of this user without following a link; return the descriptor.

    Raises OSError if the path is a symbolic link, is not a regular file, or belongs to
    another user.
    """
    # O_NONBLOCK: a named pipe in the place of a file must not make the open wait
    descriptor = os.open(path, flags | _NOFOLLOW | getattr(os, "O_NONBLOCK", 0), mode)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
            raise OSError("%s is not a regular file of this user" % path)
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor


def read_json(path: str) -> Any:
    """The JSON content of a file, or None if it is missing, a link, too large or unreadable."""
    try:
        descriptor = open_regular(path, os.O_RDONLY)
        with os.fdopen(descriptor, "rb") as handle:
            data = handle.read(MAX_JSON_BYTES + 1)
        if len(data) > MAX_JSON_BYTES:
            return None
        return json.loads(data.decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return None


def write_json(path: str, value: Any) -> None:
    """Write JSON atomically: a temporary file in the same directory, then a rename.

    The rename replaces a symbolic link at the path by the file, and never writes through it.
    """
    directory = os.path.dirname(path)
    descriptor, temporary = tempfile.mkstemp(prefix=".tmp-", dir=directory)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(value, handle, allow_nan=False, ensure_ascii=True)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def read_text(path: str, limit: int) -> Optional[str]:
    """Up to `limit` characters of a regular text file of this user, or None."""
    try:
        descriptor = open_regular(path, os.O_RDONLY)
        with os.fdopen(descriptor, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read(limit)
    except OSError:
        return None


def read_tail(path: str, limit: int) -> Optional[str]:
    """The last `limit` bytes of a regular text file of this user, as text, or None."""
    try:
        descriptor = open_regular(path, os.O_RDONLY)
        with os.fdopen(descriptor, "rb") as handle:
            size = os.fstat(handle.fileno()).st_size
            handle.seek(max(0, size - limit))
            return handle.read(limit).decode("utf-8", "replace")
    except OSError:
        return None


def create_marker(path: str, text: str) -> None:
    """Create a small file that must not exist yet (never through a link)."""
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW, 0o600)
    except FileExistsError:
        return
    with os.fdopen(descriptor, "w") as handle:
        handle.write(text)


def open_log(path: str) -> int:
    """A descriptor that appends to a log file of this user (never through a link)."""
    descriptor = open_regular(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND)
    if os.fstat(descriptor).st_nlink > 1:   # a second name for the file: the log would be written elsewhere too
        os.close(descriptor)
        raise OSError("%s has more than one name" % path)
    return descriptor


def ensure_home(home: str) -> str:
    """Create the data directory and its jobs directory, private to the user."""
    jobs = os.path.join(home, "jobs")
    os.makedirs(jobs, mode=0o700, exist_ok=True)
    for path in (home, jobs):
        info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            raise RequestError("bad_home", "%s is not a directory of this user" % path)
        if info.st_mode & 0o077:
            # makedirs gives the mode to the last directory only, and the umask of the user
            # decides the rest: nobody else may rename or read the jobs
            try:
                os.chmod(path, 0o700)
            except OSError:
                raise RequestError("bad_home", "%s can be read or written by other users, and its mode cannot be changed" % path)
    return jobs


def new_job(home: str) -> str:
    """Create a job directory with a random identifier and return the identifier."""
    jobs = ensure_home(home)
    job_id = secrets.token_hex(16)
    os.mkdir(os.path.join(jobs, job_id), 0o700)
    return job_id


def job_dir(home: str, job_id: Any) -> str:
    """The directory of a job, after the checks on the identifier and on the directory.

    The identifier is 32 hexadecimal digits, so it cannot name a path.  The directory must
    exist, belong to this user and be no symbolic link.
    """
    if not isinstance(job_id, str) or _JOB_ID.fullmatch(job_id) is None:
        raise RequestError("bad_job", "a job identifier is 32 hexadecimal digits")
    path = os.path.join(home, "jobs", job_id)
    try:
        info = os.lstat(path)
    except OSError:
        raise RequestError("unknown_job", "there is no job %s" % job_id)
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        raise RequestError("bad_job", "the directory of job %s is not a directory of this user" % job_id)
    return path


def clean_text(text: Any, limit: int = 400) -> str:
    """Text for a state file or a tool result: no control characters, bounded length."""
    return "".join(ch if ch.isprintable() else " " for ch in str(text))[:limit]
