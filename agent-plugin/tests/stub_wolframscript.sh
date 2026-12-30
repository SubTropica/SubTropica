#!/bin/bash
# A stand-in for wolframscript in the tests of the supervisor (no Mathematica).
# Called as: stub -file runner.wls <request.json> <jobDir>.  The "label" of the request
# selects the behaviour.
request="$3"; job="$4"
label=$(/usr/bin/python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1])).get("label",""))' "$request" 2>/dev/null)
# the job, and the temporary directory of the test run, so that two runs of the tests side by
# side do not count each other's processes (<run>/home/jobs/<job>)
run=$(basename "$(dirname "$(dirname "$(dirname "$job")")")")
tag="stubjob-$(basename "$job")@$run"
case "$label" in
  ok)
    sleep 1; mkdir -p "$job/integrands"; echo 'SeriesData[eps, 0, {1}, 0, 1, 1]' > "$job/result.m"
    echo '{"ok": true, "kind": "series", "names": {"prm1": "a"}}' > "$job/result.json"; exit 0 ;;
  sleep)
    echo "stub sleeping"; exec /bin/sleep 300 ;;
  children)
    # like the package's start of polymake: background processes of a shell, which ignore
    # SIGINT, and one child that leaves the session
    /bin/bash -c "exec -a $tag-bg1 /bin/sleep 300 & exec -a $tag-bg2 /bin/sleep 300 & wait" &
    /usr/bin/python3 -I -c 'import os,sys,time; os.setsid(); time.sleep(300)' "$tag-escaped" &
    trap '' INT
    while true; do sleep 1; done ;;
  late)
    # a child that starts only when the job is being ended, in a session of its own
    trap '/usr/bin/python3 -I -c "import os,sys,time; os.setsid(); time.sleep(300)" '"$tag"'-late & sleep 0.5; exit 0' INT
    while true; do sleep 0.3; done ;;
  daemon)
    # a helper that forks twice, starts a session of its own and outlives the stub: no
    # parentage and no group connects it to the job, only its working directory
    /usr/bin/python3 -I -c 'import os,sys,time
if os.fork(): os._exit(0)
os.setsid()
if os.fork(): os._exit(0)
time.sleep(300)' "$tag-daemon"
    sleep 0.2; echo '{"ok": true, "kind": "series"}' > "$job/result.json"; exit 0 ;;
  memory)
    # 1.5 GB of touched memory under a limit of 1 GB
    exec /usr/bin/python3 -I -c 'import os,sys,time
block = bytearray(os.urandom(1 << 20)) * 1536
time.sleep(120)' "$tag-memory" ;;
  crash)
    echo "stub crashing"; exit 3 ;;
  license)
    echo "The product exited because of a license error (stub)"; exit 1 ;;
  *)
    echo "stub: unknown label '$label'"; exit 9 ;;
esac
