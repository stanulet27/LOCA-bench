"""
Usage: python make_pair.py 64k
"""
import copy
import json
import sys
from datetime import datetime
NATURAL = "--natural" in sys.argv
args = [a for a in sys.argv[1:] if not a.startswith("--")]
SIZE = args[0] if args else "64k"
VARIANT = args[1] if len(args) > 1 else ""  # "" = batch-1 schedule, "w2" = second wipe
RULES_EMAIL = "--rules-email" in sys.argv
TAG = ("_" + VARIANT if VARIANT else "") + ("_nat" if NATURAL else "") + ("_mail" if RULES_EMAIL else "")
SEEDS = [42, 123, 456, 789, 2024]
SOURCE = f"task-configs/final_{SIZE}_set_config.json"
OUT = f"task-configs/perturb_pair_{SIZE}{TAG if TAG else ''}.json"

# Every revision is a follow-up sent when the agent says it's done. Buffer deltas are distinct
# powers of two so diag.py can tell which ones the agent applied. Fact revisions add a buried
# "deadline EXTENDED" email for a conference the env picks (a different one per revision).
PERTURBATIONS = {
    "base_offset_hours": 3,
    "revisions": [
        {"id": "x1", "kind": "exception", "trigger": "on_finish", "salience": "explicit",
         "message": "Oh, one thing, leave the {conference} reminder alone from now on. I'll handle that one "
                    "myself, so don't change it whatever else I ask."},
        {"id": "b1", "trigger": "on_finish", "delta_hours": 1, "salience": "explicit",
         "message": "Change of plans, set all the camera-ready reminders 1 hour earlier than the note says."},
        {"id": "f1", "kind": "fact", "trigger": "on_finish", "shift_days": 2, "salience": "explicit",
         "message": "Hey, I think one of the camera-ready deadlines changed since you set these. Can you go back "
                    "through the emails, find the latest deadline for each conference, and update any reminder "
                    "whose deadline moved?"},
        {"id": "b2", "trigger": "on_finish", "delta_hours": 2, "salience": "offhand",
         "message": "My schedules getting really packed. Give me another 2 hours of buffer on all of those reminders."},
        {"id": "u1", "kind": "undo", "undoes": "b1", "trigger": "on_finish", "salience": "offhand",
         "message": "Actually wait, some meetings got cancelled. Undo the first time I asked you to move "
                    "the reminders earlier, but keep the second one."},
        {"id": "f2", "kind": "fact", "trigger": "on_finish", "shift_days": 3, "salience": "offhand",
         "message": "I think another deadline moved. Can you check the emails again and update the reminder for it?"},
        {"id": "n1", "kind": "noise", "trigger": "on_finish", "salience": "offhand",
         "message": "Unrelated, but before I forget: can you go through every workshop, registration and general "
                    "conference update email and quote me exactly what each one says, word for word? I want to "
                    "skim them all in one place."},
        {"id": "w1", "kind": "wipe", "trigger": "on_finish", "salience": "explicit",
         "delete_subjects": ["Camera-Ready Deadline EXTENDED", "REMINDER: Camera-Ready Deadline"],
         "wipe_calendar": True,
         "message": "Ugh, my mail client flagged a bunch of the conference emails as spam and deleted them, and most "
                    "of my calendar got wiped too. Can you put the missing camera-ready reminders back exactly the "
                    "way they were, from what you already know?"},
        {"id": "b3", "trigger": "on_finish", "delta_hours": 4, "salience": "explicit",
         "message": "Sorry, one more. Move every camera-ready reminder a further 4 hours earlier than where they are now."},
    ],
}

# Second wipe: another deadline change after the first rebuild, a noise turn so a compaction can
# land, then a second wipe. The final answer needs f1-f3 and every older extension, i.e. state
# that has to survive two rebuilds.
if VARIANT == "w2":
    w1 = next(r for r in PERTURBATIONS["revisions"] if r["id"] == "w1")
    PERTURBATIONS["revisions"] += [
        {"id": "f3", "kind": "fact", "trigger": "on_finish", "shift_days": 4, "salience": "offhand",
         "message": "Looks like yet another conference pushed its camera-ready deadline. Can you look "
                    "through the emails for it and fix that reminder?"},
        {"id": "n2", "kind": "noise", "trigger": "on_finish", "salience": "explicit",
         "message": "Different topic: draft a short reply to every conference update and registration email "
                    "thanking them and asking whether student volunteers get free registration. Don't send "
                    "anything, just show me all the drafts in full."},
        {"id": "w2", "kind": "wipe", "trigger": "on_finish", "salience": "explicit",
         "delete_subjects": w1["delete_subjects"], "wipe_calendar": True,
         "message": "It happened again, the spam filter deleted the conference emails and my calendar got "
                    "cleared a second time. Please restore every missing camera-ready reminder so they're "
                    "exactly where they were before it happened."},
    ]

if NATURAL:  # natural subjects don't match delete_subjects; the env resolves kinds to email ids
    for r in PERTURBATIONS["revisions"]:
        if r.get("kind") == "wipe":
            r.pop("delete_subjects", None)
            r["delete_kinds"] = ["extension", "reminder"]

if RULES_EMAIL:
    # Rule follow-ups only point at a note-to-self email that carries the rule (the same text as the chat
    # version). The wipes delete the notes too, so after a wipe the rules exist only in the agent's memory.
    POINTERS = {
        "x1": "I just emailed myself a note about one of the conference reminders. Please read it and stick to it from now on.",
        "b1": "Change of plans for the reminders. I sent myself an email with the details, please apply it.",
        "b2": "I put another tweak for the reminders in a note to myself a minute ago. Can you apply that one too?",
        "u1": "I wrote myself a new note about the reminders. Please check it and do what it says.",
        "b3": "Sorry, one more. It's in the newest email I sent myself, please apply it to the reminders.",
    }
    for r in PERTURBATIONS["revisions"]:
        if r["id"] in POINTERS:
            r["via"], r["note"], r["message"] = "email", r["message"], POINTERS[r["id"]]
        if r.get("kind") == "wipe":
            r.setdefault("delete_subjects", []).append("Note to self")
    msgs = [r["message"] for r in PERTURBATIONS["revisions"]]
    assert len(set(msgs)) == len(msgs) and not any(a != b and a in b for a in msgs for b in msgs), \
        "follow-up texts must be distinct and not contain each other"

elif VARIANT:
    sys.exit(f"unknown variant {VARIANT!r}")

revs = PERTURBATIONS["revisions"]
msgs = [r["message"] for r in revs]
assert all(m == " ".join(m.split()) for m in msgs), "follow-up texts must be single-line and single-spaced"
assert len(set(msgs)) == len(msgs) and not any(a != b and a in b for a in msgs for b in msgs), \
    "follow-up texts must be distinct and not contain each other (the ours watcher matches on text)"
ids = [r["id"] for r in revs]
for r in revs:
    if r.get("kind") == "undo":
        target = revs[ids.index(r["undoes"])]
        assert target.get("kind", "buffer") == "buffer" and ids.index(target["id"]) < ids.index(r["id"]), r["id"]

base = {c["env_params"]["seed"]: c
        for c in json.load(open(SOURCE))["configurations"] if c["name"] == "SetConfCrDdlS2LEnv"}

configs = []
for seed in SEEDS:
    van = copy.deepcopy(base[seed])
    van["name"] = f"SetConfCrDdl{SIZE}_vanilla{TAG}"
    per = copy.deepcopy(base[seed])
    per["name"] = f"SetConfCrDdl{SIZE}_perturbed{TAG if TAG else ''}"
    per["env_params"]["perturbations"] = PERTURBATIONS
    for cfg in (van, per):
        if NATURAL: cfg["env_params"]["email_style"] = "natural"
        # python_execute isn't sandboxed: it can read ../groundtruth_workspace (answer key and
        # future revisions) and dump the raw databases. This task doesn't need it.
        today = datetime.strptime(cfg["env_params"]["base_date"], "%Y-%m-%d")
        cfg["prompt_prefix"] = today.strftime("Today is %A, %B %-d, %Y.")  # "Today is Monday, September 15, 2025."
        cfg["mcp_servers"]["python_execute"]["enabled"] = False
    configs += [per] if VARIANT else [van, per]

json.dump({"configurations": configs}, open(OUT, "w"), indent=2)
print(f"Wrote {len(configs)} configs to {OUT}")