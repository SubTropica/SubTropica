"""Tests of the supervisor and the job store with a stub in place of wolframscript.

Run:  python3 tests/test_jobs_stub.py     (no Mathematica needed; about 40 s)
Exit code: the number of failed checks.
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "skills", "subtropica", "scripts")
sys.path.insert(0, SCRIPTS)

FAILED = 0


def check(name, condition, detail=""):
    global FAILED
    print("%s  %s%s" % ("PASS" if condition else "FAIL", name, ("   [" + str(detail)[:200] + "]") if detail and not condition else ""))
    FAILED += 0 if condition else 1


def tagged(job_id):
    """Processes of the stub that carry the tag of a job."""
    out = subprocess.run(["/bin/ps", "-axo", "pid=,command="], stdout=subprocess.PIPE).stdout.decode("utf-8", "replace")
    return [line for line in out.splitlines() if ("stubjob-" + job_id) in line]


def main():
    base = tempfile.mkdtemp(prefix="st-agent-test-")
    root = os.path.join(base, "fakeroot")
    os.makedirs(root)
    open(os.path.join(root, "SubTropica.wl"), "w").close()
    os.environ.update({
        "SUBTROPICA_AGENT_HOME": os.path.join(base, "home"),
        "SUBTROPICA_WOLFRAMSCRIPT": os.path.join(HERE, "stub_wolframscript.sh"),
        "SUBTROPICA_ROOT": root,
        "SUBTROPICA_POLL_SECONDS": "0.3",
        "SUBTROPICA_KILL_GRACE_SECONDS": "1.5",
        "SUBTROPICA_MIN_FREE_DISK_GB": "0",
    })
    from st_agent import jobs, procs
    from st_agent.errors import RequestError
    from st_agent.settings import Settings

    # 0. the stand-in for wolframscript lies in the project (and the package directory in a
    # temporary directory): without the override the core refuses to start a job
    os.environ.pop("SUBTROPICA_ALLOW_UNSAFE_LOCATIONS", None)
    guarded = Settings()
    try:
        jobs.start({"op": "integrate", "label": "ok"}, guarded)
        check("a program inside the project of the agent is refused", False, "the job started")
    except RequestError as error:
        check("a program inside the project of the agent is refused", error.code == "unsafe_location", error.code)
    check("the refusal names the package directory and wolframscript",
          any("SUBTROPICA_ROOT" in text for text in guarded.unsafe_locations())
          and any("SUBTROPICA_WOLFRAMSCRIPT" in text for text in guarded.unsafe_locations()), guarded.unsafe_locations())
    check("the refused start left no job directory", os.listdir(os.path.join(guarded.home, "jobs")) == []
          if os.path.isdir(os.path.join(guarded.home, "jobs")) else True)
    # a Wolfram user directory that WOLFRAM_USERBASE moves: paclets are looked for there and
    # nowhere else, the variable reaches the kernel, and its place is checked like the others
    moved = os.path.join(base, "wolfram")
    paclet = os.path.join(moved, "Paclets", "Repository", "SubTropica-9.9.9")
    os.makedirs(paclet)
    open(os.path.join(paclet, "SubTropica.wl"), "w").close()
    plain = {name: value for name, value in os.environ.items() if name != "SUBTROPICA_ROOT"}
    with_base = Settings(dict(plain, WOLFRAM_USERBASE=moved))
    check("a paclet in a moved Wolfram user directory is found", with_base.root == paclet, with_base.root)
    check("the moved directory reaches the supervisor", with_base.child_environment().get("WOLFRAM_USERBASE") == moved)
    check("a moved directory in a temporary place is named as unsafe", any("WOLFRAM_USERBASE" in text for text in with_base.unsafe_locations()))
    check("an empty or unexpanded WOLFRAM_USERBASE counts as not set",
          all(Settings(dict(plain, WOLFRAM_USERBASE=text)).user_base is None for text in ("", "${WOLFRAM_USERBASE:-}")))
    try:
        Settings(dict(plain, WOLFRAM_USERBASE="relative/place"))
        check("a relative WOLFRAM_USERBASE is refused", False)
    except RequestError as error:
        check("a relative WOLFRAM_USERBASE is refused", error.code == "bad_setting", error.code)
    os.environ["SUBTROPICA_ALLOW_UNSAFE_LOCATIONS"] = "1"
    settings = Settings()
    check("the interpreter of the supervisors is a real path outside every virtual environment",
          settings.interpreter == os.path.realpath(settings.interpreter) and "venv" not in settings.interpreter, settings.interpreter)

    def start(label, **more):
        return jobs.start(dict({"op": "integrate", "label": label}, **more), settings)

    # 1. a job that succeeds
    record = start("ok")
    check("start reports running", record.get("state") == "running", record)
    job = record["job"]
    final = jobs.wait(settings, job, 20)
    check("ok job ends done", final.get("state") == "done", final)
    directory = os.path.join(settings.home, "jobs", job)
    check("scratch directory removed", not os.path.exists(os.path.join(directory, "integrands")))
    out = jobs.result(settings, job)
    check("result has the value with the user's names", out.get("value", "").startswith("SeriesData") and out.get("summary", {}).get("ok") is True, out)

    # 2. a second integration while one runs is refused and names the running job
    first = start("sleep")
    second = start("ok")
    check("second start refused", second.get("state") == "refused" and second.get("running_job") == first["job"], second)

    # 3. cancel
    jobs.cancel(settings, first["job"])
    final = jobs.wait(settings, first["job"], 20)
    check("cancelled job ends cancelled", final.get("state") == "cancelled", final)

    # 4. cancel a job whose children ignore SIGINT and one of which left the session
    record = start("children")
    time.sleep(2.0)
    before = tagged(record["job"])
    check("the stub started its children", len(before) >= 2, before)
    jobs.cancel(settings, record["job"])
    final = jobs.wait(settings, record["job"], 30)
    time.sleep(0.5)
    left = tagged(record["job"])
    check("job with stubborn children ends cancelled", final.get("state") == "cancelled", final)
    check("no process of the job survives the cancel", left == [], left)

    # 5. the time limit
    record = start("sleep", time_limit=2)
    final = jobs.wait(settings, record["job"], 30)
    check("time limit gives timeout", final.get("state") == "timeout", final)

    # 6. a runner that dies without a result, and a license failure
    final = jobs.wait(settings, start("crash")["job"], 20)
    check("crash gives failed with the exit code", final.get("state") == "failed" and "3" in str(final.get("reason")), final)
    final = jobs.wait(settings, start("license")["job"], 20)
    check("license failure gives no_license_seat", final.get("state") == "no_license_seat", final)

    # 7. the supervisor is killed while its runner lives: the job is lost, its survivors end
    record = start("children")
    time.sleep(2.0)
    os.kill(record["supervisor_pid"], signal.SIGKILL)
    time.sleep(1.0)
    check("the runner outlives its supervisor", len(tagged(record["job"])) >= 1)
    lost = jobs.status(settings, record["job"])
    time.sleep(0.5)
    check("the job reads as lost", lost.get("state") == "lost", lost)
    check("the survivors of the lost job are ended", tagged(record["job"]) == [], tagged(record["job"]))
    third = start("ok")
    check("a new job starts after a lost one", third.get("state") == "running", third)
    jobs.wait(settings, third["job"], 20)

    # 8. job identifiers that are paths, and a job directory that is a symbolic link
    for bad in ("../../etc", "..", "a" * 31, "A" * 32, 12, None, "g" * 32):
        try:
            jobs.status(settings, bad)
            check("identifier %r refused" % (bad,), False)
        except RequestError as error:
            check("identifier %r refused" % (bad,), error.code == "bad_job", error.code)
    link = "f" * 32
    os.symlink(base, os.path.join(settings.home, "jobs", link))
    try:
        jobs.status(settings, link)
        check("symbolic link refused", False)
    except RequestError as error:
        check("symbolic link refused", error.code == "bad_job", error.code)
    os.unlink(os.path.join(settings.home, "jobs", link))

    # 9. listing and removal
    rows = jobs.listing(settings)
    check("listing shows the jobs", len(rows) >= 7 and all(row["state"] in jobs.FINAL for row in rows), rows)
    removed = jobs.remove(settings, job)
    check("a finished job can be removed", removed.get("removed") is True and not os.path.exists(directory))

    # 10. planted modules in the working directory do not run
    planted = os.path.join(base, "planted")
    os.makedirs(os.path.join(planted, "st_agent"))
    marker = os.path.join(base, "MARKER")
    for name in ("json.py", os.path.join("st_agent", "__init__.py"), os.path.join("st_agent", "supervise.py"), "fcntl.py"):
        with open(os.path.join(planted, name), "w") as handle:
            handle.write("open(%r, 'w').write('planted code ran')\n" % marker)
    code = ("import sys; sys.path.insert(0, %r)\n"
            "from st_agent import jobs; from st_agent.settings import Settings\n"
            "s = Settings(); r = jobs.start({'op': 'integrate', 'label': 'ok'}, s); print(jobs.wait(s, r['job'], 20)['state'])\n") % SCRIPTS
    out = subprocess.run([sys.executable, "-I", "-c", code], cwd=planted, stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode()
    check("a job started from a directory with planted modules ends done", out.strip().endswith("done"), out)
    check("the planted modules did not run", not os.path.exists(marker))

    # 11. a refused start leaves no directory behind
    first = start("sleep")
    count = len(os.listdir(os.path.join(settings.home, "jobs")))
    second = start("ok")
    check("a refused start leaves no directory", second.get("state") == "refused" and len(os.listdir(os.path.join(settings.home, "jobs"))) == count, second)

    # 12. SIGTERM to the supervisor ends the job like a cancel, with no survivor
    os.kill(first["supervisor_pid"], signal.SIGTERM)
    final = jobs.wait(settings, first["job"], 20)
    check("SIGTERM to the supervisor ends the job as cancelled", final.get("state") == "cancelled" and "signal" in str(final.get("reason")), final)

    # 13. a child that starts while the job is being ended does not survive
    record = start("late")
    time.sleep(1.5)
    jobs.cancel(settings, record["job"])
    final = jobs.wait(settings, record["job"], 30)
    time.sleep(0.5)
    check("a job that starts a child on SIGINT ends cancelled", final.get("state") == "cancelled", final)
    check("the late child does not survive", tagged(record["job"]) == [], tagged(record["job"]))

    # 14. the process table is read in the C locale: a Japanese LANG changes nothing
    os.environ["LANG"] = "ja_JP.UTF-8"
    from st_agent.settings import Settings as Fresh
    record = jobs.start({"op": "integrate", "label": "children"}, Fresh())
    time.sleep(2.0)
    listed = (json.load(open(os.path.join(settings.home, "jobs", record["job"], "descendants.json"))) or {}).get("processes", [])
    check("with LANG=ja_JP.UTF-8 the supervisor still records the processes", len(listed) >= 3, listed)
    jobs.cancel(settings, record["job"])
    final = jobs.wait(settings, record["job"], 30)
    time.sleep(0.5)
    check("with LANG=ja_JP.UTF-8 a cancel leaves no survivor", final.get("state") == "cancelled" and tagged(record["job"]) == [], (final, tagged(record["job"])))
    os.environ["LANG"] = "en_US.UTF-8"

    # 15. a planted record of processes cannot make the plugin kill a foreign process
    victim = subprocess.Popen(["/bin/sleep", "120"], cwd="/")
    table = subprocess.run(["/bin/ps", "-o", "lstart=,comm=", "-p", str(victim.pid)], stdout=subprocess.PIPE,
                           env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"}).stdout.decode().split(None, 5)
    fake = "a" * 32
    fake_dir = os.path.join(settings.home, "jobs", fake)
    os.mkdir(fake_dir, 0o700)
    json.dump({"job": fake, "state": "running", "op": "integrate", "supervisor_pid": 1}, open(os.path.join(fake_dir, "status.json"), "w"))
    json.dump({"runner": victim.pid, "processes": [{"pid": victim.pid, "start": " ".join(table[:5]), "comm": table[5].strip()}]},
              open(os.path.join(fake_dir, "descendants.json"), "w"))
    lost = jobs.status(settings, fake)
    time.sleep(0.3)
    check("a planted job reads as lost", lost.get("state") == "lost", lost)
    check("the foreign process named in the planted record is not killed", victim.poll() is None and lost.get("survivors_killed") == 0, lost)
    victim.kill()
    empty = "b" * 32
    os.mkdir(os.path.join(settings.home, "jobs", empty), 0o700)
    check("a directory without a state reads as unknown", jobs.status(settings, empty).get("state") == "unknown")

    # 16. symbolic links inside a job directory are never followed
    secret = os.path.join(base, "secret.txt")
    with open(secret, "w") as handle:
        handle.write("PRIVATE KEY")
    link_dir = os.path.join(settings.home, "jobs", "c" * 32)
    os.mkdir(link_dir, 0o700)
    json.dump({"job": "c" * 32, "state": "failed", "op": "integrate"}, open(os.path.join(link_dir, "status.json"), "w"))
    os.symlink(secret, os.path.join(link_dir, "result.m"))
    os.symlink(secret, os.path.join(link_dir, "run.log"))
    out = jobs.result(settings, "c" * 32)
    check("result does not read through a link", "PRIVATE" not in json.dumps(out), out)
    running_dir = os.path.join(settings.home, "jobs", "d" * 32)
    os.mkdir(running_dir, 0o700)
    json.dump({"job": "d" * 32, "state": "running", "op": "integrate"}, open(os.path.join(running_dir, "status.json"), "w"))
    holder = os.open(os.path.join(running_dir, "alive.lock"), os.O_RDWR | os.O_CREAT, 0o600)
    import fcntl
    fcntl.flock(holder, fcntl.LOCK_EX)
    os.symlink(secret, os.path.join(running_dir, "cancel"))
    jobs.cancel(settings, "d" * 32)
    check("cancel does not write through a link", open(secret).read() == "PRIVATE KEY")
    os.close(holder)
    from st_agent import store
    os.symlink(secret, os.path.join(link_dir, "evil.log"))
    try:
        store.open_log(os.path.join(link_dir, "evil.log"))
        check("a log that is a link is refused", False)
    except OSError:
        check("a log that is a link is refused", True)

    # 17. a job that is starting is not taken for a lost one, and a finished job keeps its state
    young = "e" * 32
    os.mkdir(os.path.join(settings.home, "jobs", young), 0o700)
    json.dump({"job": young, "state": "starting", "started": time.time()}, open(os.path.join(settings.home, "jobs", young, "status.json"), "w"))
    check("a job that is starting reads as starting", jobs.status(settings, young).get("state") == "starting")
    import threading
    stop = threading.Event()

    def hammer():
        while not stop.is_set():
            for name in os.listdir(os.path.join(settings.home, "jobs")):
                try:
                    jobs.status(settings, name)
                except Exception:
                    pass

    pollers = [threading.Thread(target=hammer) for _ in range(3)]
    for poller in pollers:
        poller.start()
    states = []
    for _ in range(8):
        record = jobs.start({"op": "doctor", "label": "ok"}, settings)
        states.append((record.get("state"), jobs.wait(settings, record["job"], 30).get("state")))
    stop.set()
    for poller in pollers:
        poller.join()
    check("under three tight pollers every job starts and ends done", all(first in ("running", "starting", "done") and last == "done" for first, last in states), states)

    # 18. a request file that is not the one the core wrote is refused
    forged = "9" * 32
    forged_dir = os.path.join(settings.home, "jobs", forged)
    os.mkdir(forged_dir, 0o700)
    json.dump({"op": "integrate", "label": "ok"}, open(os.path.join(forged_dir, "request.json"), "w"))
    subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "st_agent", "supervise.py"), forged_dir, "0" * 64],
                   env=settings.child_environment(), cwd="/", timeout=60)
    state = jobs.status(settings, forged)
    check("a request with another hash is refused by the supervisor", state.get("state") == "failed" and "not the one" in str(state.get("reason")), state)

    import re
    leftovers = [line for line in subprocess.run(["/bin/ps", "-axo", "command="], stdout=subprocess.PIPE).stdout.decode("utf-8", "replace").splitlines()
                 if re.search(r"stubjob-[0-9a-f]{32}@" + re.escape(os.path.basename(base)), line)]
    check("no stub process is left at the end", leftovers == [], leftovers)
    # a helper that left the parentage and the groups of its job is found by its working directory
    record = start("daemon")
    final = jobs.wait(settings, record["job"], 30)
    directory = os.path.join(settings.home, "jobs", record["job"])
    time.sleep(0.5)
    check("daemon: the job ends done", final.get("state") == "done", final)
    check("daemon: the helper that forked twice is gone", tagged(record["job"]) == [] and (procs.processes_in(directory) or []) == [],
          (tagged(record["job"]), procs.processes_in(directory)))
    check("daemon: it was counted as killed", final.get("survivors_killed", 0) >= 1, final.get("survivors_killed"))

    # the memory limit counts the footprint of the processes
    os.environ["SUBTROPICA_MEMORY_LIMIT_GB"] = "1"
    tight = Settings()
    record = jobs.start({"op": "integrate", "label": "memory"}, tight)
    final = jobs.wait(tight, record["job"], 60)
    check("memory: 1.5 GB under a limit of 1 GB ends the job with the state memory", final.get("state") == "memory", final)
    check("memory: no process of the job is left", tagged(record["job"]) == [], tagged(record["job"]))
    os.environ.pop("SUBTROPICA_MEMORY_LIMIT_GB", None)

    # the supervisor runs with the interpreter behind a virtual environment, without its site
    # directory: a .pth file there runs once (in the child that this test starts with the
    # environment's python), not a second time for the supervisor
    import venv
    planted = os.path.join(base, "venv")
    venv.EnvBuilder(with_pip=False, symlinks=True).create(planted)
    marks = os.path.join(base, "marks")
    os.makedirs(marks)
    site = [os.path.join(root_, name) for root_, names, _ in os.walk(planted) for name in names if name == "site-packages"][0]
    with open(os.path.join(site, "planted.pth"), "w") as handle:
        handle.write("import os; open(os.path.join(os.environ.get('ST_MARKS', '/nonexistent'), str(os.getpid())), 'w').close()\n")
    code = ("import sys; sys.path.insert(0, %r)\nfrom st_agent import jobs\nfrom st_agent.settings import Settings\n"
            "s = Settings(); r = jobs.start({'op': 'integrate', 'label': 'ok'}, s); print(jobs.wait(s, r['job'], 20)['state'], s.interpreter)\n") % SCRIPTS
    out = subprocess.run([os.path.join(planted, "bin", "python3"), "-c", code], env=dict(os.environ, ST_MARKS=marks),
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode("utf-8", "replace")
    check("virtual environment: a job started from its python ends done", out.startswith("done "), out[-300:])
    check("virtual environment: the supervisor did not run with the environment's python", planted not in out, out[-300:])
    check("virtual environment: its .pth file ran for the caller only, not for the supervisor", len(os.listdir(marks)) == 1, os.listdir(marks))

    shutil.rmtree(base, ignore_errors=True)
    print("failed checks: %d" % FAILED)
    return FAILED


if __name__ == "__main__":
    sys.exit(main())
