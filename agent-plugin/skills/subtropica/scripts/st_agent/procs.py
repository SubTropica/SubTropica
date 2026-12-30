"""Process bookkeeping for the supervisor: the process table, descendants, signals."""

import ctypes
import os
import signal
import subprocess
import sys
from typing import Dict, List, Optional

PS = "/bin/ps"
LSOF_PLACES = ("/usr/sbin/lsof", "/usr/bin/lsof")
_ENV = {"LC_ALL": "C", "LANG": "C", "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}


def snapshot() -> Optional[List[Dict[str, object]]]:
    """The process table: pid, ppid, pgid, resident memory in kB, start time, program.

    `ps` runs in the C locale, since the start time is a date whose form follows the
    language of the user.  Returns None if `ps` fails or if the table lacks the calling
    process, which means that the table cannot be trusted.
    """
    try:
        output = subprocess.run(
            [PS, "-e", "-o", "pid=,ppid=,pgid=,rss=,lstart=,comm="], env=_ENV,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20,
        ).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired):
        return None
    table = []
    for line in output.splitlines():
        parts = line.split(None, 9)
        if len(parts) < 10:
            continue
        try:
            table.append({"pid": int(parts[0]), "ppid": int(parts[1]), "pgid": int(parts[2]), "rss": int(parts[3]),
                          "start": " ".join(parts[4:9]), "comm": parts[9].strip()})
        except ValueError:
            continue
    if not any(row["pid"] == os.getpid() for row in table):
        return None
    return table


def descendants(table: List[Dict[str, object]], roots: List[int]) -> List[Dict[str, object]]:
    """Each root, every process below a root by parentage, and every process of the groups
    that these processes lead or belong to (a shell that the kernel starts leads a group of
    its own, and its children stay in that group when the shell has gone)."""
    children: Dict[int, List[int]] = {}
    by_pid = {}
    for row in table:
        children.setdefault(row["ppid"], []).append(row["pid"])  # type: ignore[arg-type]
        by_pid[row["pid"]] = row
    wanted, frontier = set(), list(roots)
    while frontier:
        pid = frontier.pop()
        if pid in wanted:
            continue
        wanted.add(pid)
        frontier.extend(children.get(pid, []))
    groups = {by_pid[pid]["pgid"] for pid in wanted if pid in by_pid} | set(roots)
    own = by_pid.get(os.getpid(), {}).get("pgid")
    groups.discard(own)  # never the group of the supervisor itself
    groups.discard(0)
    groups.discard(1)
    return [row for row in table if row["pid"] in wanted or row["pgid"] in groups]


def alive(recorded: List[Dict[str, object]]) -> List[Dict[str, object]]:
    """Those recorded processes that still run: same pid and same start time."""
    table = snapshot() or []
    now = {row["pid"]: row["start"] for row in table}
    return [process for process in recorded if now.get(process["pid"]) == process["start"]]


class _RusageV0(ctypes.Structure):
    """``struct rusage_info_v0`` of macOS (<sys/resource.h>)."""
    _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [(name, ctypes.c_uint64) for name in (
        "user_time", "system_time", "pkg_idle_wkups", "interrupt_wkups", "pageins", "wired_size", "resident_size",
        "phys_footprint", "proc_start_abstime", "proc_exit_abstime")]


_LIBPROC = None


def footprint_kb(pid: int) -> Optional[int]:
    """The memory that a process of this user occupies, in kB, or None if it cannot be read.

    The resident memory of `ps` leaves out what the system has compressed or swapped, so
    under memory pressure, the case a limit exists for, it falls while the process grows.
    macOS: the physical footprint (``proc_pid_rusage``, what Activity Monitor shows).
    Linux: VmRSS + VmSwap of ``/proc/<pid>/status``.
    """
    global _LIBPROC
    if sys.platform == "darwin":
        try:
            if _LIBPROC is None:
                _LIBPROC = ctypes.CDLL("/usr/lib/libproc.dylib")
            usage = _RusageV0()
            if _LIBPROC.proc_pid_rusage(int(pid), 0, ctypes.byref(usage)) != 0:
                return None
            return int(usage.phys_footprint) // 1024
        except (OSError, AttributeError, ValueError):
            return None
    try:
        total, found = 0, False
        with open("/proc/%d/status" % int(pid), "r") as handle:
            for line in handle:
                if line.startswith(("VmRSS:", "VmSwap:")):
                    total += int(line.split()[1])
                    found = True
        return total if found else None
    except (OSError, ValueError, IndexError):
        return None


def memory_kb(rows: List[Dict[str, object]]) -> int:
    """The memory of the given rows of the process table: for each process the larger of
    its footprint and its resident memory."""
    total = 0
    for row in rows:
        footprint = footprint_kb(int(row["pid"]))  # type: ignore[call-overload]
        total += max(int(row["rss"]), footprint or 0)  # type: ignore[call-overload]
    return total


def _lsof() -> Optional[str]:
    return next((place for place in LSOF_PLACES if os.access(place, os.X_OK)), None)


def processes_in(directory: str) -> Optional[List[int]]:
    """The processes of this user whose working directory lies in `directory`, or None if
    that cannot be found out.  A process that left the group and the parentage of its job
    (a helper that forks twice and starts a session of its own) still has this mark."""
    inside = os.path.realpath(directory)
    found: List[int] = []
    if os.path.isdir("/proc/self"):
        try:
            for name in os.listdir("/proc"):
                if not name.isdigit():
                    continue
                try:
                    real = os.path.realpath(os.readlink("/proc/%s/cwd" % name))
                except OSError:
                    continue
                if real == inside or real.startswith(inside + os.sep):
                    found.append(int(name))
            return [pid for pid in found if pid != os.getpid()]
        except OSError:
            pass
    lsof = _lsof()
    if lsof is None:
        return None
    try:
        output = subprocess.run([lsof, "-a", "-u", str(os.getuid()), "-d", "cwd", "-Fpn"], env=_ENV, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired):
        return None
    pid = None
    for line in output.splitlines():
        if line.startswith("p"):
            try:
                pid = int(line[1:])
            except ValueError:
                pid = None
        elif line.startswith("n") and pid is not None:
            real = os.path.realpath(line[1:])
            if real == inside or real.startswith(inside + os.sep):
                found.append(pid)
    return [pid for pid in found if pid != os.getpid()]


def kill_in(directory: str) -> int:
    """SIGKILL to every process of this user whose working directory lies in `directory`.
    Returns how many there were."""
    pids = processes_in(directory) or []
    for pid in pids:
        try:
            os.kill(pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            pass
    return len(pids)


def working_directory(pid: int) -> Optional[str]:
    """The working directory of a process of this user (/proc, or lsof), or None."""
    try:
        return os.readlink("/proc/%d/cwd" % int(pid))
    except (OSError, ValueError):
        pass
    lsof = _lsof()
    if lsof is None:
        return None
    try:
        output = subprocess.run([lsof, "-a", "-d", "cwd", "-p", str(int(pid)), "-Fn"], env=_ENV, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    for line in output.splitlines():
        if line.startswith("n"):
            return line[1:]
    return None


def kill_group(pgid: int, sig: int) -> None:
    try:
        os.killpg(pgid, sig)
    except (ProcessLookupError, PermissionError, OSError):
        pass


def kill_recorded(recorded: List[Dict[str, object]]) -> int:
    """SIGKILL to every recorded process that still runs.  Returns how many there were."""
    survivors = [process for process in alive(recorded) if process["pid"] != os.getpid()]
    for process in survivors:
        try:
            os.kill(int(process["pid"]), signal.SIGKILL)  # type: ignore[call-overload]
        except (ProcessLookupError, PermissionError, OSError):
            pass
    return len(survivors)
