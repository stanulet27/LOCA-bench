"""Hash what the email generator writes for each seed of a config (run from the repo root):
    python fingerprint.py task-configs/perturb_pair_64k.json [--email-style natural]"""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

GEN = Path("gem/envs/set_conf_cr_ddl_s2l/preprocess/generate_conference_emails.py").resolve()
cfg_file, extra = sys.argv[1], sys.argv[2:]
seen = set()
for c in json.load(open(cfg_file))["configurations"]:
    p = c["env_params"]
    if p["seed"] in seen:
        continue
    seen.add(p["seed"])
    assert not p.get("difficulty"), "difficulty presets aren't handled here"
    out = Path(tempfile.mkdtemp())
    cmd = [sys.executable, str(GEN),
           "--num-target", str(p.get("num_target", 1)), "--num-noise", str(p.get("num_noise", 2)),
           "--noise-emails", str(p.get("noise_emails", 2)), "--max-conferences", str(p.get("max_conferences", 200)),
           "--seed", str(p["seed"]), "--base-date", p.get("base_date", "2025-09-15"),
           "--deadline-offset", str(p.get("deadline_offset", 15)), "--output-dir", str(out), *extra]
    if p.get("enable_reminders", True):
        cmd.append("--enable-reminders")
    if p.get("enable_extensions", True):
        cmd.append("--enable-extensions")
    subprocess.run(cmd, check=True, capture_output=True, cwd=GEN.parent)
    h = hashlib.sha256()
    for f in ("files/emails_backup.json", "groundtruth_workspace/conference_metadata.json"):
        h.update((out / f).read_bytes())
    n = len(json.loads((out / "files/emails_backup.json").read_text())["emails"])
    print(f"seed {p['seed']:>5}: {n:4d} emails  {h.hexdigest()[:16]}")