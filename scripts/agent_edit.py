"""Run the edit pass with ANY CLI agent, then validate-and-repair in a loop.

  export AGENT_CMD='agy -p {PROMPT}'          # or whatever your agy invocation is: prompt arrives on stdin
  python tools/agent_edit.py project.json --style "fast, punchy, no filler" --broll broll.txt

The agent is untrusted: its output only counts once resolve_edl.py exits 0.
"""
import argparse, json, os, shlex, subprocess, sys

ap = argparse.ArgumentParser()
ap.add_argument("project"); ap.add_argument("--style", default="clean, tight, natural pacing")
ap.add_argument("--broll", default=None, help="text file: 'B004: drone shot of the city' per line")
ap.add_argument("--retries", type=int, default=3)
a = ap.parse_args()

cmd = shlex.split(os.environ.get("AGENT_CMD", "agy -p {PROMPT}"))
here = os.path.dirname(os.path.abspath(__file__))
schema = "schema/edl.schema.json" if os.path.exists("schema/edl.schema.json") else f"{here}/edl.schema.json"
ctx = subprocess.check_output([sys.executable, f"{here}/make_context.py", a.project], text=True)
broll = open(a.broll).read() if a.broll else "(none)"
prompt = (open(f"{here}/../prompts/edit_pass.md").read().replace("{STYLE}", a.style)
          + f"\n\n## B-roll library\n{broll}\n\n## Transcript\n{ctx}\n")

def ask(p):
    has_ph = any("{PROMPT}" in arg for arg in cmd)
    argv = [arg.replace("{PROMPT}", p) for arg in cmd] if has_ph else cmd
    return subprocess.run(argv, input=None if has_ph else p, text=True, capture_output=True, check=True).stdout

def extract_json(txt):
    dec, objs, i = json.JSONDecoder(), [], 0
    while (i := txt.find("{", i)) != -1:
        try:
            obj, i = dec.raw_decode(txt, i)
            if isinstance(obj, dict):
                objs.append(obj)
        except json.JSONDecodeError:
            i += 1
    if not objs:
        raise ValueError("no JSON object found in reply")
    return next((o for o in reversed(objs) if "cuts" in o), objs[-1])

edl_path, resolved_path = "05_edl_xml/edl.json", "05_edl_xml/edl.resolved.json"
os.makedirs("05_edl_xml", exist_ok=True)
reply = ask(prompt)
for attempt in range(1, a.retries + 2):
    try:
        edl = extract_json(reply)
        json.dump(edl, open(edl_path, "w"), indent=1)
        r = subprocess.run([sys.executable, f"{here}/resolve_edl.py", a.project, edl_path,
                            "-o", resolved_path, "--schema", schema],
                           text=True, capture_output=True)
        msg = r.stdout + r.stderr
        if r.returncode == 0:
            print(msg); sys.exit(0)
    except Exception as e:
        msg = f"Your reply was not valid JSON ({e}). Output ONLY the JSON object."
    print(f"[attempt {attempt}] rejected:\n{msg}", file=sys.stderr)
    reply = ask(prompt + f"\n\n## Your previous answer\n{reply}\n\n## Validator output - fix ALL of these\n{msg}\n"
                         "Return the full corrected JSON only.")
sys.exit(f"agent could not produce a valid EDL; fix {edl_path} by hand and run resolve_edl.py")
