"""Jobs of the plugin: start, state, result, cancel, list, remove.

The state of a job is on disk under ``<home>/jobs/<id>/``, so these functions work after a
restart of the server or of the agent.  Only the supervisor of a job sends signals to its
processes; the one exception is the clearing of a lost job, whose supervisor has died.
"""

import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from typing import Any, Dict, List

from . import procs
from .errors import RequestError
from .settings import Settings
from .store import clean_text, create_marker, job_dir, new_job, open_log, open_regular, read_json, read_tail, read_text, write_json

SUPERVISE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "supervise.py")
FINAL = ("done", "failed", "timeout", "memory", "disk", "cancelled", "no_license_seat", "refused", "lost")
DEFAULT_RESULT_CHARS = 20000
STARTING_SECONDS = 30.0


def _claim(path: str) -> int:
    """The flock on a job's lock file if nobody holds it (the supervisor is gone), else -1."""
    try:
        descriptor = open_regular(path, os.O_RDWR | os.O_CREAT)
    except OSError:
        return -1
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(descriptor)
        return -1
    return descriptor


def start(request: Dict[str, Any], settings: Settings, wait: float = 5.0) -> Dict[str, Any]:
    """Create a job for a request that is already validated and start its supervisor.

    Returns the state of the job after at most `wait` seconds: ``running``, ``refused``
    (another job holds the lock; the directory of a refused start is removed), or a final
    state if the job already ended.
    """
    if settings.wolframscript is None:
        raise RequestError("no_wolframscript", "wolframscript was not found; set SUBTROPICA_WOLFRAMSCRIPT to its absolute path")
    if settings.root is None and request.get("op") != "locate":
        raise RequestError("no_package", "SubTropica was not found; set SUBTROPICA_ROOT to the directory that contains SubTropica.wl")
    unsafe = settings.unsafe_locations()
    if unsafe and not settings.allow_unsafe:
        raise RequestError("unsafe_location", "; ".join(unsafe) + ". Move it out of there, or set SUBTROPICA_ALLOW_UNSAFE_LOCATIONS=1 "
                           "in the environment of the server if the agent may change this code and data")
    job_id = new_job(settings.home)
    directory = job_dir(settings.home, job_id)
    raw = json.dumps(request, allow_nan=False, ensure_ascii=True).encode("ascii")
    with os.fdopen(os.open(os.path.join(directory, "request.json"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as handle:
        handle.write(raw)
    # the state before the supervisor exists, so that no reader takes the job for a lost one
    write_json(os.path.join(directory, "status.json"),
               {"job": job_id, "state": "starting", "op": clean_text(request.get("op", "?"), 40), "started": time.time()})
    log = open_log(os.path.join(directory, "supervisor.log"))
    _reap()
    try:
        child = subprocess.Popen(
            # the interpreter behind a virtual environment, isolated (-I) and without the
            # site module (-S): neither the python3 of an environment in the project nor a
            # .pth file in its site-packages runs for a job
            [settings.interpreter, "-I", "-S", SUPERVISE, directory, hashlib.sha256(raw).hexdigest()],
            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, cwd="/",
            env=settings.child_environment(), start_new_session=True, close_fds=True,
        )
        _SUPERVISORS.append(child)
    finally:
        os.close(log)
    deadline = time.time() + wait
    record: Dict[str, Any] = {"job": job_id, "state": "starting"}
    while time.time() < deadline:
        found = read_json(os.path.join(directory, "status.json"))
        if isinstance(found, dict) and found.get("state") not in (None, "starting"):
            record = found
            break
        time.sleep(0.1)
    if record.get("state") == "refused":
        shutil.rmtree(directory, ignore_errors=True)  # a refused start leaves nothing behind
    return record


_SUPERVISORS: List[Any] = []


def _reap() -> None:
    """Collect the supervisors of this process that have ended, so that a long-lived
    server leaves no defunct process for each finished job."""
    _SUPERVISORS[:] = [child for child in _SUPERVISORS if child.poll() is None]


def status(settings: Settings, job_id: Any) -> Dict[str, Any]:
    """The state of a job.

    A job whose supervisor has died without a final state is ``lost``: its surviving
    processes are ended first, and the state is written under the lock of the job, after a
    second look, so that a job which finishes at this moment keeps its own final state.
    """
    _reap()
    directory = job_dir(settings.home, job_id)
    path = os.path.join(directory, "status.json")
    record = read_json(path)
    if not isinstance(record, dict) or not isinstance(record.get("state"), str):
        return {"job": job_id, "state": "unknown", "reason": "the job directory has no readable state"}
    state = record["state"]
    if state == "starting":
        started = record.get("started")
        if isinstance(started, (int, float)) and time.time() - started < STARTING_SECONDS:
            return record
    if state not in ("starting", "running"):
        return record
    descriptor = _claim(os.path.join(directory, "alive.lock"))
    if descriptor < 0:
        return record  # the supervisor holds the lock: the job is alive
    try:
        again = read_json(path)
        if isinstance(again, dict) and again.get("state") not in ("starting", "running"):
            return again  # the job ended between the two looks
        recorded = read_json(os.path.join(directory, "descendants.json"))
        processes = recorded.get("processes", []) if isinstance(recorded, dict) else []
        survivors = _clear_lost(directory, processes)
        lost = dict(again if isinstance(again, dict) else record, state="lost",
                    reason="the supervisor of the job ended without a final state", survivors_killed=survivors, finished=time.time())
        write_json(path, lost)
        return lost
    finally:
        os.close(descriptor)


def _clear_lost(directory: str, processes: List[Any]) -> int:
    """End the survivors of a lost job.

    A process is ended only if its number, start time and program name match the record
    and its working directory lies in the job directory.  The first three are public in the
    process table, so a planted record could name any process; the working directory is a
    property that only a process of the job has.
    """
    clean = [p for p in processes if isinstance(p, dict) and isinstance(p.get("pid"), int) and isinstance(p.get("start"), str)]
    table = procs.snapshot() or []
    now = {row["pid"]: row for row in table}
    inside = os.path.realpath(directory)
    # those of the record that still run come first; only then the cap on the work
    running = [process for process in clean
               if process["pid"] in now and now[process["pid"]]["start"] == process["start"]
               and now[process["pid"]]["comm"] == process.get("comm") and process["pid"] != os.getpid()]
    matched = []
    for process in running[:500]:
        cwd = procs.working_directory(process["pid"])
        if cwd is None:
            continue
        real = os.path.realpath(cwd)
        if real == inside or real.startswith(inside + os.sep):
            matched.append(process)
    killed = procs.kill_recorded(matched)
    # and whatever else works in the job directory, recorded or not
    return killed + procs.kill_in(directory)


def clear_lost_jobs(settings: Settings) -> None:
    """Before a new start: turn every job that still says "running" without a live
    supervisor into ``lost`` and end its survivors."""
    jobs = os.path.join(settings.home, "jobs")
    try:
        names = os.listdir(jobs)
    except OSError:
        return
    for name in names:
        try:
            status(settings, name)
        except (RequestError, OSError):
            continue


def cancel(settings: Settings, job_id: Any) -> Dict[str, Any]:
    """Ask the supervisor of a job to end it.  The supervisor sends the signals."""
    directory = job_dir(settings.home, job_id)
    record = status(settings, job_id)
    if record.get("state") in FINAL or record.get("state") == "unknown":
        return dict(record, note="the job is not running")
    create_marker(os.path.join(directory, "cancel"), "cancel\n")
    return {"job": job_id, "state": "cancelling"}


def result(settings: Settings, job_id: Any, max_chars: int = DEFAULT_RESULT_CHARS) -> Dict[str, Any]:
    """The summary of a finished job and the text of its value up to `max_chars`."""
    directory = job_dir(settings.home, job_id)
    record = status(settings, job_id)
    if record.get("state") not in FINAL:
        return {"job": job_id, "state": record.get("state"), "note": "the job has not ended"}
    summary = read_json(os.path.join(directory, "result.json"))
    out: Dict[str, Any] = {"job": job_id, "state": record.get("state"), "reason": clean_text(record.get("reason", ""))}
    if isinstance(summary, dict):
        out["summary"] = summary
    path = os.path.join(directory, "result.m")
    max_chars = max(0, min(int(max_chars), 400000))
    text = read_text(path, max_chars + 1)
    if text is not None:
        names = summary.get("names", {}) if isinstance(summary, dict) else {}
        out["value_file"] = path
        out["value_truncated"] = len(text) > max_chars
        out["value"] = _with_user_names(text[:max_chars], names)
        if out["value_truncated"]:
            out["note"] = "the value is longer than %d characters; the whole text is in value_file" % max_chars
    if record.get("state") != "done":
        tail = read_tail(os.path.join(directory, "run.log"), 1500)
        if tail:
            out["log_tail"] = clean_text(tail.replace("\n", " | "), 1500)
    return out


def _with_user_names(text: str, names: Any) -> str:
    """The text with the generated names replaced by the names of the user, for display."""
    if not isinstance(names, dict) or not names:
        return text
    return re.sub(r"\bprm[0-9]+\b", lambda match: str(names.get(match.group(0), match.group(0))), text)


def listing(settings: Settings) -> List[Dict[str, Any]]:
    """Every job with its state, operation, start time and size on disk."""
    jobs = os.path.join(settings.home, "jobs")
    rows: List[Dict[str, Any]] = []
    try:
        names = sorted(os.listdir(jobs))
    except OSError:
        return rows
    for name in names:
        try:
            record = status(settings, name)
            directory = job_dir(settings.home, name)
        except (RequestError, OSError):
            continue
        size = 0
        for base, _, files in os.walk(directory):
            for file_name in files:
                try:
                    size += os.lstat(os.path.join(base, file_name)).st_size
                except OSError:
                    pass
        rows.append({"job": name, "state": record.get("state"), "op": record.get("op"), "started": record.get("started"),
                     "megabytes": round(size / 2.0 ** 20, 1)})
    return rows


def remove(settings: Settings, job_id: Any) -> Dict[str, Any]:
    """Delete the directory of a job that has ended."""
    directory = job_dir(settings.home, job_id)
    record = status(settings, job_id)
    if record.get("state") not in FINAL and record.get("state") != "unknown":
        raise RequestError("job_running", "job %s has not ended; cancel it first" % job_id)
    shutil.rmtree(directory)
    return {"job": job_id, "removed": True}


def wait(settings: Settings, job_id: Any, seconds: float) -> Dict[str, Any]:
    """Poll a job until it ends or `seconds` pass, and return its state."""
    deadline = time.time() + seconds
    while True:
        record = status(settings, job_id)
        if record.get("state") in FINAL or record.get("state") == "unknown" or time.time() >= deadline:
            return record
        time.sleep(0.5)
