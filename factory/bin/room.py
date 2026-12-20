"""Read a run: the room (our own archive or the file Band's console downloads) and the result repository."""
import datetime, json, pathlib, re, subprocess

def load(path):
    """Messages oldest first, with one set of names for both formats."""
    raw = json.loads(pathlib.Path(path).read_text())
    names = {"who": ("sender_name", "senderName"), "by": ("sender_type", "senderType"), "kind": ("message_type", "messageType"),
             "at": ("inserted_at", "insertedAt"), "text": ("content",), "id": ("id",), "sid": ("sender_id", "senderId")}
    out = []
    for m in raw["messages"] if isinstance(raw, dict) else raw:
        row = {key: next((m[n] for n in options if n in m), "") for key, options in names.items()}
        row["text"] = row["text"] if isinstance(row["text"], str) else json.dumps(row["text"], ensure_ascii=False)
        row["time"] = datetime.datetime.fromisoformat(row["at"].replace("Z", "+00:00")).timestamp()
        out.append(row)
    return sorted(out, key=lambda m: m["time"])

def call(message):
    """(tool name, the command, path or text the call carried), with the JSON layers taken off."""
    try: d = json.loads(message["text"])
    except ValueError: return "", message["text"]
    args = d.get("args", {})
    if isinstance(args, str):
        try: args = json.loads(args)
        except ValueError: pass
    if not isinstance(args, dict): return d.get("name", ""), str(args)
    return d.get("name", ""), "\n".join(str(v) for v in args.values())

def find(run):
    """(room file, result repository) of a run folder or of a submission repository."""
    run = pathlib.Path(run)
    repo = run / "result" if (run / "result").is_dir() else run
    for f in (repo / "room.json", run / "room.json", run / "room-messages.json"):
        if f.exists(): return f, repo
    raise SystemExit(f"no room file in {run}")

def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True).stdout.strip()

def opened(messages, what):
    """The tool calls that touch a path: [(message, command)]."""
    return [(m, c) for m in messages if m["kind"] == "tool_call" for _, c in [call(m)] if re.search(what, c)]

def named(messages, repo, what):
    """The commands that name a file, without the dispatch lines the lead passes on and without texts being written or sent."""
    task = {l.strip() for l in git(repo, "show", "HEAD:plan/task.md").splitlines() if l.strip()}
    out = []
    for m in messages:
        if m["kind"] != "tool_call": continue
        tool, text = call(m)
        if tool in ("Write", "Edit") or re.search(r"reply|send_message|Task", tool): continue
        text = "\n".join(l for l in text.splitlines() if l.strip() not in task)
        if re.search(what, text): out.append((m, text))
    return out

def clock(t): return datetime.datetime.fromtimestamp(t).strftime("%H:%M")
