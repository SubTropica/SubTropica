"""The supervisor of one job.

Started by the core as ``python3 -I /absolute/path/supervise.py <jobDir> <sha256>`` with the
working directory ``/``, as the leader of a session of its own.  It is the parent of the
runner and the only process that sends signals.  It holds the locks, enforces the limits on
time, memory and disk, records the descendants of the runner, ends them, and writes the
state of the job.  It keeps working when the server or the session that started the job has
ended.

The settings arrive in the environment (see ``settings.Settings.child_environment``).  The
second argument is the SHA-256 of the request that the core wrote: the supervisor and the
runner refuse a request file with another content.
"""

import fcntl
import hashlib
import os
import shutil
import signal
import subprocess
import sys
import time

if __name__ == "__main__" and __package__ in (None, ""):
    # isolated mode (-I) keeps the working directory and the user's site off the module
    # path; the package is found from the location of this file alone, after the standard
    # library, so that no file beside the package can stand in for a standard module
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    __package__ = "st_agent"

from st_agent.procs import descendants, kill_group, kill_in, memory_kb, snapshot  # noqa: E402
from st_agent.store import clean_text, open_log, open_regular, read_json, read_tail, write_json  # noqa: E402

RUNNER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "runner.wls")
SCRATCH = ("integrands", "mathPolycoms", "mathNormalizcoms", "checkpoints", "tracking", "tmp", "hyperInt")
LICENSE_MARKS = ("license error", "License error", "license-related problem", "is not activated", "could not be started",
                 "No valid password", "exceeded the number of")
SHORT_OPS = ("doctor", "evaluate", "library_expression", "locate")
SHORT_LIMIT = 120.0


def _number(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def _lock(path: str, wait: float) -> int:
    """An exclusive flock on the file, or -1 if another process holds it after `wait` seconds."""
    descriptor = open_regular(path, os.O_RDWR | os.O_CREAT)
    deadline = time.time() + wait
    while True:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return descriptor
        except OSError:
            if time.time() >= deadline:
                os.close(descriptor)
                return -1
            time.sleep(0.1)


def _free_gb(path: str) -> float:
    return shutil.disk_usage(path).free / 2.0 ** 30


def _stage(job_dir: str) -> dict:
    """What the package reports about its progress, where it does (a private interface)."""
    stage = read_json(os.path.join(job_dir, "stage.json"))
    if not isinstance(stage, dict):
        return {}
    keep = {}
    for key in ("Stage", "StageIndex", "StageCount", "FaceTotal", "FaceCurrent", "JobsTotal", "Route"):
        value = stage.get(key)
        if isinstance(value, (str, int, float)) and not isinstance(value, bool):
            keep[key] = value if not isinstance(value, str) else clean_text(value, 80)
    try:
        keep["TermsDone"] = sum(1 for name in os.listdir(os.path.join(job_dir, "tracking")) if name.startswith("completed_kernel_"))
    except OSError:
        pass
    return keep


class Supervisor:
    """State of one supervised job: the runner, the record of its descendants, the end."""

    def __init__(self, job_dir: str, digest: str) -> None:
        self.job_dir = os.path.abspath(job_dir)
        self.digest = digest
        self.job_id = os.path.basename(self.job_dir)
        self.home = os.environ.get("SUBTROPICA_AGENT_HOME", "")
        self.started = time.time()
        self.operation = "?"
        self.recorded = {}     # pid -> {"pid", "start", "comm", "seen"}: every descendant ever seen
        self.runner = None
        self.runner_start = None  # start time of the runner in the process table, once seen
        self.signalled = None  # a signal that asked the supervisor to end the job
        self.peak_kb = 0

    # ------------------------------------------------------------------ state file
    def status(self, state: str, **more: object) -> None:
        record = {"job": self.job_id, "state": state, "op": self.operation, "started": self.started, "updated": time.time(),
                  "elapsed_seconds": round(time.time() - self.started, 1), "supervisor_pid": os.getpid()}
        record.update(more)
        try:
            write_json(os.path.join(self.job_dir, "status.json"), record)
        except OSError:
            pass  # a full disk must not end the supervisor: it still has processes to end

    # ------------------------------------------------------------------ processes
    def record(self) -> int:
        """Add the current descendants to the record; return their memory in kB (footprint,
        which counts compressed and swapped memory), or -1 if the process table could not
        be read."""
        table = snapshot()
        if table is None:
            return -1
        now = {row["pid"]: row for row in table}
        # The runner is a root only as itself: while it has not been reaped its number is
        # its own, and afterwards only a process with its start time counts, so that a
        # foreign process which receives the number is never taken for the job.
        roots = [pid for pid, process in self.recorded.items() if pid in now and now[pid]["start"] == process["start"]]
        runner_row = now.get(self.runner.pid)
        if runner_row is not None:
            if self.runner_start is None and self.runner.returncode is None:
                self.runner_start = runner_row["start"]
            if self.runner_start is not None and runner_row["start"] == self.runner_start:
                roots.append(self.runner.pid)
        for process in descendants(table, roots):
            if process["pid"] != os.getpid():
                known = self.recorded.get(process["pid"])
                if known is not None and known["start"] == process["start"]:
                    # "seen" counts the samples: a helper that a kernel forks for an instant
                    # is seen once, a subkernel for as long as the job runs
                    known["seen"] = known.get("seen", 1) + 1
                else:
                    self.recorded[process["pid"]] = {"pid": process["pid"], "start": process["start"],
                                                     "comm": process["comm"], "seen": 1}
        try:
            write_json(os.path.join(self.job_dir, "descendants.json"),
                       {"runner": self.runner.pid, "processes": list(self.recorded.values())})
        except OSError:
            pass
        return memory_kb([row for row in table if row["pid"] in self.recorded and self.recorded[row["pid"]]["start"] == row["start"]])

    def survivors(self):
        """The recorded processes that still run, or None if the process table could not
        be read (which is not "nobody is left")."""
        table = snapshot()
        if table is None:
            return None
        now = {row["pid"]: row["start"] for row in table}
        return [process for process in self.recorded.values() if now.get(process["pid"]) == process["start"]]

    def end_processes(self, interrupt: bool, grace: float) -> int:
        """End the runner and every descendant.  Returns how many were killed by number.

        SIGINT to the group of the runner first, if asked, with a grace period.  Then
        SIGKILL to that group while the runner is still its leader, and SIGKILL by process
        number to every recorded descendant, with a new look at the process table in each
        round until nothing is left: a shell that the kernel starts late leads a group of
        its own and is only found by such a look.
        """
        runner = self.runner
        if runner is None:
            return 0
        if interrupt and runner.poll() is None:
            kill_group(runner.pid, signal.SIGINT)
            deadline = time.time() + grace
            while time.time() < deadline and runner.poll() is None:
                self.record()
                time.sleep(0.2)
        if runner.poll() is None:
            kill_group(runner.pid, signal.SIGKILL)  # the runner is alive, so the group number is still its own
        killed, unread = 0, 0
        for _ in range(40):
            self.record()
            found = self.survivors()
            if found is None:           # no process table: look again, up to ten times
                unread += 1
                if unread > 10:
                    break
                time.sleep(1.0)
                continue
            alive = [process for process in found if process["pid"] != os.getpid()]
            if not alive:
                break
            for process in alive:
                try:
                    os.kill(int(process["pid"]), signal.SIGKILL)
                    killed += 1
                except (ProcessLookupError, PermissionError, OSError):
                    pass
            time.sleep(0.25)
        try:
            runner.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
        # A helper that forked twice and started a session of its own has left the parentage
        # and the groups of the job; its working directory is still the job directory.
        killed += kill_in(self.job_dir)
        return killed

    # ------------------------------------------------------------------ the job
    def run(self) -> int:
        job_dir, home = self.job_dir, self.home
        request_path = os.path.join(job_dir, "request.json")
        try:
            with os.fdopen(open_regular(request_path, os.O_RDONLY), "rb") as handle:
                raw = handle.read(4 * 2 ** 20)
        except OSError:
            raw = b""
        request = read_json(request_path)
        self.operation = clean_text(request.get("op", "?"), 40) if isinstance(request, dict) else "?"
        if (not isinstance(request, dict) or not home or os.path.dirname(os.path.dirname(job_dir)) != os.path.abspath(home)
                or hashlib.sha256(raw).hexdigest() != self.digest):
            self.status("failed", reason="the supervisor was started with a bad job directory, without its settings, "
                                         "or the request file is not the one that the core wrote")
            return 2

        # the lock of this job: `status` reads from it that the job is alive
        job_lock = _lock(os.path.join(job_dir, "alive.lock"), 5.0)
        if job_lock < 0:
            return 3  # another supervisor already works on this job; leave its state alone

        short = self.operation in SHORT_OPS
        held = _lock(os.path.join(home, "short.lock" if short else "lock"), 60.0 if short else 0.0)
        if held < 0:
            current = read_json(os.path.join(home, "current.json")) if not short else None
            running = current.get("job") if isinstance(current, dict) else None
            self.status("refused", reason="another %s is running" % ("short call" if short else "integration job"),
                        running_job=running if isinstance(running, str) else None)
            return 4
        queued = time.time() - self.started
        self.started = time.time()   # the limits count from here, not from the wait for the lock
        if self.signalled is not None:
            self.status("cancelled", reason="the supervisor received signal %d before the job started" % self.signalled, finished=time.time())
            return 0
        if not short:
            try:
                write_json(os.path.join(home, "current.json"), {"job": self.job_id, "started": self.started})
            except OSError:
                pass

        wolframscript = os.environ.get("SUBTROPICA_WOLFRAMSCRIPT", "")
        if not wolframscript or not os.path.isabs(wolframscript):
            self.status("failed", reason="wolframscript was not found; set SUBTROPICA_WOLFRAMSCRIPT to its absolute path")
            return 5
        min_free = _number("SUBTROPICA_MIN_FREE_DISK_GB", 5)
        if _free_gb(job_dir) < min_free:
            self.status("disk", reason="less than %g GB of free disk space" % min_free)
            return 6

        time_limit = _number("SUBTROPICA_TIME_LIMIT", 3600)
        asked = request.get("time_limit")
        if isinstance(asked, (int, float)) and not isinstance(asked, bool) and asked > 0:
            time_limit = min(time_limit, float(asked))
        if short:
            time_limit = min(time_limit, SHORT_LIMIT)
        memory_limit_kb = _number("SUBTROPICA_MEMORY_LIMIT_GB", 16) * 1048576
        poll = _number("SUBTROPICA_POLL_SECONDS", 2.0)
        grace = _number("SUBTROPICA_KILL_GRACE_SECONDS", 10.0)

        tmp = os.path.join(job_dir, "tmp")
        os.makedirs(tmp, mode=0o700, exist_ok=True)
        environment = {name: os.environ[name] for name in ("HOME", "PATH", "USER", "LANG", "LOGNAME", "WOLFRAM_USERBASE", "SUBTROPICA_ROOT",
                                                           "SUBTROPICA_MAX_KERNELS") if name in os.environ}
        environment["TMPDIR"] = tmp
        try:
            log = open_log(os.path.join(job_dir, "run.log"))
        except OSError as error:
            self.status("failed", reason="cannot open the log of the job: %s" % clean_text(error, 200))
            return 7
        try:
            self.runner = subprocess.Popen(
                [wolframscript, "-file", RUNNER, request_path, job_dir, self.digest],
                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, cwd=job_dir,
                env=environment, start_new_session=True, close_fds=True,
            )
        except OSError as error:
            self.status("failed", reason="cannot start wolframscript: %s" % clean_text(error, 200))
            return 7
        finally:
            os.close(log)

        ended, reason, killed = None, "", 0
        try:
            failures = 0
            cancel_path = os.path.join(job_dir, "cancel")
            while True:
                rss_kb = self.record()
                if rss_kb < 0:
                    failures += 1
                    rss_kb = 0
                else:
                    failures = 0
                self.peak_kb = max(self.peak_kb, rss_kb)
                elapsed = time.time() - self.started
                if self.runner.poll() is not None:
                    break
                if self.signalled is not None:
                    ended, reason = "cancelled", "the supervisor received signal %d" % self.signalled
                elif os.path.lexists(cancel_path):
                    ended, reason = "cancelled", "cancelled on request"
                elif elapsed > time_limit:
                    ended, reason = "timeout", "the time limit of %d s" % time_limit
                elif rss_kb > memory_limit_kb:
                    ended, reason = "memory", "the memory limit of %d GB" % (memory_limit_kb // 1048576)
                elif _free_gb(job_dir) < min_free:
                    ended, reason = "disk", "less than %g GB of free disk space" % min_free
                elif failures >= 3:
                    ended, reason = "failed", "the process table could not be read, so the limits could not be enforced"
                if ended:
                    break
                self.status("running", memory_mb=rss_kb // 1024, peak_memory_mb=self.peak_kb // 1024,
                            time_limit_seconds=time_limit, queued_seconds=round(queued, 1), progress=_stage(job_dir))
                time.sleep(poll)
        except BaseException as error:  # whatever happens, the processes are ended below
            ended, reason = "failed", "the supervisor met an error: %s" % clean_text("%s: %s" % (type(error).__name__, error), 200)
        finally:
            killed = self.end_processes(interrupt=bool(ended), grace=grace)

        result = read_json(os.path.join(job_dir, "result.json"))
        code = self.runner.returncode
        if ended:
            state = ended
        elif isinstance(result, dict) and result.get("ok") is True:
            state = "done"
        else:
            tail = read_tail(os.path.join(job_dir, "run.log"), 4000) or ""
            if any(mark in tail for mark in LICENSE_MARKS):
                state, reason = "no_license_seat", ("Mathematica did not start a kernel: a license problem (no free seat, or "
                                                    "the wolframscript in use belongs to a product that is not activated)")
            else:
                state = "failed"
                given = result.get("reason") if isinstance(result, dict) else None
                reason = clean_text(given, 400) if isinstance(given, str) and given else "the runner ended with exit code %s and no result" % code
        if state == "done" or ended:
            for name in SCRATCH:
                path = os.path.join(job_dir, name)
                if not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
        self.status(state, reason=reason, exit_code=code, peak_memory_mb=self.peak_kb // 1024, survivors_killed=killed,
                    finished=time.time())
        os.close(held)
        os.close(job_lock)
        return 0


def main(job_dir: str, digest: str) -> int:
    supervisor = Supervisor(job_dir, digest)

    def on_signal(number: int, frame: object) -> None:  # end the job like a cancel
        supervisor.signalled = number

    for number in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(number, on_signal)
    return supervisor.run()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.stderr.write("usage: supervise.py <jobDir> <sha256 of the request>\n")
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
