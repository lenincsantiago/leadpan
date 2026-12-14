"""Cria um kit de mentira (engine.py e scrape.py) numa pasta, para testar o Leadpan sem Google e sem rede."""
import os
import textwrap

ENGINE = '''
import os, sys
state = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine_state")
cmd = sys.argv[1] if len(sys.argv) > 1 else ""
if cmd == "status":
    sys.exit(0 if os.path.exists(state) else 1)
if cmd == "start":
    if %(engine_ok)s:
        open(state, "w").write("on")
        sys.exit(0)
    sys.exit("✗ The engine did not answer within 30 seconds.")
here = os.path.dirname(os.path.abspath(__file__))
jobs = os.path.join(here, "..", "jobs.txt")
if cmd == "jobs":
    print("ID  STATUS  CREATED  NAME")
    if os.path.exists(jobs):
        print(open(jobs).read(), end="")
    sys.exit(0)
if cmd == "delete":
    jid = sys.argv[2] if len(sys.argv) > 2 else ""
    with open(os.path.join(here, "..", "deleted.txt"), "a") as f:
        f.write(jid + "\\n")
    if os.path.exists(jobs):
        keep = [l for l in open(jobs).read().splitlines() if jid not in l]
        open(jobs, "w").write("".join(l + "\\n" for l in keep))
    sys.exit(0)
if cmd == "stop":
    if os.path.exists(state):
        os.remove(state)
    sys.exit(0)
sys.exit("usage")
'''

SCRAPE = '''
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
open(os.path.join(here, "..", "args.txt"), "w", encoding="utf-8").write(json.dumps(args))
open(os.path.join(here, "..", "scrape_pid"), "w").write(str(os.getpid()))
out = args[args.index("--out") + 1]
with open(os.path.join(here, "..", "jobs.txt"), "a") as f:
    f.write("%(job_id)s working 2026-01-01 busca falsa\\n")
print("▶ Creating job: 1 keyword(s)", flush=True)
print("  status: working    (attempt 1, keyword 1/1)", flush=True)
if %(write_first)s:
    with open(out, "w", encoding="utf-8", newline="") as f:
        f.write(%(csv)r)
try:
    time.sleep(%(delay)s)
except KeyboardInterrupt:
    open(os.path.join(here, "..", "sigint"), "w").write("1")
    while %(ignore_sigint)s:               # como o kit na fase de sites: so sai quando for terminado
        try:
            time.sleep(1)
        except KeyboardInterrupt:
            pass
    sys.exit("✗ Stopped; nothing was saved. Job %(job_id)s keeps running in the engine.")
if %(fail)s:
    sys.exit("✗ erro falso do kit")
with open(out, "w", encoding="utf-8", newline="") as f:
    f.write(%(csv)r)
print("  saved → " + out, flush=True)
if %(partial)s:
    sys.exit("⚠ Incomplete: Google is rate-limiting this IP, so the scrape stopped")
'''


def make_fake_kit(dir: str, csv_text: str = "", engine_ok: bool = True, delay: float = 0,
                  fail: bool = False, partial: bool = False, write_first: bool = False,
                  ignore_sigint: bool = False, job_id: str = "11111111-2222-3333-4444-555555555555") -> str:
    scripts = os.path.join(dir, "scripts")
    os.makedirs(scripts, exist_ok=True)
    with open(os.path.join(scripts, "engine.py"), "w", encoding="utf-8") as f:
        f.write(textwrap.dedent(ENGINE) % {"engine_ok": engine_ok})
    with open(os.path.join(scripts, "scrape.py"), "w", encoding="utf-8") as f:
        f.write(textwrap.dedent(SCRAPE) % {"delay": delay, "fail": fail, "csv": csv_text, "partial": partial, "write_first": write_first,
                                                       "ignore_sigint": ignore_sigint, "job_id": job_id})
    return os.path.abspath(dir)
