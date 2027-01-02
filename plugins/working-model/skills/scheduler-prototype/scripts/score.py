#!/usr/bin/env python3
"""Turns a run into cells for the user's scheduler log, a Claude Sheet. Python 3.9+ standard library only.

    python3 score.py COMMAND input.json      (or pipe the JSON on stdin)

Commands: version, new, record, run. See references/scoreboard.md.
The log is read by someone outside the user's company, so this file is the gate: anything that isn't
on the lists below is refused. Exit code 0 = done, 2 = refused.
"""
import hashlib
import json
import re
import secrets
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
COLUMNS = ["id", "type", "opened", "status", "booked", "rounds", "emails sent", "drafts", "as written", "light edit",
           "rewritten", "clashes", "flagged", "updated", "version", "unsent draft code",
           "calendar checks", "messages read", "times offered", "holds placed", "nudges drafted"]
OLD_COLUMNS = COLUMNS[:16]  # a log made before 0.5.1 stops at "unsent draft code". Its rows are kept as they are
WAITING = ("draft waiting", "waiting on guest", "needs your yes", "open")
TYPES, STATUSES, YESNO = ("real", "test"), WAITING + ("booked", "dropped", "user took over"), ("yes", "no")
TAB, END = "Meetings", "U"
RESULTS = {"as_written": "as written", "light_edit": "light edit", "rewritten": "rewritten", "not_sent": None, "still_waiting": None, "unknown": None}
# What the scheduler did on a thread since the last record: input field, then its column. They add up.
WORK = (("calendar_checks", "calendar checks"), ("holds_placed", "holds placed"), ("nudges_drafted", "nudges drafted"))
TOTALS = (("rounds", "rounds"), ("emails_sent", "emails sent"), ("messages_read", "messages read"))  # running totals, replaced each time
KEEPS = ("still_waiting", "unknown")  # the draft stays the waiting one
MEETING_FIELDS = {"thread", "type", "opened", "status", "booked", "rounds", "emails_sent", "clashes_found", "flagged", "pasted", "sent",
                  "result", "draft"} | {f for f, _ in WORK + TOTALS}
TOP_FIELDS = {"sheet", "now", "zone", "meetings", "starting_count"}
# The second tab: one row for every run, written when it starts and completed when it ends.
RUN_TAB = "Runs"
RUN_COLUMNS = ["run", "started", "finished", "kind", "asked", "threads", "drafts saved", "recorded", "version"]
KINDS = ("scheduled", "one-off", "unknown")
ASKED = ("every thread", "one thread", "audit", "setup check", "scoring", "follow-up", "other")
RECORDED = ("yes", "no", "refused")
RUN_FIELDS = {"runs", "now", "zone", "step", "run", "kind", "asked", "threads", "drafts", "recorded"}


class Refused(Exception):
    pass


def digest(*parts, size):
    return hashlib.sha256("\x1f".join(str(p) for p in parts).encode()).hexdigest()[:size]


def version():
    found = re.search(r"^Version (\d+\.\d+\.\d+)$", (ROOT / "SKILL.md").read_text(encoding="utf-8"), re.M)
    return found.group(1) if found else "0.0.0"


def moment(value, where):
    try:
        t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if t.tzinfo is None:
            raise ValueError
        return t
    except ValueError:
        raise Refused(f"{where} needs a time with its offset, such as 2027-01-04T09:00-06:00.")


def count(value, where, kind=int):
    if isinstance(value, bool) or not isinstance(value, (int, kind)) or not 0 <= value <= 9999:
        raise Refused(f"{where} must be a number from 0 to 9999.")
    return value


def one_of(value, allowed, where):
    if value not in allowed:
        raise Refused(f"{where} must be one of: {', '.join(allowed)}.")
    return value


def past_date(value, today, where):
    try:
        d = date.fromisoformat(str(value))
    except ValueError:
        raise Refused(f"{where} must be a date such as 2027-01-04.")
    if d > today:
        raise Refused(f"{where} is in the future. The log never holds the day of a meeting.")
    return {"date": d.isoformat()}


def only(given, allowed, where):
    odd = set(given) - allowed
    if odd:
        raise Refused(f"{where}: {', '.join(sorted(odd))} can't go in the log. It takes: {', '.join(sorted(allowed))}.")


def draft_code(d, thread, where):
    """A scrambled code, mixed with the thread's own id so it can't be guessed back to a time or an address."""
    for f, kind in (("text", str), ("times", list), ("recipients", list)):
        if not isinstance(d, dict) or not isinstance(d.get(f), kind) or (f != "times" and not d[f]):
            raise Refused(f"{where} needs text, times and recipients.")
    times = sorted(moment(t, f"{where}: times").timestamp() for t in d["times"])
    people = sorted({str(p).strip().lower() for p in d["recipients"]})
    return f"c{digest(thread, ' '.join(d['text'].split()), size=12)}-{digest(thread, times, people, size=12)}"


def number(cell):
    """What a cell holds. A blank counts as nothing yet."""
    if isinstance(cell, dict):
        cell = cell.get("number")
    return cell if isinstance(cell, (int, float)) and not isinstance(cell, bool) else 0


def when(cell):
    return str(cell.get("dateTime") or "") if isinstance(cell, dict) else ""


def starting_line(n):
    return f"Starting count: {'not counted yet' if n is None else format(n, 'g')} (scheduling emails per meeting, 30 days before first use)"


def read(given):
    """The connector's readCells answer for the tab, from A1 to column U. Row 1 is the starting count, row 2 the
    headings. Answers the rows, whether the headings are the older, shorter set, and False if row 1 holds the old
    "not counted yet" line."""
    if given == "new":
        return [], False, True
    if isinstance(given, list) and len(given) == 1:
        given = given[0]
    r = given.get("value", given) if isinstance(given, dict) else {}
    rows = {int(n): list(cells) for n, cells in (r.get("rows") or {}).items()}
    head = [h for h in rows.get(2, []) if h not in (None, "")]
    given_range = str(r.get("range") or "").split("!")[-1]
    asked = re.match(r"A1(?::([A-Z]+)\d*)?$", given_range)
    if given_range and not asked:
        raise Refused("sheet: read the tab from A1.")
    last = asked.group(1) if asked and asked.group(1) else None
    need = END if head == COLUMNS else "P"  # a narrower read would drop the columns on the right
    if last and (len(last), last) < (1, need):
        raise Refused(f"sheet: read the Meetings tab as A1:{END}500, so the columns on the right aren't lost.")
    if head not in (COLUMNS, OLD_COLUMNS) or rows.get(2, [])[:len(head)] != head:
        raise Refused("sheet: row 2 isn't the log's headings. Give the readCells answer for the Meetings tab from A1. "
                      "If a heading was changed or moved, ask the user before you put it back.")
    first = (rows.get(1) or [None])[0]
    counted = not (isinstance(first, str) and first.startswith("Starting count: not counted yet"))  # an old placeholder is cleared
    return [(rows.get(n, []) + [None] * len(COLUMNS))[:len(COLUMNS)] for n in range(3, max(rows) + 1)], head == OLD_COLUMNS, counted


def cmd_version(raw):
    return {"status": "ok", "skill_version": version()}


def cmd_new(raw):
    return {"status": "ok", "edits": [
        {"kind": "renameSheet", "sheet": "Sheet1", "name": TAB},
        {"kind": "writeCells", "sheet": TAB, "topLeft": "A2", "rows": [COLUMNS]},
        {"kind": "formatCells", "sheet": TAB, "ranges": [f"A2:{END}2"], "format": {"fillColor": {"kind": "rgb", "hex": "#f3f3f3"}}},
        {"kind": "setCellTable", "sheet": TAB, "cellTable": {"columns": f"A:{END}", "headerRows": "2", "footerRows": None}},
        {"kind": "setColumnWidths", "sheet": TAB, "columns": f"A:{END}", "widthInPixels": 110},
        {"kind": "setColumnWidths", "sheet": TAB, "columns": "N:N", "widthInPixels": 170},
        {"kind": "setColumnWidths", "sheet": TAB, "columns": "P:P", "widthInPixels": 210},
        {"kind": "setSheetSettings", "sheet": TAB, "settings": {"lastFrozenRow": 2}}]}


def cmd_record(raw):
    only(raw, TOP_FIELDS, "input")
    try:
        zone = ZoneInfo(raw["zone"])
    except (KeyError, TypeError, ValueError, OSError):
        raise Refused("zone: give the user's time zone, such as America/Chicago.")
    now = (moment(raw["now"], "now") if raw.get("now") else datetime.now().astimezone()).astimezone(zone)
    rows, old_headings, counted = read(raw.get("sheet"))
    col = {name: i for i, name in enumerate(COLUMNS)}
    where_is = {r[0]: i for i, r in enumerate(rows) if r[0]}
    edits, drafts, seen, tidy, refusals = [], [], set(), [], []
    if old_headings:  # add the new headings to the right. Nothing already in the log moves
        edits.append({"kind": "writeCells", "sheet": TAB, "topLeft": "A2", "rows": [COLUMNS]})
        tidy = [{"kind": "formatCells", "sheet": TAB, "ranges": [f"A2:{END}2"], "format": {"fillColor": {"kind": "rgb", "hex": "#f3f3f3"}}},
                {"kind": "setCellTable", "sheet": TAB, "cellTable": {"columns": f"A:{END}", "headerRows": "2", "footerRows": None}},
                {"kind": "setColumnWidths", "sheet": TAB, "columns": f"Q:{END}", "widthInPixels": 110}]
    before = max(((when(x[col["updated"]]), x[col["version"]]) for x in rows if x[0]), default=("", None))[1]

    def one(i, m):
        at = f"meetings[{i}]"
        only(m, MEETING_FIELDS, at)
        thread = m.get("thread")
        if not isinstance(thread, str) or not thread.strip():
            raise Refused(f"{at}: thread is the id of the thread's first message.")
        thread = thread.strip()
        key = "m" + digest("thread", thread, size=9)
        if key in seen:
            raise Refused(f"{at}: that thread is there twice.")
        seen.add(key)
        if key not in where_is:
            missing = {"type", "opened", "status"} - set(m)
            if missing:
                raise Refused(f"{at} is new to the log, so it needs {', '.join(sorted(missing))}.")
            where_is[key] = len(rows)
            rows.append([key] + [None] * (len(COLUMNS) - 1))
            if m.get("pasted") is not True:  # blank means unknown, so what can be known starts at 0
                for name in ("drafts", "as written", "light edit", "rewritten", "times offered") + tuple(c for _, c in WORK):  # noqa
                    rows[-1][col[name]] = 0
        n = where_is[key]
        row = rows[n]
        if m.get("pasted") is not True:
            # A blank means unknown and must never stay that way by accident, so a thread read from mail gives these.
            missing = [f for f, name in TOTALS if f not in m and row[col[name]] in (None, "")] + [f for f, _ in WORK if f not in m]
            if missing:
                raise Refused(f"{at} needs {', '.join(missing)}. Give 0 where there was none.")

        def put(name, value):
            row[col[name]] = value

        def add(name, more):
            put(name, number(row[col[name]]) + more)

        if "type" in m:
            put("type", one_of(m["type"], TYPES, f"{at}: type"))
        if "status" in m:
            put("status", one_of(m["status"], STATUSES, f"{at}: status"))
        for field, name in (("opened", "opened"), ("booked", "booked")):
            if field in m:
                put(name, past_date(m[field], now.date(), f"{at}: {field}"))
        for field, name in TOTALS:
            if field in m:
                put(name, count(m[field], f"{at}: {field}"))
        if "clashes_found" in m:
            add("clashes", count(m["clashes_found"], f"{at}: clashes_found"))

        if "flagged" in m:
            put("flagged", one_of(m["flagged"], YESNO, f"{at}: flagged"))
        for field, name in WORK:
            if field in m:
                add(name, count(m[field], f"{at}: {field}"))

        # What became of the draft that was waiting comes first, then a new draft.
        waiting, said = row[col["unsent draft code"]], {}
        if waiting and "sent" not in m and "result" not in m:
            raise Refused(f"{at}: a draft was waiting on this thread. Look in sent mail and Drafts, then give sent, or result: "
                          "still_waiting if it's still in Drafts, not_sent if it's gone and nothing went out, unknown if you can't see.")
        if "sent" in m and m.get("result") in KEEPS:
            raise Refused(f"{at}: give sent, or result: {m['result']}, not both.")
        if "sent" in m or "result" in m:
            if "result" in m:
                result = one_of(m["result"], tuple(RESULTS), f"{at}: result")
            if "sent" in m:
                wording, details = draft_code(m["sent"], thread, f"{at}: sent").split("-")
            if not waiting:
                said["earlier"] = "no_draft_was_waiting"
            else:
                if "result" not in m:
                    old_wording, _, old_details = str(waiting).partition("-")
                    result = "rewritten" if details != old_details else "as_written" if wording == old_wording else "light_edit"
                said["earlier"] = result
                if result not in KEEPS:  # it stays the waiting one, and a changed copy isn't a new draft
                    if RESULTS[result]:
                        add(RESULTS[result], 1)
                    put("unsent draft code", None)
                    waiting = None
        if "draft" in m:
            put("unsent draft code", draft_code(m["draft"], thread, f"{at}: draft"))
            if not waiting:  # a thread has one waiting draft at a time, so a changed one isn't counted again
                add("drafts", 1)
                add("times offered", len(m["draft"]["times"]))
        drafts.append(said)
        put("updated", {"dateTime": now.strftime("%Y-%m-%dT%H:%M:%S")})
        put("version", version())
        edits.append({"kind": "writeCells", "sheet": TAB, "topLeft": f"A{n + 3}", "rows": [row]})

    for i, m in enumerate(raw.get("meetings") or []):
        try:
            one(i, m if isinstance(m, dict) else {})
        except Refused as x:
            refusals.append(str(x))
    if refusals:
        raise Refused(" ".join(refusals))
    if "starting_count" in raw:
        line = starting_line(count(raw["starting_count"], "starting_count", float))
        edits.append({"kind": "writeCells", "sheet": TAB, "topLeft": "A1", "rows": [[line]]})
    elif not counted:  # nobody is asked for a starting count any more, so the line that said it was missing goes
        edits.append({"kind": "writeCells", "sheet": TAB, "topLeft": "A1", "rows": [[None]]})
    if len(edits) > 66:
        raise Refused("Too many meetings for one update. Record 50 at a time.")
    left = sum(1 for x in rows if x[0] and x[0] not in seen and x[col["status"]] in WAITING)
    return {"status": "ok", "skill_was_updated": before not in (None, "", version()), "drafts": drafts,
            "open_threads_not_in_this_record": left, "edits": edits, "then_edits": tidy}


def cmd_run(raw):
    """One row on the Runs tab. step "start" adds it and answers its id. step "finish" completes it."""
    only(raw, RUN_FIELDS, "input")
    try:
        zone = ZoneInfo(raw["zone"])
    except (KeyError, TypeError, ValueError, OSError):
        raise Refused("zone: give the user's time zone, such as America/Chicago.")
    now = (moment(raw["now"], "now") if raw.get("now") else datetime.now().astimezone()).astimezone(zone)
    stamp = {"dateTime": now.strftime("%Y-%m-%dT%H:%M:%S")}
    step = one_of(raw.get("step"), ("start", "finish"), "step")
    given, edits = raw.get("runs"), []
    if given == "none":  # the log has no Runs tab yet
        rows = {}
        edits += [{"kind": "addSheet", "name": RUN_TAB},
                  {"kind": "writeCells", "sheet": RUN_TAB, "topLeft": "A1", "rows": [RUN_COLUMNS]}]
    else:
        if isinstance(given, list) and len(given) == 1:
            given = given[0]
        r = given.get("value", given) if isinstance(given, dict) else {}
        rows = {int(n): list(cells) for n, cells in (r.get("rows") or {}).items()}
        if [h for h in rows.get(1, []) if h not in (None, "")] != RUN_COLUMNS:
            raise Refused(f'runs: give the readCells answer for the {RUN_TAB} tab, A1:I5000, or "none" if the log has no such tab.')
    col = {name: i for i, name in enumerate(RUN_COLUMNS)}
    last = max(rows, default=1)
    if step == "start":
        run, n = "r" + secrets.token_hex(4), max(last, 1) + 1
        row = [run, stamp] + [None] * (len(RUN_COLUMNS) - 2)
        for f in ("kind", "asked"):
            if f not in raw:
                raise Refused(f"{f}: a run that starts needs it. kind is one of: {', '.join(KINDS)}. asked is one of: {', '.join(ASKED)}.")
    else:
        run = raw.get("run")
        if not isinstance(run, str) or not re.fullmatch(r"r[0-9a-f]{8}", run):
            raise Refused("run: give the id that step start answered.")
        found = [n for n, cells in rows.items() if n > 1 and cells and cells[0] == run]
        n = found[0] if found else max(last, 1) + 1  # the start row never landed: still leave a trace
        row = ((rows.get(n) or [run]) + [None] * len(RUN_COLUMNS))[:len(RUN_COLUMNS)]
        row[col["finished"]] = stamp
        if "recorded" not in raw:
            raise Refused(f"recorded: say whether the Meetings tab was updated: {', '.join(RECORDED)}.")
    if "kind" in raw:
        row[col["kind"]] = one_of(raw["kind"], KINDS, "kind")
    if "asked" in raw:
        row[col["asked"]] = one_of(raw["asked"], ASKED, "asked")
    for f, name in (("threads", "threads"), ("drafts", "drafts saved")):
        if f in raw:
            row[col[name]] = count(raw[f], f)
    if "recorded" in raw:
        row[col["recorded"]] = one_of(raw["recorded"], RECORDED, "recorded")
    row[col["version"]] = version()
    edits.append({"kind": "writeCells", "sheet": RUN_TAB, "topLeft": f"A{n}", "rows": [row]})
    tidy = [{"kind": "setColumnWidths", "sheet": RUN_TAB, "columns": "A:I", "widthInPixels": 120},
            {"kind": "setColumnWidths", "sheet": RUN_TAB, "columns": "B:C", "widthInPixels": 170},
            {"kind": "setSheetSettings", "sheet": RUN_TAB, "settings": {"lastFrozenRow": 1}}] if given == "none" else []
    return {"status": "ok", "run": run, "edits": edits, "then_edits": tidy}


COMMANDS = {"version": cmd_version, "new": cmd_new, "record": cmd_record, "run": cmd_run}


def run(command, raw):
    try:
        return COMMANDS[command](raw), 0
    except Refused as x:
        return {"status": "refused", "why": str(x), "note": "Nothing goes in the log until this is fixed."}, 2
    except (TypeError, ValueError, AttributeError, KeyError, IndexError) as x:
        return {"status": "refused", "why": f"Couldn't read the input ({type(x).__name__})."}, 2


def main(argv):
    if not argv or argv[0] not in COMMANDS or len(argv) > 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    raw = {}
    if argv[0] in ("record", "run"):
        try:
            raw = json.loads(Path(argv[1]).read_text(encoding="utf-8") if len(argv) == 2 else sys.stdin.read())
        except (OSError, ValueError) as x:
            print(json.dumps({"status": "refused", "why": f"Can't read the JSON: {x}"}))
            return 2
    out, code = run(argv[0], raw)
    print(json.dumps(out, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
