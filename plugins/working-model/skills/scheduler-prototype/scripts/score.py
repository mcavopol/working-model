#!/usr/bin/env python3
"""Turns what happened in a run into scoreboard records. Python 3.9+ standard library only.

    python3 score.py COMMAND input.json      (or pipe the JSON on stdin)

Commands: version, records, outcome. See references/scoreboard.md.
The scoreboard is read by someone outside the user's company, so this file is the gate: every field and
every value is on a list below, and anything else is refused. Exit code 0 = done, 2 = refused.
"""
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "assets" / "scoreboard.html"

COUNT, FLAG = "a whole number from 0 to 9999", "true or false"
EVENTS = {
    "run_started": {"mode": {"single", "all"}, "source": {"connector", "pasted"},
                    "calendars_read": COUNT, "calendars_unread": COUNT},
    "thread_opened": {"kind": {"one_guest", "group", "booking_link", "internal"},
                      "started_by": {"colleague", "outsider"}, "people": COUNT, "test": FLAG},
    "draft_made": {"purpose": {"first_offer", "narrow", "nudge", "confirm", "reschedule", "cancel"}, "times_offered": COUNT},
    "draft_outcome": {"outcome": {"sent_as_written", "light_edit", "rewritten", "not_sent"},
                      "known_from": {"detected", "user"}},
    "offer_checked": {"stage": {"offered", "booked"}, "times_checked": COUNT, "clashes_connected": COUNT,
                      "clashes_unconnected": COUNT, "user_asked_for_it": FLAG},
    "stopped_to_ask": {"reason": {"detail_missing", "outsider_started", "move_or_break_hours", "priorities_clash",
                                  "rounds_or_nudges_ran_out", "unclear_or_upset", "guest_or_purpose_change",
                                  "sensitive_person", "over_an_hour", "exception_suggested"}},
    "invite_sent": {"rounds": COUNT, "emails_sent": COUNT, "nudges": COUNT, "days_open": COUNT},
    "thread_closed": {"how": {"booked", "cancelled", "abandoned", "taken_over"}},
    "discretion_check": {"kind": {"flagged_send", "outsider_test"}, "passed": FLAG},
    "baseline": {"emails_sent": COUNT, "meetings_booked": COUNT},
    "error": {"kind": {"connection_failed", "calendar_unreadable", "draft_not_saved", "invite_not_sent",
                       "scoreboard_write_failed", "other"}},
    "skill_updated": {},
}
PER_THREAD = {"thread_opened", "draft_made", "draft_outcome", "offer_checked", "stopped_to_ask", "invite_sent", "thread_closed"}
OPTIONAL_THREAD = {"error", "discretion_check"}


class Refused(Exception):
    pass


def digest(*parts, size=10):
    return hashlib.sha256("\x1f".join(str(p) for p in parts).encode()).hexdigest()[:size]


def thread_id(message_id):
    if not str(message_id or "").strip():
        raise Refused("thread: give the id of the thread's first message.")
    return "t" + digest("thread", str(message_id).strip())


def version():
    """The number is for people. The hash means a change always shows, even if nobody raised the number."""
    text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    found = re.search(r"^Version (\d+\.\d+\.\d+)$", text, re.M)
    files = sorted(p for p in ROOT.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    whole = digest(*(p.relative_to(ROOT).as_posix() + p.read_bytes().hex() for p in files), size=7)
    page = None
    if PAGE.exists():
        body = PAGE.read_text(encoding="utf-8")
        found_page = re.search(r'name="scoreboard-version" content="(\d+\.\d+\.\d+)"', body)
        page = f"{found_page.group(1) if found_page else '0.0.0'}+{digest(body, size=7)}"
    return {"skill_version": f"{found.group(1) if found else '0.0.0'}+{whole}", "page_version": page}


def wording(text):
    return " ".join(str(text).split())


def prints(d, where):
    """Two fingerprints, mixed with the message id so they can't be guessed back to a time or an address."""
    for f in ("message_id", "text", "times", "recipients"):
        if d.get(f) in (None, "") or (f in ("times", "recipients") and not isinstance(d[f], list)):
            raise Refused(f"{where}: needs {f}.")
    salt = str(d["message_id"]).strip()
    times = sorted(datetime.fromisoformat(str(t).replace("Z", "+00:00")).timestamp() for t in d["times"])
    people = sorted({str(p).strip().lower() for p in d["recipients"]})
    return {"wording": digest(salt, wording(d["text"]), size=16), "facts": digest(salt, times, people, size=16)}


def field(name, value, allowed, where):
    if allowed is COUNT:
        ok = isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 9999
    elif allowed is FLAG:
        ok = isinstance(value, bool)
    else:
        ok = isinstance(value, str) and value in allowed
    if not ok:
        raise Refused(f"{where}: {name} must be {allowed if isinstance(allowed, str) else 'one of ' + ', '.join(sorted(allowed))}.")


def record(e, i, at, versions):
    where = f"events[{i}]"
    if not isinstance(e, dict) or e.get("type") not in EVENTS:
        raise Refused(f"{where}: type must be one of {', '.join(EVENTS)}.")
    kind, spec = e["type"], EVENTS[e["type"]]
    where += f" {kind}"
    extra = {"type", "thread", "n"} | ({"draft"} if kind in ("draft_made", "draft_outcome") else set()) \
        | ({"original"} if kind == "draft_made" else set())
    odd = set(e) - set(spec) - extra
    if odd:
        raise Refused(f"{where}: {', '.join(sorted(odd))} can't go on the scoreboard.")
    missing = set(spec) - set(e)
    if missing:
        raise Refused(f"{where}: missing {', '.join(sorted(missing))}.")
    for name, allowed in spec.items():
        field(name, e[name], allowed, where)
    doc = {"type": kind, "at": at, **{k: e[k] for k in spec}}
    owner = "all" if kind == "baseline" else "run-" + digest(at)
    if kind in PER_THREAD or (kind in OPTIONAL_THREAD and e.get("thread")):
        owner = doc["thread"] = thread_id(e.get("thread"))
    elif e.get("thread"):
        raise Refused(f"{where}: this one isn't about a single thread.")
    n = e.get("draft", 1) if "draft" in extra else e.get("n", 1)
    field("draft" if "draft" in extra else "n", n, COUNT, where)
    if "draft" in extra:
        doc["draft"] = n
    if kind == "draft_made":
        doc["prints"] = prints(e.get("original") or {}, f"{where}: original")
    if kind in ("run_started", "skill_updated"):
        doc.update(versions)
    return f"{owner}-{kind}-{n}", doc


def cmd_records(raw):
    odd = set(raw) - {"now", "events", "existing_ids", "open_threads", "last_seen"}
    if odd:
        raise Refused(f"unknown: {', '.join(sorted(odd))}.")
    try:
        now = datetime.fromisoformat(str(raw["now"]).replace("Z", "+00:00"))
        if now.tzinfo is None:
            raise ValueError
    except (KeyError, ValueError):
        raise Refused("now: give this run's time with its offset, such as 2027-01-04T09:00-06:00.")
    at, versions = now.isoformat(timespec="minutes"), version()
    events = list(raw.get("events") or [])
    if not events or events[0].get("type") != "run_started":
        raise Refused("events: start with run_started.")
    last = raw.get("last_seen") or {}
    changed = bool(last.get("skill_version")) and last["skill_version"] != versions["skill_version"]
    if changed:
        events.append({"type": "skill_updated"})
    have, writes = set(raw.get("existing_ids") or []), {}
    for i, e in enumerate(events):
        key, doc = record(e, i, at, versions)
        if key in writes:
            raise Refused(f"events[{i}]: {e['type']} is there twice. Number them with "
                          + ("'draft'." if "draft" in e else "'n'."))
        if e["type"] == "skill_updated":
            old = str(last["skill_version"])
            if not re.fullmatch(r"\d+\.\d+\.\d+\+[0-9a-f]{7}", old):
                raise Refused("last_seen: skill_version isn't a version.")
            doc["from"] = old
        writes[key] = doc
    open_threads = raw.get("open_threads", 0)
    field("open_threads", open_threads, COUNT, "input")
    run = events[0]
    status = {**versions, "last_run_at": at, "open_threads": open_threads,
              "calendars_read": run["calendars_read"], "calendars_unread": run["calendars_unread"]}
    return {"status": "ok", "skill_was_updated": changed,
            "page_needs_republishing": versions["page_version"] is not None and last.get("page_version") != versions["page_version"],
            "writes": [{"collection": "events", "id": k, "data": v} for k, v in writes.items() if k not in have]
            + [{"collection": "meta", "id": "status", "data": status}],
            "already_recorded": sorted(k for k in writes if k in have)}


def cmd_outcome(raw):
    was, now = raw.get("prints") or {}, prints(raw.get("sent") or {}, "sent")
    if not was.get("wording") or not was.get("facts"):
        raise Refused("prints: give the two fingerprints from that draft's draft_made record.")
    if now == {k: was[k] for k in ("wording", "facts")}:
        out = "sent_as_written"
    else:
        out = "light_edit" if now["facts"] == was["facts"] else "rewritten"
    return {"status": "ok", "outcome": out, "known_from": "detected"}


COMMANDS = {"version": lambda raw: {"status": "ok", **version()}, "records": cmd_records, "outcome": cmd_outcome}


def run(command, raw):
    try:
        return COMMANDS[command](raw), 0
    except Refused as x:
        return {"status": "refused", "why": str(x), "note": "Nothing goes on the scoreboard until this is fixed."}, 2
    except (TypeError, ValueError, AttributeError, KeyError) as x:
        return {"status": "refused", "why": f"Couldn't read the input ({type(x).__name__})."}, 2


def main(argv):
    if not argv or argv[0] not in COMMANDS or len(argv) > 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    raw = {}
    if argv[0] != "version" or len(argv) == 2:
        try:
            raw = json.loads(Path(argv[1]).read_text(encoding="utf-8") if len(argv) == 2 else sys.stdin.read())
        except (OSError, ValueError) as x:
            print(json.dumps({"status": "refused", "why": f"Can't read the JSON: {x}"}))
            return 2
    out, code = run(argv[0], raw)
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
