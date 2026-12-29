#!/usr/bin/env python3
"""Date arithmetic for a scheduling assistant. Python 3.9+ standard library only.

    python3 sched.py COMMAND input.json      (or pipe the JSON on stdin)

Commands: slots, check, intersect, format, weekday, nudge, leaks. See references/script.md.
JSON in, JSON out. In every answer, "send" is safe to put in an email to guests
and "private" is for the requester only. Exit code 0 = answered, 2 = bad input.
"""
import difflib
import json
import re
import statistics
import sys
from datetime import date, datetime, time, timedelta, timezone

try:
    from zoneinfo import ZoneInfo, available_timezones
except ImportError:  # Python < 3.9
    ZoneInfo = None

UTC = timezone.utc
MIN = timedelta(minutes=1)
DAY = timedelta(days=1)
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]

# Every default the script applies on its own. All can be overridden in the input.
DEFAULTS = {
    "hours": ["08:00", "17:00"], "buffer_minutes": 15, "length_minutes": 30, "count": 3,
    "days_ahead": 14, "max_days_ahead": 42, "travel_minutes": 30, "clear_before_minutes": 0,
    "holidays": "us_federal", "mode": "times",
}
IN_A_ROW_GAP = 30       # meetings less than this many minutes apart count as "in a row"
MIN_WINDOW = 60         # shortest window worth offering a group
MAX_WINDOWS = 3        # each window is held, so more would block out the host's week
LONGEST_WINDOW = 180    # minutes
NUDGE_1_HALVES, NUDGE_2_HALVES, CLOSE_HALVES, HOLD_DAYS = 3, 6, 3, 3


class InputError(Exception):
    def __init__(self, errors):
        self.errors = [errors] if isinstance(errors, str) else list(errors)
        super().__init__("; ".join(self.errors))


# ---------------------------------------------------------------- time zones

# "EST" is what people say all year for New York time, so these map to places, not fixed offsets.
ZONE_NAMES = {
    "ct": "America/Chicago", "cst": "America/Chicago", "cdt": "America/Chicago", "central": "America/Chicago",
    "et": "America/New_York", "est": "America/New_York", "edt": "America/New_York", "eastern": "America/New_York",
    "mt": "America/Denver", "mst": "America/Denver", "mdt": "America/Denver", "mountain": "America/Denver",
    "pt": "America/Los_Angeles", "pst": "America/Los_Angeles", "pdt": "America/Los_Angeles",
    "pacific": "America/Los_Angeles", "akst": "America/Anchorage", "hst": "Pacific/Honolulu",
    "bst": "Europe/London", "uk": "Europe/London", "ireland": "Europe/Dublin", "cet": "Europe/Paris",
    "cest": "Europe/Paris", "eet": "Europe/Athens", "india": "Asia/Kolkata", "jst": "Asia/Tokyo",
    "japan": "Asia/Tokyo", "aest": "Australia/Sydney", "aedt": "Australia/Sydney", "utc": "UTC", "z": "UTC",
    "gmt": "UTC", "arizona": "America/Phoenix",
    # Windows names, which Outlook uses
    "central standard time": "America/Chicago", "eastern standard time": "America/New_York",
    "mountain standard time": "America/Denver", "us mountain standard time": "America/Phoenix",
    "pacific standard time": "America/Los_Angeles", "alaskan standard time": "America/Anchorage",
    "hawaiian standard time": "Pacific/Honolulu", "atlantic standard time": "America/Halifax",
    "gmt standard time": "Europe/London", "w. europe standard time": "Europe/Berlin",
    "romance standard time": "Europe/Paris", "central europe standard time": "Europe/Budapest",
    "central european standard time": "Europe/Warsaw", "e. europe standard time": "Europe/Chisinau",
    "gtb standard time": "Europe/Athens", "fle standard time": "Europe/Helsinki",
    "israel standard time": "Asia/Jerusalem", "arabian standard time": "Asia/Dubai",
    "india standard time": "Asia/Kolkata", "china standard time": "Asia/Shanghai",
    "singapore standard time": "Asia/Singapore", "tokyo standard time": "Asia/Tokyo",
    "aus eastern standard time": "Australia/Sydney", "new zealand standard time": "Pacific/Auckland",
    "e. south america standard time": "America/Sao_Paulo", "coordinated universal time": "UTC",
}
GENERIC = {"America/Chicago": "CT", "America/New_York": "ET", "America/Denver": "MT",
           "America/Los_Angeles": "PT", "America/Phoenix": "Arizona time", "America/Anchorage": "Alaska time",
           "Pacific/Honolulu": "Hawaii time", "Asia/Kolkata": "India time", "UTC": "UTC"}
US_ALIASES = {"America/Detroit": "ET", "America/Indiana/Indianapolis": "ET", "America/Boise": "MT",
              "US/Central": "CT", "US/Eastern": "ET", "US/Mountain": "MT", "US/Pacific": "PT"}
AMBIGUOUS_ZONES = {"ist": "Europe/Dublin (Ireland), Asia/Kolkata (India) or Asia/Jerusalem (Israel)"}


def zone(name, where="zone"):
    if ZoneInfo is None:
        raise InputError("This needs Python 3.9 or later (zoneinfo). Don't work times out by hand instead.")
    if not isinstance(name, str) or not name.strip():
        raise InputError(f"{where}: the time zone is missing. If the thread doesn't show it, ask that person.")
    raw = name.strip()
    low = raw.lower()
    if low in AMBIGUOUS_ZONES:
        raise InputError(f"{where}: '{raw}' is ambiguous. Use {AMBIGUOUS_ZONES[low]}.")
    key = ZONE_NAMES.get(low, raw)
    try:
        return ZoneInfo(key)
    except Exception:
        pass
    names = available_timezones()
    if not names:
        raise InputError("No time zone data on this machine. Run 'pip install tzdata' and try again. "
                         "Don't work times out by hand instead.")
    tail = low.replace(" ", "_")
    hits = sorted(n for n in names if n.lower() == tail or n.lower().split("/")[-1] == tail)
    if len(hits) == 1:
        return ZoneInfo(hits[0])
    near = hits or difflib.get_close_matches(raw, names, 3)
    raise InputError(f"{where}: unknown time zone '{raw}'. Use a name like America/Chicago or Europe/Dublin."
                     + (f" Did you mean {', '.join(near)}?" if near else ""))


def zone_label(z, override=None):
    if override:
        return override
    key = getattr(z, "key", "UTC")
    return GENERIC.get(key) or US_ALIASES.get(key) or key.split("/")[-1].replace("_", " ") + " time"


# ---------------------------------------------------------------- parsing

def norm(key):
    return re.sub(r"[^a-z0-9]+", "_", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(key)).lower()).strip("_")


def clean(d, allowed, where, errs, aliases=None, strict=True):
    """Normalize keys. An unknown key is an error, because a typo here could hide a busy calendar."""
    if not isinstance(d, dict):
        errs.append(f"{where}: expected an object, got {json.dumps(d)[:60]}")
        return {}
    out = {}
    for k, v in d.items():
        n = norm(k)
        n = (aliases or {}).get(n, n)
        if n in allowed:
            out[n] = v
        elif strict and not str(k).startswith("_"):
            near = difflib.get_close_matches(n, allowed, 1)
            errs.append(f"{where}: unknown field '{k}'" + (f", did you mean '{near[0]}'?" if near else
                        f". Known fields: {', '.join(sorted(allowed))}"))
    return out


def as_list(v):
    return [] if v is None else v if isinstance(v, list) else [v]


def as_bool(v, where):
    if isinstance(v, bool):
        return v
    if isinstance(v, str) and v.strip().lower() in ("true", "yes", "false", "no"):
        return v.strip().lower() in ("true", "yes")
    raise InputError(f"{where}: use true or false, got {json.dumps(v)}")


def as_minutes(v, where, least=0):
    try:
        n = int(v)
        if isinstance(v, bool) or n != float(v) or n < least or n > 24 * 60:
            raise ValueError
        return n
    except (TypeError, ValueError):
        raise InputError(f"{where}: use a whole number of minutes ({least} or more), got {json.dumps(v)}")


def parse_clock(s, where):
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?(?::\d{2}(?:\.\d+)?)?\s*([ap])?\.?(?:m\.?)?", str(s).strip().lower())
    if m:
        h, mi, ap = int(m[1]), int(m[2] or 0), m[3]
        if (ap and 1 <= h <= 12) or (not ap and h <= 24 and m[2]):
            if ap:
                h = h % 12 + (12 if ap == "p" else 0)
            if mi < 60 and h * 60 + mi <= 1440:
                return h * 60 + mi
    raise InputError(f"{where}: can't read the time '{s}'. Use 14:30 or 2:30 PM.")


def parse_date(s, where):
    if isinstance(s, dict):
        s = s.get("date") or s.get("dateTime")
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})(?:$|[T ])", str(s).strip())
    if m:
        try:
            return date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            pass
    raise InputError(f"{where}: can't read the date '{s}'. Use YYYY-MM-DD.")


def localize(d, minutes, z, where):
    """A wall-clock time in a zone, as UTC. A time skipped by a clock change is an error."""
    d, minutes = (d + DAY, 0) if minutes == 1440 else (d, minutes)
    wall = datetime.combine(d, time(minutes // 60, minutes % 60))
    out = wall.replace(tzinfo=z).astimezone(UTC)
    if out.astimezone(z).replace(tzinfo=None) != wall:
        raise InputError(f"{where}: {wall:%Y-%m-%d %H:%M} doesn't exist in {z} because the clocks go forward.")
    return out


def parse_dt(v, default_zone, where):
    if isinstance(v, dict):
        tz = v.get("timeZone") or v.get("time_zone") or v.get("zone")
        default_zone = zone(tz, where) if tz else default_zone
        v = v.get("dateTime") or v.get("date_time") or v.get("date")
    s = str(v or "").strip()
    d = parse_date(s, where)
    rest = s[10:].lstrip("T ").strip()
    if not rest:
        raise InputError(f"{where}: '{s}' has a date but no time.")
    m = re.search(r"\s*(Z|[+-]\d{2}:?\d{2})$", rest)
    if m:
        mins = parse_clock(rest[:m.start()], where)
        if m[1] == "Z":
            off = 0
        else:
            off = (int(m[1][1:3]) * 60 + int(m[1][-2:])) * (1 if m[1][0] == "+" else -1)
        return datetime.combine(d, time(0), UTC) + (mins - off) * MIN
    if default_zone is None:
        raise InputError(f"{where}: '{s}' doesn't say whose time zone it's in. Add \"zone\".")
    return localize(d, parse_clock(rest, where), default_zone, where)


def parse_hours(v, where):
    if isinstance(v, dict):
        v = [v.get("start"), v.get("end")]
    if isinstance(v, str):
        v = re.split(r"\s*(?:-|–|to)\s*", v)
    if not isinstance(v, list) or len(v) != 2:
        raise InputError(f"{where}: use [\"08:00\", \"17:00\"]")
    a, b = parse_clock(v[0], where), parse_clock(v[1], where)
    if a >= b:
        raise InputError(f"{where}: the end ({v[1]}) must be after the start ({v[0]})")
    return a, b


def parse_window(w, z, hours, where):
    """{start,end}, or {date, after, before}. An open side is filled with the person's own hours."""
    errs = []
    w = clean(w, {"start", "end", "date", "after", "before", "zone", "weekday", "thread", "people", "requester_named",
                  "by", "note"}, where, errs, {"from": "start", "to": "end", "time_zone": "zone", "day": "date"})
    if errs:
        raise InputError(errs)
    z = zone(w["zone"], where) if w.get("zone") else z
    if w.get("date"):
        if w.get("start") or w.get("end"):
            raise InputError(f"{where}: with 'date', use 'after' and 'before' as clock times, not 'start' and 'end'.")
        d = parse_date(w["date"], where)
        if z is None:
            raise InputError(f"{where}: add \"zone\" so it's clear whose time this is.")
        a = parse_clock(w["after"], where) if w.get("after") else hours[0]
        b = parse_clock(w["before"], where) if w.get("before") else hours[1]
        s, e = localize(d, a, z, where), localize(d, b, z, where)
        exact = False
    else:
        if not w.get("start"):
            raise InputError(f"{where}: needs a 'start', or a 'date'.")
        s = parse_dt(w["start"], z, where)
        e = parse_dt(w["end"], z, where) if w.get("end") else None
        exact = e is None
    if e is not None and e <= s:
        raise InputError(f"{where}: ends before it starts.")
    if w.get("weekday"):
        local = s.astimezone(z) if z else parse_date(w.get("date") or w["start"], where)
        if DAYS[local.weekday()] != weekday_name(w["weekday"], where):
            raise InputError(f"{where}: says {w['weekday']}, but that date is a {DAYS[local.weekday()]}. "
                             "Ask which one they meant.")
    return s, e, exact, w


def weekday_name(s, where):
    hits = [d for d in DAYS if len(str(s).strip()) >= 3 and d.lower().startswith(str(s).strip().lower()[:3])]
    if not hits:
        raise InputError(f"{where}: '{s}' isn't a weekday.")
    return hits[0]


# ---------------------------------------------------------------- holidays

def us_federal(year):
    def nth(month, weekday, n):
        d = date(year, month, 1)
        return d + timedelta(days=(weekday - d.weekday()) % 7 + 7 * (n - 1))
    memorial = date(year, 5, 31)
    memorial -= timedelta(days=memorial.weekday())
    out = {nth(1, 0, 3): "Martin Luther King Jr. Day", nth(2, 0, 3): "Presidents Day", memorial: "Memorial Day",
           nth(9, 0, 1): "Labor Day", nth(10, 0, 2): "Columbus Day", nth(11, 3, 4): "Thanksgiving"}
    for y in (year, year + 1):  # next New Year's Day can be observed on December 31
        for m, d, name in ((1, 1, "New Year's Day"), (6, 19, "Juneteenth"), (7, 4, "Independence Day"),
                           (11, 11, "Veterans Day"), (12, 25, "Christmas Day")):
            h = date(y, m, d)
            seen = h - DAY if h.weekday() == 5 else h + DAY if h.weekday() == 6 else h
            if seen.year == year:
                out[seen] = name + ("" if seen == h else " (observed)")
            if h.year == year and seen != h:
                out[h] = name
    return out


class Holidays:
    """'us_federal' (default), 'none', a list of dates, or {"base", "add", "remove"}."""

    def __init__(self, spec, where="holidays"):
        self.base, self.extra, self.removed = "none", {}, set()
        if isinstance(spec, str):
            spec = {"base": spec}
        if isinstance(spec, list):
            spec = {"base": "none", "add": spec}
        errs = []
        spec = clean(spec or {}, {"base", "add", "remove"}, where, errs)
        if errs:
            raise InputError(errs)
        self.base = str(spec.get("base", "us_federal"))
        if self.base not in ("us_federal", "none"):
            raise InputError(f"{where}: base must be 'us_federal' or 'none', or give a list of dates.")
        for h in as_list(spec.get("add")):
            named = isinstance(h, dict)
            self.extra[parse_date(h, where)] = (h.get("name") if named else None) or "Holiday"
        self.removed = {parse_date(h, where) for h in as_list(spec.get("remove"))}

    def name(self, d):
        if d in self.removed:
            return None
        return self.extra.get(d) or (us_federal(d.year).get(d) if self.base == "us_federal" else None)

    def business(self, d):
        return d.weekday() < 5 and not self.name(d)

    def between(self, a, b):
        out = []
        while a <= b:
            if a.weekday() < 5 and self.name(a):
                out.append(f"{a} {self.name(a)}")
            a += DAY
        return out


# ---------------------------------------------------------------- intervals

def merge(iv):
    out = []
    for s, e in sorted(iv):
        if e <= s:
            continue
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(e, out[-1][1]))
        else:
            out.append((s, e))
    return out


def intersect(a, b):
    out, a, b = [], merge(a), merge(b)
    i = j = 0
    while i < len(a) and j < len(b):
        s, e = max(a[i][0], b[j][0]), min(a[i][1], b[j][1])
        if s < e:
            out.append((s, e))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return out


def subtract(a, b):
    out = []
    b = merge(b)
    for s, e in merge(a):
        for bs, be in b:
            if be <= s or bs >= e:
                continue
            if bs > s:
                out.append((s, bs))
            s = max(s, be)
        if s < e:
            out.append((s, e))
    return out


def inside(s, e, iv):
    return any(a <= s and e <= b for a, b in iv)


def ceil_to(dt, minutes, z):
    """Round up to a clock mark such as :00 or :30 as read in zone z."""
    local = dt.astimezone(z)
    extra = (local.minute * 60 + local.second) % (minutes * 60)
    return dt + timedelta(seconds=(minutes * 60 - extra) % (minutes * 60)) - timedelta(microseconds=local.microsecond)


def floor_to(dt, minutes, z):
    up = ceil_to(dt, minutes, z)
    return up if up == dt else up - minutes * MIN


# ---------------------------------------------------------------- calendar events

TRAVEL = re.compile(r"\b(flights?|fly(ing)?|travel(l?ing)?|trip|drive|driving|train to|en route|airport|layover)\b", re.I)
AWAY = re.compile(r"\b(conference|summit|expo|convention|vacation|holiday|pto|ooo|out of (the )?office|out of town|"
                  r"annual leave|on leave|day off|offsite|off-site|retreat|sick)\b", re.I)
HARMLESS = re.compile(r"\b(birthdays?|bday|b-day|anniversary|reminders?|remember to|payday|due|deadline)\b", re.I)
HOLD = re.compile(r"^\W*holds?\b|\[hold\]|\bhold for\b", re.I)
ONLINE = re.compile(r"teams|zoom|meet\.google|google meet|webex|https?:|online|virtual|phone|call|dial|remote|\btbd\b", re.I)

EVENT_ALIASES = {"subject": "title", "summary": "title", "name": "title", "is_all_day": "all_day", "allday": "all_day",
                 "showas": "show_as", "status": "show_as", "free_busy_status": "show_as", "busy_status": "show_as",
                 "is_cancelled": "cancelled", "canceled": "cancelled", "is_canceled": "cancelled",
                 "response_status": "response", "my_response": "response", "type": "event_type", "from": "start",
                 "to": "end", "time_zone": "zone", "last_day": "last_day"}
EVENT_KEYS = {"title", "start", "end", "all_day", "last_day", "show_as", "kind", "response", "cancelled", "location",
              "in_person", "travel_before", "travel_after", "zone", "thread", "event_type", "recurrence", "transparency",
              "availability", "attendees"}
KINDS = {"meeting", "tentative", "hold", "travel", "away", "ignore"}


def from_google(e):
    """Google says free or busy, and the user's own reply, in different fields from Outlook. Put both in ours."""
    free = norm(e.get("transparency") or e.get("availability") or "").replace("availability_", "")
    if free in ("transparent", "free"):
        if norm(e.get("show_as") or "") not in ("cancelled", "canceled"):
            e["show_as"] = "free"   # wins over "confirmed", which only says the event exists
    elif norm(e.get("show_as") or "") == "confirmed":
        e["show_as"] = "busy"
    if e.get("response") is None and isinstance(e.get("attendees"), list):
        mine = [a for a in e["attendees"] if isinstance(a, dict) and a.get("self") is True]
        if mine:
            e["response"] = mine[0].get("responseStatus") or mine[0].get("response_status")
    kind = norm(e.get("event_type") or "")
    if kind == "out_of_office" and norm(e.get("show_as") or "") not in ("cancelled", "canceled"):
        e["show_as"] = "oof"
    elif kind in ("working_location", "birthday") and not e.get("kind"):
        e["kind"] = "ignore"
    return e


class Event:
    def __init__(self, raw, z, where, notes):
        e = from_google(clean(raw, EVENT_KEYS, where, [], EVENT_ALIASES, strict=False))
        self.title = str(e.get("title") or "(no title)")
        where = f"{where} '{self.title}'"
        self.thread = e.get("thread")
        self.guess = None
        z = zone(e["zone"], where) if e.get("zone") else z
        if e.get("start") is None:
            raise InputError(f"{where}: has no start.")
        if norm(e.get("event_type") or "") == "series_master":
            raise InputError(f"{where}: is a repeating series, not a date. Load each occurrence in the range.")
        if e.get("recurrence") and norm(e.get("event_type") or "") not in ("occurrence", "exception"):
            notes.append(f"{where}: repeats. Only the date given here was counted, so list every occurrence.")
        self.kind = norm(e.get("kind") or "")
        if self.kind and self.kind not in KINDS:
            raise InputError(f"{where}: kind must be one of {', '.join(sorted(KINDS))}.")

        start_s = e["start"].get("dateTime", e["start"].get("date", "")) if isinstance(e["start"], dict) else str(e["start"])
        end_s = e.get("end")
        after_last = isinstance(end_s, dict) and bool(end_s.get("date")) and not end_s.get("dateTime")  # Google's way
        end_s = end_s.get("dateTime", end_s.get("date", "")) if isinstance(end_s, dict) else str(end_s or "")
        date_only = len(start_s.strip()) == 10
        self.all_day = as_bool(e["all_day"], where) if e.get("all_day") is not None else date_only
        if self.all_day:
            # Calendars keep all-day events as dates, so read the date as written and ignore any zone.
            first = parse_date(start_s, where)
            if e.get("last_day"):
                last = parse_date(e["last_day"], where)
            elif end_s:
                last = parse_date(end_s, where)
                if (after_last or len(end_s.strip()) > 10) and last > first:
                    last -= DAY  # the end is the day after; a bare date is taken as the last day
            else:
                last = first
            if last < first:
                raise InputError(f"{where}: ends before it starts.")
            self.first, self.last = first, last
            self.start, self.end = localize(first, 0, z, where), localize(last + DAY, 0, z, where)
        else:
            if e.get("end") is None:
                raise InputError(f"{where}: has no end.")
            self.start, self.end = parse_dt(e["start"], z, where), parse_dt(e["end"], z, where)
            if self.end < self.start:
                raise InputError(f"{where}: ends before it starts.")
            a, b = self.start.astimezone(z), self.end.astimezone(z)
            if e.get("all_day") is None and b > a and a.time() == b.time() == time(0):
                self.all_day, self.first, self.last = True, a.date(), b.date() - DAY

        self.classify(e, where)
        self.travel_before = self.travel_after = 0
        if not self.all_day and self.blocks:
            self.add_travel(e, where, notes)

    def classify(self, e, where):
        resp = e.get("response")
        resp = norm(resp.get("response", "") if isinstance(resp, dict) else resp or "")
        show = norm(e.get("show_as") or "")
        off = self.kind == "ignore" or show in ("cancelled", "canceled") or resp in ("declined", "no")
        off = off or (e.get("cancelled") is not None and as_bool(e["cancelled"], where))
        self.blocks, self.unclear, self.why = not off, False, "ignored" if off else ""
        if off:
            return
        travel, away, harmless = (bool(r.search(self.title)) for r in (TRAVEL, AWAY, HARMLESS))
        if not self.kind and HOLD.search(self.title):
            self.kind = "hold"
        if self.kind:
            self.why = f"marked {self.kind}"
        elif self.all_day:
            if show in ("oof", "out_of_office") or ((travel or away) and not harmless):
                self.kind, self.why = "travel" if travel else "away", "all-day travel, conference, vacation or out of office"
            elif travel or away:
                self.kind, self.why, self.unclear = "away", "could be a trip or only a reminder", True
            elif harmless:
                self.blocks, self.why = False, "a birthday or reminder"
            elif show in ("free", "working_elsewhere", ""):
                self.blocks, self.unclear, self.why = False, True, "all day, shown as free, meaning unclear"
            else:
                self.kind = "tentative" if show == "tentative" else "meeting"
                self.unclear, self.why = True, f"all day, shown as {show}"
        elif travel:
            self.kind = "travel"       # blocks even when an imported flight is shown as free
        elif show == "free":
            self.blocks, self.why = False, "shown as free"
        elif show in ("oof", "out_of_office"):
            self.kind = "away"
        elif show == "tentative" or resp in ("tentative", "tentatively_accepted", "not_responded", "needs_action", "maybe"):
            self.kind = "tentative"
        else:
            self.kind = "meeting"      # busy, blank or anything unrecognized blocks

    def add_travel(self, e, where, notes):
        before, after = e.get("travel_before"), e.get("travel_after")
        place = str(e["location"].get("displayName", "") if isinstance(e.get("location"), dict) else e.get("location") or "")
        if e.get("in_person") is not None:
            there = as_bool(e["in_person"], where)
        else:
            there = bool(place.strip()) and not ONLINE.search(place) and self.kind != "travel"
        flight = self.kind == "travel" and re.search(r"\bflights?\b|\bfly|airport", self.title, re.I)
        if (there or flight) and (before is None or after is None):
            self.guess = f"{self.title}: assumed {DEFAULTS['travel_minutes']} minutes of travel each way, which is a guess"
        default = DEFAULTS["travel_minutes"] if there or flight else 0
        self.travel_before = default if before is None else as_minutes(before, where)
        self.travel_after = default if after is None else as_minutes(after, where)

    def describe(self, z, person=None):
        if self.all_day:
            when = str(self.first) if self.first == self.last else f"{self.first} to {self.last}"
        else:
            when = say_range(self.start, self.end, z) + " " + zone_label(z)
        return {"what": self.title, "kind": self.kind or "none", "when": when, **({"calendar_of": person} if person else {})}


# ---------------------------------------------------------------- people

PERSON_KEYS = {"name", "zone", "zone_label", "hours", "required", "calendars", "free", "cannot", "away", "holidays", "replied"}


class Person:
    def __init__(self, raw, is_guest, i, host_zone, req, errs, notes):
        side = "guests" if is_guest else "people"
        self.is_guest, where = is_guest, f"{side}[{i}]"
        p = clean(raw, PERSON_KEYS, where, errs, {"time_zone": "zone", "timezone": "zone"})
        self.name = str(p.get("name") or ("Guest" if is_guest else "Host") + f" {i + 1}")
        where = self.name
        self.events, self.missing, self.cover = [], [], None
        self.free, self.cannot, self.away = None, [], []
        self.label = p.get("zone_label")

        def attempt(fn, fallback=None):
            try:
                return fn()
            except InputError as x:
                errs.extend(x.errors)
                return fallback
        self.required = attempt(lambda: as_bool(p.get("required", True), f"{where}: required"), True)
        self.replied = attempt(lambda: as_bool(p.get("replied", True), f"{where}: replied"), True)
        z = p.get("zone")
        self.zone = host_zone if not z and not is_guest else attempt(lambda: zone(z, where), host_zone)
        if is_guest and str(z).strip().lower() == "gmt":
            notes.append(f"{where}: GMT was read as UTC all year. If they're in the UK use Europe/London.")
        self.hours = attempt(lambda: parse_hours(p.get("hours") or req["hours"], f"{where}: hours"), (480, 1020))
        self.holidays = req["_holidays"]
        if p.get("holidays") is not None:
            self.holidays = attempt(lambda: Holidays(p["holidays"], f"{where}: holidays"), self.holidays)

        for j, a in enumerate(as_list(p.get("away"))):
            attempt(lambda: self.away.append(self.parse_away(a, f"{where}: away[{j}]")))
        if p.get("free") is not None:
            self.free = []
            for j, w in enumerate(as_list(p["free"])):
                attempt(lambda: self.free.append(self.open_window(w, f"{where}: free[{j}]", req)))
        for j, w in enumerate(as_list(p.get("cannot"))):
            attempt(lambda: self.cannot.append(self.open_window(w, f"{where}: cannot[{j}]", req)))

        cals = as_list(p.get("calendars"))
        for j, c in enumerate(cals):
            self.add_calendar(c, f"{where}: calendars[{j}]", errs, notes, attempt)
        if not is_guest and not cals and self.free is None:
            self.missing.append("no calendar given")

    def open_window(self, w, where, req):
        s, e, _, _ = parse_window(w, self.zone, self.hours, where)
        return (s, e or s + req["length_minutes"] * MIN)

    def parse_away(self, a, where):
        errs = []
        a = clean(a, {"from", "to", "zone", "place"}, where, errs, {"start": "from", "end": "to"})
        if errs:
            raise InputError(errs)
        z = zone(a.get("zone"), where)

        def edge(v, last):
            if len(str(v).strip()) == 10:
                return localize(parse_date(v, where) + (DAY if last else 0 * DAY), 0, z, where)
            return parse_dt(v, z, where)
        s, e = edge(a.get("from"), False), edge(a.get("to") or a.get("from"), True)
        if e <= s:
            raise InputError(f"{where}: ends before it starts.")
        return s, e, z

    def add_calendar(self, raw, where, errs, notes, attempt):
        n0 = len(errs)
        c = clean(raw, {"name", "loaded", "covers", "events", "zone", "truncated"}, where, errs)
        name = str(c.get("name") or where.split(": ")[-1])
        if len(errs) > n0:
            return
        if "loaded" not in c:
            errs.append(f"{where} '{name}': say \"loaded\": true or false. An unloaded calendar must never look free.")
            return
        if not attempt(lambda: as_bool(c["loaded"], where), False):
            self.missing.append(name)
            return
        if c.get("truncated"):
            self.missing.append(name + " (only partly loaded)")
            return
        cov = c.get("covers")
        cov = [cov.get("from") or cov.get("start"), cov.get("to") or cov.get("end")] if isinstance(cov, dict) else cov
        if not isinstance(cov, list) or len(cov) != 2:
            errs.append(f"{where} '{name}': add \"covers\": [first date, last date] you loaded. "
                        "Days outside it are unknown, not free.")
            return
        z = attempt(lambda: zone(c["zone"], where), self.zone) if c.get("zone") else self.zone
        got = attempt(lambda: (localize(parse_date(cov[0], where), 0, self.zone, where),
                               localize(parse_date(cov[1], where) + DAY, 0, self.zone, where)))
        if got is None:
            return
        if got[1] <= got[0]:
            errs.append(f"{where} '{name}': 'covers' ends before it starts.")
            return
        self.cover = got if self.cover is None else (max(got[0], self.cover[0]), min(got[1], self.cover[1]))
        if not isinstance(c.get("events"), list):
            errs.append(f"{where} '{name}': add \"events\": [...]. Use [] only if you looked and it was empty.")
            return
        events = c["events"]
        if not events and (got[1] - got[0]).days >= 5:
            notes.append(f"{self.name}: calendar '{name}' has no events at all in {cov[0]} to {cov[1]}. "
                         "Confirm it really loaded.")
        if len(events) in (10, 20, 25, 50, 100, 200, 250, 500):
            notes.append(f"{self.name}: calendar '{name}' returned exactly {len(events)} events, "
                         "which may be a page limit. Check for more.")
        for k, e in enumerate(events):
            ev = attempt(lambda: Event(e, z, f"{self.name}: {name}, event {k + 1}", notes))
            if ev:
                self.events.append(ev)

    @property
    def partly_known(self):
        """Some of their calendars loaded, or they gave their times. Times found this way still need confirming."""
        return self.free is not None or self.cover is not None

    @property
    def unknown(self):
        """A calendar is missing and the person hasn't given their times instead."""
        return bool(self.missing) and self.free is None

    def segments(self, lo, hi):
        """(start, end, zone) pieces: where the person is, and so whose clock their hours follow."""
        out = [(max(s, lo), min(e, hi), z) for s, e, z in self.away if s < hi and e > lo]
        out += [(s, e, self.zone) for s, e in subtract([(lo, hi)], [(s, e) for s, e, _ in out])]
        return sorted(out, key=lambda x: x[0])

    def working(self, lo, hi):
        out = []
        for s, e, z in self.segments(lo, hi):
            d, last = s.astimezone(z).date(), e.astimezone(z).date()
            while d <= last:
                if self.holidays.business(d):
                    a, b = localize(d, self.hours[0], z, "hours"), localize(d, self.hours[1], z, "hours")
                    out.append((max(a, s), min(b, e)))
                d += DAY
        return merge(out)

    def zone_at(self, t):
        return next((z for s, e, z in self.away if s <= t < e), self.zone)

    def blockers(self, req):
        """[(start, end, gap before it, gap after it, travel before, travel after, event)]"""
        out = []
        for ev in self.events:
            if not ev.blocks or ev.start == ev.end or (req["this_thread"] and ev.thread == req["this_thread"]):
                continue
            if ev.all_day:
                out.append((ev.start, ev.end, 0, 0, 0, 0, ev))
            else:
                tb, ta = max(ev.travel_before, req["_trip"]), max(ev.travel_after, req["_trip"])
                out.append((ev.start, ev.end, tb + req["buffer_minutes"],
                            ta + max(req["buffer_minutes"], req["clear_before_minutes"]), tb, ta, ev))
        return out

    def base(self, lo, hi):
        """Time the person could work, before their events are taken out."""
        iv = self.working(lo, hi) if self.free is None else intersect(self.free, [(lo, hi)])
        if self.cover:
            iv = intersect(iv, [self.cover])
        return subtract(iv, self.cannot)

    def open(self, lo, hi, req):
        return subtract(self.base(lo, hi), [(s - gb * MIN, e + ga * MIN) for s, e, gb, ga, _, _, _ in self.blockers(req)])

    def meetings(self):
        """Overlapping events count once (the same meeting is often on two calendars). Back-to-back ones stay apart."""
        out = []
        for s, e in sorted((ev.start, ev.end) for ev in self.events if ev.blocks and not ev.all_day
                           and ev.end > ev.start and ev.kind in ("meeting", "tentative")):
            if out and s < out[-1][1]:
                out[-1] = (out[-1][0], max(e, out[-1][1]))
            else:
                out.append((s, e))
        return out


# ---------------------------------------------------------------- the request

REQ_KEYS = {"now", "host_zone", "host_zone_label", "this_thread", "label", "length_minutes", "mode", "people", "guests",
            "other_offers", "named_times", "proposed", "proposed_zone", "proposed_by", "offered", "not_before", "not_after",
            "weekdays", "between", "in_person", "travel_minutes", "clear_before_minutes", "hours", "buffer_minutes",
            "count", "holidays", "days_ahead", "max_days_ahead"}
REQ_ALIASES = {"duration_minutes": "length_minutes", "length": "length_minutes", "duration": "length_minutes",
               "zone": "host_zone", "thread": "this_thread", "buffer": "buffer_minutes", "replies": "guests",
               "hosts": "people"}


def parse_now(raw, z):
    return parse_dt(raw, z, "now") if raw else datetime.now(UTC).replace(second=0, microsecond=0)


def build(raw):
    errs, notes = [], []
    given = clean(raw, REQ_KEYS, "input", errs, REQ_ALIASES)
    req = {**DEFAULTS, "this_thread": None, "label": None, **{k: v for k, v in given.items() if v is not None}}
    if not req.get("host_zone"):
        raise InputError(errs + ["input: add \"host_zone\", the zone shown in brackets, such as America/Chicago."])
    hz = req["_zone"] = zone(req["host_zone"], "host_zone")

    def attempt(fn, fallback=None):
        try:
            return fn()
        except InputError as x:
            errs.extend(x.errors)
            return fallback
    req["_now"] = attempt(lambda: parse_now(req.get("now"), hz), datetime.now(UTC))
    req["_holidays"] = attempt(lambda: Holidays(req["holidays"]), Holidays("none"))
    for k, least in (("length_minutes", 5), ("buffer_minutes", 0), ("travel_minutes", 0), ("clear_before_minutes", 0),
                     ("days_ahead", 1), ("max_days_ahead", 1), ("count", 1)):
        req[k] = attempt(lambda: as_minutes(req[k], k, least), DEFAULTS[k])
    req["max_days_ahead"] = max(req["max_days_ahead"], req["days_ahead"])
    if req["mode"] not in ("times", "windows"):
        errs.append("mode: use 'times' or 'windows'.")
    in_person = attempt(lambda: as_bool(req.get("in_person", False), "in_person"), False)
    req["_trip"] = req["travel_minutes"] if in_person else 0
    if in_person and "travel_minutes" not in given:
        notes.append(f"This meeting is in person, so {req['_trip']} minutes of travel each way was assumed. That's a guess.")
    if req.get("between"):
        req["between"] = attempt(lambda: parse_hours(req["between"], "between"))
    if req.get("weekdays"):
        req["weekdays"] = attempt(lambda: [weekday_name(w, "weekdays") for w in as_list(req["weekdays"])])

    people = [Person(p, False, i, hz, req, errs, notes) for i, p in enumerate(as_list(req.get("people")))]
    guests = [Person(p, True, i, hz, req, errs, notes) for i, p in enumerate(as_list(req.get("guests")))]
    req["_people"], req["_guests"], req["_all"] = people, guests, people + guests
    if people and not any(p.required for p in people):
        errs.append("people: at least one person on the host side must be required.")
    req["_required"] = [p for p in people + guests if p.required]
    req["_other"] = []
    for i, o in enumerate(as_list(req.get("other_offers"))):
        got = attempt(lambda: parse_window(o, hz, (480, 1020), f"other_offers[{i}]"))
        if got and not (req["this_thread"] and got[3].get("thread") == req["this_thread"]):
            s, e = got[0], got[1]
            if e is None:
                errs.append(f"other_offers[{i}]: add an 'end'.")
                continue
            req["_other"].append((s, e, got[3].get("thread") or "another open thread"))
    for g in guests:
        us = getattr(g.zone, "key", "").startswith(("US/",)) or g.zone in map(ZoneInfo, list(GENERIC)[:7])
        if g.required and not us and g.holidays is req["_holidays"] and g.zone != hz:
            notes.append(f"{g.name}: public holidays where they are aren't known. Only the list below was applied.")
    req["_notes"] = notes
    if errs:
        raise InputError(errs)
    return req


def floor_time(req):
    """Midnight, host time, starting the next business day."""
    d = req["_now"].astimezone(req["_zone"]).date() + DAY
    while not req["_holidays"].business(d):
        d += DAY
    return localize(d, 0, req["_zone"], "next business day")


def search_range(req):
    hz, lo = req["_zone"], floor_time(req)
    today = req["_now"].astimezone(hz).date()
    first = localize(today + (req["days_ahead"] + 1) * DAY, 0, hz, "range")
    last = localize(today + (req["max_days_ahead"] + 1) * DAY, 0, hz, "range")
    if req.get("not_before"):
        lo = max(lo, localize(parse_date(req["not_before"], "not_before"), 0, hz, "not_before"))
        first = max(first, min(last, lo + 7 * DAY))
    if req.get("not_after"):
        first = last = localize(parse_date(req["not_after"], "not_after") + DAY, 0, hz, "not_after")
    return lo, first, max(first, last)


def limits(iv, req):
    """One-off limits: certain weekdays, or a part of the day, in host time."""
    if not (req.get("weekdays") or req.get("between")) or not iv:
        return iv
    hz, ok = req["_zone"], []
    d, last = iv[0][0].astimezone(hz).date(), iv[-1][1].astimezone(hz).date()
    a, b = req.get("between") or (0, 1440)
    while d <= last:
        if not req.get("weekdays") or DAYS[d.weekday()] in req["weekdays"]:
            ok.append((localize(d, a, hz, "between"), localize(d, b, hz, "between")))
        d += DAY
    return intersect(iv, ok)


def common_open(req, lo, hi, people=None):
    iv = [(lo, hi)]
    for p in people if people is not None else req["_required"]:
        if not (p.is_guest and not p.replied):
            iv = intersect(iv, p.open(lo, hi, req))
    gap, after = (req["buffer_minutes"] + req["_trip"]) * MIN, max(req["buffer_minutes"], req["clear_before_minutes"])
    iv = subtract(iv, [(s - gap, e + (after + req["_trip"]) * MIN) for s, e, _ in req["_other"]])
    return limits(iv, req)


# ---------------------------------------------------------------- saying times

def clock(dt, z):
    t = dt.astimezone(z)
    return f"{t.hour % 12 or 12}:{t.minute:02d}", "AM" if t.hour < 12 else "PM"


def say_day(dt, z):
    t = dt.astimezone(z)
    return f"{DAYS[t.weekday()]}, {MONTHS[t.month - 1]} {t.day}"


def say_clock(s, e, z):
    a, ap = clock(s, z)
    if e is None:
        return f"{a} {ap}"
    b, bp = clock(e, z)
    return f"{a} to {b} {bp}" if ap == bp and s.astimezone(z).date() == e.astimezone(z).date() else f"{a} {ap} to {b} {bp}"


def say_range(s, e, z):
    return f"{say_day(s, z)}, {say_clock(s, e, z)}"


def say(s, e, guest_zones, host_zone, host_label=None):
    """Guest zone first, host zone in brackets. guest_zones is [(zone, label or None)]."""
    hl, seen, groups = zone_label(host_zone, host_label), [], []
    for z, lab in guest_zones:
        lab = zone_label(z, lab)
        if lab not in seen:
            seen.append(lab)
            groups.append((z, lab))
    same = [g for g in groups if g[1] == hl or g[0] == host_zone]
    others = [g for g in groups if g not in same]
    if not others:
        return f"{say_range(s, e, host_zone)} {hl}"
    lead = others[0][0]
    parts, day = [], say_day(s, lead)
    for z, lab in others:
        parts.append(("" if say_day(s, z) == day else say_day(s, z) + ", ") + f"{say_clock(s, e, z)} {lab}")
    host = ("" if say_day(s, host_zone) == day else say_day(s, host_zone) + ", ") + f"{say_clock(s, e, host_zone)} {hl}"
    return f"{day}, {' / '.join(parts)} ({host})"


def iso(dt, z):
    return dt.astimezone(z).isoformat(timespec="minutes")


def req_say(req, s, e):
    return say(s, e, [(g.zone, g.label) for g in req["_guests"]], req["_zone"], req.get("host_zone_label"))


# ---------------------------------------------------------------- checking one time

SOFT = {"hours", "not_a_business_day", "too_soon", "tight"}


def check_time(req, s, e, proposer=None):
    """Every reason a time doesn't work, for the requester's eyes."""
    hz, out = req["_zone"], []

    def add(kind, detail, **more):
        out.append({"type": kind, "detail": detail, **more})
    if s <= req["_now"]:
        add("past", "This time has already passed.")
    elif s < floor_time(req):
        add("too_soon", f"Sooner than the next business day ({say_day(floor_time(req), hz)}).")
    for p in req["_required"]:
        if p.is_guest and not p.replied:
            continue
        if p.unknown:
            add("unknown", f"{p.name}: calendar not loaded ({', '.join(p.missing)}), so this can't be called free.")
        elif p.cover and not (p.cover[0] <= s and e <= p.cover[1]):
            add("unknown", f"{p.name}: calendar wasn't loaded for this date.")
        if any(a < e and s < b for a, b in p.cannot) or (p.free is not None and not inside(s, e, merge(p.free))):
            add("not_free", f"{p.name} didn't list this time as free.")
        if p.free is None and p.name != proposer:
            z = p.zone_at(s)
            d = s.astimezone(z).date()
            if not p.holidays.business(d):
                add("not_a_business_day", f"{p.name}: {say_day(s, z)} is " + (p.holidays.name(d) or "a weekend") + ".")
            elif not inside(s, e, p.working(s - DAY, e + DAY)):
                add("hours", f"{p.name}: {say_clock(s, e, z)} {zone_label(z)} is outside their hours.")
        for bs, be, gb, ga, tb, ta, ev in p.blockers(req):
            if s < be + ga * MIN and e > bs - gb * MIN:
                info = ev.describe(hz, p.name)
                if s < be and e > bs:
                    add("clash", f"{p.name}: {info['what']} ({ev.kind})", event=info)
                elif s < be + ta * MIN and e > bs - tb * MIN:
                    add("travel", f"{p.name}: runs into travel around {info['what']}", event=info)
                else:
                    add("tight", f"{p.name}: too little time clear next to {info['what']}", event=info)
    for os, oe, who in req["_other"]:
        if s < oe and e > os:
            add("offered_elsewhere", f"Already offered on another open thread: {who}.")
        elif s < oe + req["buffer_minutes"] * MIN and e > os - req["buffer_minutes"] * MIN:
            add("tight", f"Too close to a time offered on another open thread: {who}.")
    if limits([(s, e)], req) != [(s, e)]:
        add("not_free", "Outside the days or part of the day asked for.")
    return out


def verdict(problems, named):
    kinds = {p["type"] for p in problems}
    if "past" in kinds:
        return "no"
    if not kinds:
        return "works"
    if named:
        return "works_but_tell_requester"
    if kinds - SOFT - {"unknown"}:
        return "no"            # a clash on a calendar that did load is a clash, whatever the missing one says
    if "unknown" in kinds:
        return "unknown"
    return "ask_requester"


def run_length(req, s, e):
    """How many meetings in a row this would make, for whoever on the host side has it worst."""
    worst = 1
    for p in req["_people"]:
        if not p.required:
            continue
        m, n = p.meetings(), 1
        a, b = s, e
        for x, y in reversed([i for i in m if i[1] <= s]):
            if a - y >= IN_A_ROW_GAP * MIN:
                break
            a, n = x, n + 1
        for x, y in [i for i in m if i[0] >= e]:
            if x - b >= IN_A_ROW_GAP * MIN:
                break
            b, n = y, n + 1
        worst = max(worst, n)
    return worst


def day_load(req, d):
    """Meeting minutes on that host-zone day for the busiest required host."""
    a, b = localize(d, 0, req["_zone"], "day"), localize(d + DAY, 0, req["_zone"], "day")
    return max([sum((y - x) // MIN for x, y in intersect(p.meetings(), [(a, b)]))
                for p in req["_people"] if p.required] or [0])


def unclear_days(req):
    return {d for p in req["_people"] if p.required for ev in p.events if ev.all_day and ev.unclear and not ev.blocks
            for d in (ev.first + i * DAY for i in range((ev.last - ev.first).days + 1))}


def optional_clashes(req, s, e):
    out = []
    for p in req["_all"]:
        if p.required:
            continue
        if p.unknown and not p.is_guest:
            out.append(f"{p.name} (optional): calendar not loaded, so not known")
        for bs, be, _, _, _, _, ev in p.blockers(req):
            if s < be and e > bs:
                out.append(f"{p.name} (optional) has {ev.title}")
    return out


# ---------------------------------------------------------------- slots

def candidates(req, iv, lo):
    hz, length, out = req["_zone"], req["length_minutes"] * MIN, []
    unclear = unclear_days(req)
    loads = {}
    for a, b in iv:
        s = ceil_to(a, 15, hz)
        while s + length <= b:
            local = s.astimezone(hz)
            d = local.date()
            if d not in loads:
                loads[d] = day_load(req, d)
            run = run_length(req, s, s + length)
            later = sum(req["_holidays"].business(lo.astimezone(hz).date() + i * DAY)
                        for i in range((d - lo.astimezone(hz).date()).days))
            cost = (100 if run >= 3 else 0) + (50 if d in unclear else 0) + loads[d] / 20 + later
            # Tie-breakers only: on the half hour, away from the edge of anyone's day, not over the host's lunch.
            cost += (6 if local.minute % 30 else 0) + (3 if at_edge(req, s, s + length) else 0) + (2 if local.hour == 12 else 0)
            out.append({"s": s, "e": s + length, "day": d, "am": local.hour < 12, "clock": local.hour, "run": run, "load": loads[d],
                        "unclear": d in unclear, "cost": cost})
            s += 15 * MIN
    return out


def at_edge(req, s, e):
    """Within an hour of the start, or half an hour of the end, of a required person's working day."""
    for p in req["_required"]:
        a, b = s.astimezone(p.zone_at(s)), e.astimezone(p.zone_at(s))
        if p.free is None and (a.hour * 60 + a.minute < p.hours[0] + 60 or b.hour * 60 + b.minute > p.hours[1] - 30):
            return True
    return False


def pick(cands, count, chosen=()):
    """Cheapest first, then other days and other parts of the day. Won't pad a list of two with a poor third."""
    chosen = list(chosen)
    while len(chosen) < count:
        used = {c["day"] for c in chosen}
        pool = [c for c in cands if all(c["s"] >= x["e"] + 30 * MIN or c["e"] + 30 * MIN <= x["s"] for x in chosen)]
        if len(used) == 1:
            pool = [c for c in pool if c["day"] not in used] or pool
        if len(chosen) >= 2 and len(used) >= 2:
            pool = [c for c in pool if c["cost"] < 50]
        if not pool:
            break
        chosen.append(min(pool, key=lambda c: (c["cost"] + (40 if c["day"] in used else 0)
                                               + sum(3 * (c["am"] == x["am"]) + 2 * (c["clock"] == x["clock"]) for x in chosen),
                                               c["s"])))
    return sorted(chosen, key=lambda c: c["s"])


def hours_text(minutes):
    return "no meetings" if not minutes else f"{minutes // 60} h {minutes % 60:02d} min of meetings"


def make_hold(req, s, e):
    hz = req["_zone"]
    exp = hold_expiry(req["_now"], hz, req["_holidays"], HOLD_DAYS, s)
    who = req["label"] or ", ".join(g.name for g in req["_guests"]) or req["this_thread"] or "meeting"
    t = exp.astimezone(hz)
    return {"title": f"HOLD: {who} (expires {DAYS[t.weekday()][:3]} {MONTHS[t.month - 1][:3]} {t.day}, "
                     f"{say_clock(exp, None, hz)} {zone_label(hz, req.get('host_zone_label'))})",
            "start": iso(s, hz), "end": iso(e, hz), "expires": iso(exp, hz)}


def host_elsewhere(req, s, e):
    out = []
    for p in req["_people"]:
        z = p.zone_at(s)
        if z != req["_zone"] and p.required:
            out.append(f"{p.name}: that's {say_range(s, e, z)} {zone_label(z)}, where they'll be")
    return out


def exceptions(req, lo):
    """No shared working hours. The smallest bends that would open a time, each needing the requester's yes."""
    length, best = req["length_minutes"] * MIN, {}
    ppl = [p for p in req["_required"] if p.free is None]
    s = ceil_to(lo, 30, req["_zone"])
    for _ in range(48 * 7):
        devs = []
        for p in ppl:
            z = p.zone_at(s)
            a, b = s.astimezone(z), (s + length).astimezone(z)
            if not p.holidays.business(a.date()) or a.date() != (b - MIN).date():
                devs = None
                break
            m = a.hour * 60 + a.minute
            devs.append((p.is_guest, max(p.hours[0] - m, m + req["length_minutes"] - p.hours[1], 0)))
        if devs:
            host, guest = max([d for g, d in devs if not g] or [0]), max([d for g, d in devs if g] or [0])
            for name, ok, cost in (("host_bends", guest == 0, host), ("guest_bends", host == 0, guest),
                                   ("both_bend", True, max(host, guest) + (host + guest) / 1000)):
                if ok and (name not in best or cost < best[name][0]):
                    best[name] = (cost, s, host, guest)
        s += 30 * MIN
    out, seen = [], set()
    for name in ("both_bend", "host_bends", "guest_bends"):
        if name in best and best[name][1] not in seen:
            _, t, host, guest = best[name]
            seen.add(t)
            out.append({"option": name, "example_clock_time": req_say(req, t, t + length),
                        "host_minutes_outside_hours": host, "guest_minutes_outside_hours": guest})
    return out


def near_misses(req, lo, hi):
    """Times blocked by exactly one of a host's own meetings. For the requester only, never for guests."""
    hz, out = req["_zone"], []
    iv = [(lo, hi)]
    for p in req["_required"]:
        iv = intersect(iv, p.base(lo, hi))
    for a, b in limits(iv, req):
        s = ceil_to(a, 30, hz)
        while s + req["length_minutes"] * MIN <= b:
            probs = check_time(req, s, s + req["length_minutes"] * MIN)
            if len(probs) == 1 and probs[0]["type"] in ("clash", "tight", "travel") and "event" in probs[0]:
                ev = probs[0]["event"]
                if ev["kind"] in ("meeting", "tentative") and not any(o["blocked_by"] == ev for o in out):
                    out.append({"time": say_range(s, s + req["length_minutes"] * MIN, hz) + " " + zone_label(hz),
                                "blocked_by": ev, "problem": probs[0]["type"]})
            s += 30 * MIN
    out.sort(key=lambda o: ({"tight": 0, "clash": 1, "travel": 2}[o["problem"]], o["blocked_by"]["kind"] != "tentative"))
    return out[:4]


def missing_calendars(req):
    return [{"person": p.name, "required": p.required, "calendars": p.missing,
             "using": "the free times they gave" if p.free is not None else "nothing, so no time can be offered for them"}
            for p in req["_people"] if p.missing]


def private_base(req, lo, hi):
    hz = req["_zone"]
    guesses, all_day, questions = [], [], []
    for p in req["_people"]:
        for ev in p.events:
            if ev.end <= lo or ev.start >= hi:
                continue
            if ev.guess and ev.blocks:
                guesses.append(ev.guess)
            if ev.all_day:
                all_day.append({**ev.describe(hz, p.name), "blocks_the_day": ev.blocks, "because": ev.why})
                if ev.unclear:
                    questions.append(f"{p.name}: does '{ev.title}' ({ev.first}) take the day? It was treated as "
                                     + ("busy." if ev.blocks else "free, and that day was ranked last."))
            elif ev.blocks and ev.kind == "travel" and not p.away:
                questions.append(f"{p.name}: '{ev.title}' is travel. If they'll be in another zone after it, add 'away'.")
    return {"questions": questions, "all_day_events": all_day, "guesses": guesses, "notes": req["_notes"],
            "calendars_missing": missing_calendars(req),
            "holidays_skipped": {"list_used": req["_holidays"].base + (" plus custom" if req["_holidays"].extra else ""),
                                 "in_range": req["_holidays"].between(lo.astimezone(hz).date(),
                                                                      (hi - MIN).astimezone(hz).date())}}


def coverage_gap(req, lo, hi):
    """Dates that were searched but not loaded, so they couldn't be offered."""
    out = []
    for p in req["_people"]:
        if p.required and p.cover:
            if p.cover[1] < hi:
                out.append({"person": p.name, "load_from": str(p.cover[1].astimezone(p.zone).date()),
                            "load_through": str((hi - MIN).astimezone(p.zone).date())})
            if p.cover[0] > lo:
                out.append({"person": p.name, "load_from": str(lo.astimezone(p.zone).date()),
                            "load_through": str((p.cover[0] - MIN).astimezone(p.zone).date())})
    return out


def cmd_slots(raw):
    if isinstance(raw, dict) and raw.get("requests") is not None:
        return batch(raw)
    req = build(raw)
    if not req["_people"]:
        raise InputError("people: list at least one person on the host side, with calendars or free times.")
    hz, length = req["_zone"], req["length_minutes"] * MIN
    lo, hi, last = search_range(req)
    unknown = [p for p in req["_required"] if p.unknown]

    named = []
    for i, w in enumerate(as_list(req.get("named_times"))):
        s, e, _, _ = parse_window(w, hz, (480, 1020), f"named_times[{i}]")
        if e is not None and e - s != length:
            raise InputError(f"named_times[{i}]: is {(e - s) // MIN} minutes long but the meeting is "
                             f"{req['length_minutes']}. For a range, use not_before, not_after and between.")
        probs = check_time(req, s, s + length)
        if verdict(probs, True) == "no":
            raise InputError(f"named_times[{i}]: has already passed.")
        d = s.astimezone(hz).date()
        named.append({"s": s, "e": s + length, "day": d, "am": s.astimezone(hz).hour < 12,
                      "clock": s.astimezone(hz).hour, "cost": 0, "named": probs,
                      "run": run_length(req, s, s + length), "load": day_load(req, d), "unclear": False})

    known = [p for p in req["_required"] if not p.unknown or p.partly_known]
    widened = False
    while True:
        iv = common_open(req, lo, hi, known) if hi > lo else []
        if req["mode"] == "windows":
            picked = pick_windows(req, iv)
        else:
            picked = pick(candidates(req, iv, lo), req["count"], named)
        enough = len(picked) >= 2 and len({c["day"] for c in picked}) >= 2
        if enough or hi >= last:
            break
        hi, widened = min(hi + 7 * DAY, last), True

    spare = []
    if req["mode"] != "windows" and picked:
        spare = [c for c in pick(candidates(req, iv, lo), len(picked) + 3, picked) if c not in picked]
    offers, lines = [], []
    lightest = min((c["load"] for c in picked), default=0)
    for c in picked:
        s, e = c["s"], c["e"]
        text = req_say(req, s, e if req["mode"] == "windows" else None)
        why = [f"{DAYS[c['day'].weekday()]} has {hours_text(c['load'])}"
               + (", the lightest of the days offered" if c["load"] == lightest and len(picked) > 1 else "")]
        if c is picked[0]:
            why.append("the soonest of the times offered")
        if c["run"] >= 3:
            why.append(f"careful: it makes {c['run']} meetings in a row, and nothing better was open")
        if c["unclear"]:
            why.append("careful: an all-day event that day is unclear")
        o = {"text": text, "start": iso(s, hz), "end": iso(e, hz), "why": why, "hold": make_hold(req, s, e)}
        if c.get("named") is not None:
            why.insert(0, "the requester named this time")
            if c["named"]:
                o["tell_requester_first"] = c["named"]
        extra = optional_clashes(req, s, e) + host_elsewhere(req, s, e)
        if extra:
            o["also"] = extra
        offers.append(o)
        lines.append(text)

    shared = [(lo, hi)]
    for p in req["_required"]:
        shared = intersect(shared, p.working(lo, hi) if p.free is None else [(lo, hi)])
    overlap = hi <= lo or any(b - a >= length for a, b in shared)
    gap = coverage_gap(req, lo, hi)
    days = len({c["day"] for c in picked})
    private = {"searched": f"{lo.astimezone(hz).date()} to {(hi - MIN).astimezone(hz).date()}"
                           + (" (widened, because the first two weeks didn't have enough)" if widened else "")}
    if unknown and not (named and len(named) == len(picked)):
        status = "calendar_missing"
        private["next"] = ("These times are unconfirmed: open on every calendar that loaded, not checked against the missing ones. "
                           "Say so beside the draft, and hold nothing until " + ", ".join(p.name for p in unknown)
                           + " clears them, or gives free times to run again as 'free'.")
        private["unconfirmed"] = offers
        offers, lines = [], []
    elif picked and (days >= 2 or len(named) == len(picked)):
        status = "ok"
    elif not picked and not overlap:
        status = "no_shared_hours"
        private["next"] = "Working hours never overlap. Ask the requester to approve one of these exceptions."
        private["exceptions"] = exceptions(req, lo)
    elif gap:
        status = "load_more_calendar"
        private["next"] = "Too few times in the dates loaded. Load the dates below and run again before telling anyone it's full."
    elif picked:
        status = "few_options"
        private["next"] = "Only one day has room. Offer it, or ask the requester which rule to bend."
    else:
        status = "no_times"
        private["next"] = "Nothing is open. Ask the requester whether to bend one of these, or change the dates or length."
    if status in ("few_options", "no_times", "calendar_missing") and not unknown:
        private["one_change_away"] = near_misses(req, lo, hi)
    if gap and status in ("ok", "load_more_calendar", "calendar_missing"):
        private["dates_not_loaded"] = gap
    private["offers"] = offers
    private["spares_if_requester_wants_another"] = [
        {"text": req_say(req, c["s"], None), "start": iso(c["s"], hz), "end": iso(c["e"], hz)} for c in spare]
    private.update(private_base(req, lo, hi))
    if len(as_list(req["_guests"])) and not all(g.replied for g in req["_guests"] if g.required):
        private["waiting_on"] = [g.name for g in req["_guests"] if g.required and not g.replied]
    return {"status": status, "now_used": iso(req["_now"], hz), "length_minutes": req["length_minutes"],
            "send": {"times": lines}, "private": prune(private)}


def pick_windows(req, iv):
    hz, length = req["_zone"], req["length_minutes"]
    need = max(MIN_WINDOW, length, min(2 * length, LONGEST_WINDOW)) * MIN  # room for guests to overlap in
    lo = iv[0][0].astimezone(hz).date() if iv else None
    pool, unclear = [], unclear_days(req)
    for a, b in iv:
        s, e = ceil_to(a, 30, hz), floor_to(b, 30, hz)
        if e - s < need:
            s, e = ceil_to(a, 15, hz), floor_to(b, 15, hz)
        if e - s >= need:
            e = min(e, s + max(LONGEST_WINDOW * MIN, need))
            d = s.astimezone(hz).date()
            load = day_load(req, d)
            pool.append({"s": s, "e": e, "day": d, "load": load, "run": 1, "unclear": d in unclear,
                         "cost": load / 20 + (d - lo).days + (50 if d in unclear else 0) - min((e - s) / (30 * MIN), 8)})
    out = []
    while pool and len(out) < MAX_WINDOWS:
        used = {c["day"] for c in out}
        c = min(pool, key=lambda c: (c["day"] in used, c["cost"], c["s"]))
        pool.remove(c)
        out.append(c)
    return sorted(out, key=lambda c: c["s"])


def batch(raw):
    """Several threads in one run. Times given to an earlier request are off limits to later ones."""
    base = {k: v for k, v in raw.items() if k != "requests"}
    if not isinstance(raw["requests"], list) or not raw["requests"]:
        raise InputError("requests: give a list of requests, most important first.")
    taken, out, errs = list(as_list(base.get("other_offers"))), [], []
    names = []
    for i, r in enumerate(raw["requests"]):
        if not isinstance(r, dict):
            raise InputError(f"requests[{i}]: expected an object.")
        name = r.get("this_thread") or r.get("thread")
        if not name or name in names:
            raise InputError(f"requests[{i}]: needs its own 'this_thread' name.")
        names.append(name)
        merged = {**base, **r, "other_offers": taken + as_list(r.get("other_offers"))}
        try:
            got = cmd_slots(merged)
        except InputError as x:
            errs += [f"{name}: {m}" for m in x.errors]
            continue
        taken += [{"start": o["start"], "end": o["end"], "thread": name} for o in got["private"].get("offers", [])]
        out.append({"thread": name, **got})
    if errs:
        raise InputError(errs)
    return {"status": "ok", "results": out}


def prune(d):
    return {k: v for k, v in d.items() if v not in ([], {}, None)}


# ---------------------------------------------------------------- check

def cmd_check(raw):
    req = build(raw)
    if not req["_people"]:
        raise InputError("people: list the host side, with calendars or free times.")
    if not as_list(req.get("proposed")):
        raise InputError("proposed: list the times or windows to check.")
    hz, length = req["_zone"], req["length_minutes"] * MIN
    pz = zone(req["proposed_zone"], "proposed_zone") if req.get("proposed_zone") else None
    by_name = {g.name: g for g in req["_all"]}
    errs, results, spans = [], [], []
    for i, w in enumerate(as_list(req["proposed"])):
        try:
            who = (w.get("by") if isinstance(w, dict) else None) or req.get("proposed_by")
            if who and who not in by_name:
                raise InputError(f"proposed[{i}]: 'by' is '{who}', who isn't in people or guests.")
            s, e, exact, d = parse_window(w, pz, by_name[who].hours if who else (480, 1020), f"proposed[{i}]")
            is_named = as_bool(d.get("requester_named", False), f"proposed[{i}]: requester_named")
        except InputError as x:
            errs += x.errors
            continue
        spans.append(s)
        if exact or e - s == length:
            probs = check_time(req, s, s + length, who)
            v = verdict(probs, is_named)
            run = run_length(req, s, s + length)
            r = {"kind": "time", "verdict": v, "text": req_say(req, s, None), "start": iso(s, hz), "end": iso(s + length, hz),
                 "problems": probs}
            also = optional_clashes(req, s, s + length) + host_elsewhere(req, s, s + length)
            if run >= 3:
                also.append(f"makes {run} meetings in a row")
            results.append({**r, **({"also": also} if also else {})})
            continue
        r = {"kind": "window", "window": req_say(req, s, e), "minutes": (e - s) // MIN}
        if e - s < length:
            results.append({**r, "verdict": "no", "problems": [{"type": "too_short", "detail":
                            f"The window is shorter than the {req['length_minutes']}-minute meeting."}]})
            continue
        # The proposer said this window works, so their own usual hours don't limit it.
        people = [p for p in req["_required"] if p.name != who or p.free is not None or not p.is_guest]
        iv = intersect(common_open(req, max(floor_time(req), req["_now"]), max(e, floor_time(req)) + DAY, people), [(s, e)])
        known = not any(p.unknown for p in req["_required"])
        seen = all(not p.unknown or p.partly_known for p in req["_required"])
        cands = candidates(req, iv, floor_time(req)) if seen else []
        best = pick(cands, 3)
        r["open_parts"] = [req_say(req, a, b) for a, b in iv if b - a >= length] if seen else []
        r["best_times"] = [{"text": req_say(req, c["s"], None), "start": iso(c["s"], hz), "end": iso(c["e"], hz)} for c in best]
        if best and not known:
            r["verdict"] = "unknown"
            r["problems"] = [{"type": "unknown", "detail": f"{p.name}: calendar not loaded ({', '.join(p.missing)}), so these "
                              "times are unconfirmed."} for p in req["_required"] if p.unknown]
        elif best:
            r["verdict"], r["problems"] = "works", []
        else:
            tries, t = [], ceil_to(s, 30, hz)
            while t + length <= e and len(tries) < 200:
                tries.append(check_time(req, t, t + length, who))
                t += 30 * MIN
            tries = tries or [check_time(req, s, s + length, who)]
            order = ["works", "ask_requester", "unknown", "no"]
            mild = min(tries, key=lambda p: (order.index(verdict(p, False)), len(p)))
            r["verdict"], r["problems"] = verdict(mild, False), mild
        results.append(r)
    if errs:
        raise InputError(errs)
    base = private_base(req, min(spans) - DAY, max(spans) + 2 * DAY)
    works = [r for r in results if r["verdict"] == "works"]
    return {"status": "ok", "now_used": iso(req["_now"], hz), "length_minutes": req["length_minutes"],
            "any_work": bool(works),
            "send": {"times": [t for r in works for t in ([r["text"]] if r["kind"] == "time" else
                                                          [b["text"] for b in r["best_times"]])]},
            "private": prune({"results": results, **base})}


# ---------------------------------------------------------------- intersect

def cmd_intersect(raw):
    req = build(raw)
    hz, length = req["_zone"], req["length_minutes"] * MIN
    offered = [parse_window(w, hz, (480, 1020), f"offered[{i}]")[:2] for i, w in enumerate(as_list(req.get("offered")))]
    offered = [(s, e or s + length) for s, e in offered]
    replied = [g for g in req["_guests"] if g.replied]
    for g in replied:
        if g.free is None and not g.cannot:
            raise InputError(f"{g.name}: give 'free' or 'cannot' windows from their reply, or \"replied\": false.")
    if not offered and not req["_people"]:
        raise InputError("Give 'offered' (the windows already sent) or 'people' with calendars, so the host side is known.")
    unknown = [p.name for p in req["_people"] if p.required and p.unknown]
    lo = floor_time(req)
    ends = [e for _, e in offered] + [e for g in replied for _, e in g.free or []] + [search_range(req)[1]]
    hi = max(ends)

    def shared(people):
        iv = common_open(req, lo, hi, people)
        return intersect(iv, offered) if offered else iv

    def fits(iv, n=length):
        return [(a, b) for a, b in iv if b - a >= n]
    need = [p for p in req["_required"] if not p.unknown and not (p.is_guest and not p.replied)]
    iv = fits(shared(need))
    waiting = [g.name for g in req["_guests"] if g.required and not g.replied]
    private = {"waiting_on": waiting, "optional_who_cant": {}}
    best = pick(candidates(req, iv, lo), req["count"])
    if unknown:
        status = "calendar_missing"
        private["next"] = f"Get free times from {', '.join(unknown)} before telling the group anything."
    elif not iv:
        status = "no_match"
        ideas = []
        for p in need:
            if p.is_guest or len([x for x in need if not x.is_guest]) > 1:
                got = fits(shared([x for x in need if x is not p]))
                if got:
                    ideas.append({"without": p.name, "opens": [req_say(req, a, b) for a, b in got[:3]]})
        for n in (45, 30, 20, 15):
            if n < req["length_minutes"]:
                got = fits(shared(need), n * MIN)
                if got:
                    ideas.append({"shorten_to_minutes": n, "opens": [req_say(req, a, b) for a, b in got[:3]]})
                    break
        private["ideas_for_requester"] = ideas or ["Nothing short of new dates helps. Widen the dates or split the meeting."]
    else:
        status = "waiting" if waiting else "match"
        for g in req["_guests"]:
            if not g.required and g.replied:
                cant = [req_say(req, c["s"], None) for c in best if not inside(c["s"], c["e"], g.open(lo, hi, req))]
                if cant:
                    private["optional_who_cant"][g.name] = cant
        private["best"] = [{"start": iso(c["s"], hz), "end": iso(c["e"], hz), "in_a_row": c["run"]} for c in best]
        if status == "match":
            private["next"] = "Everyone required has a shared time. Book only once each has said yes to one exact time."
    if not req["_people"]:
        private["warning"] = "No host calendar was given, so these haven't been rechecked. Run 'check' before sending."
    ok = status in ("match", "waiting")
    base = private_base(req, lo, hi)
    return {"status": status, "now_used": iso(req["_now"], hz), "length_minutes": req["length_minutes"],
            "send": {"windows": [req_say(req, a, b) for a, b in iv] if ok else [],
                     "times": [req_say(req, c["s"], None) for c in best] if ok else []},
            "private": prune({**private, **base})}


# ---------------------------------------------------------------- format and weekday

def cmd_format(raw):
    errs = []
    d = clean(raw, {"times", "guest_zones", "host_zone", "host_zone_label", "input_zone"}, "input", errs,
              {"guest_zone": "guest_zones", "zone": "host_zone"})
    if errs:
        raise InputError(errs)
    hz = zone(d.get("host_zone"), "host_zone")
    gz = [(zone(g, "guest_zones"), None) for g in as_list(d.get("guest_zones"))]
    if not gz:
        raise InputError("guest_zones: list at least one. If a guest's zone is unknown, ask them.")
    if not as_list(d.get("times")):
        raise InputError("times: list at least one {start, end}.")
    iz, out = zone(d["input_zone"], "input_zone") if d.get("input_zone") else None, []
    for i, t in enumerate(as_list(d["times"])):
        s, e, _, _ = parse_window({"start": t} if isinstance(t, str) else t, iz, (480, 1020), f"times[{i}]")
        out.append({"text": say(s, e, gz, hz, d.get("host_zone_label")), "start": iso(s, hz),
                    **({"end": iso(e, hz)} if e else {})})
    return {"status": "ok", "times": out}


def cmd_weekday(raw):
    errs = []
    d = clean(raw, {"items", "now", "zone"}, "input", errs, {"host_zone": "zone"})
    if errs:
        raise InputError(errs)
    z = zone(d.get("zone"), "zone")
    today = parse_now(d.get("now"), z).astimezone(z).date()
    out = []
    for i, it in enumerate(as_list(d.get("items"))):
        where = f"items[{i}]"
        it = clean({"date": it} if isinstance(it, str) else it, {"date", "weekday"}, where, errs)
        if errs:
            raise InputError(errs)
        said = weekday_name(it["weekday"], where) if it.get("weekday") else None
        if not it.get("date"):
            if not said:
                raise InputError(f"{where}: give a date, a weekday or both.")
            first = today + timedelta(days=(DAYS.index(said) - today.weekday()) % 7 or 7)
            out.append({"weekday": said, "coming": str(first), "one_after": str(first + 7 * DAY),
                        "note": "'This' and 'next' are used both ways, so state the date back when it matters."})
            continue
        dt, guessed = read_date(it["date"], today, where)
        actual = DAYS[dt.weekday()]
        r = {"date": str(dt), "weekday": actual, "in_past": dt < today, "matches": said in (None, actual)}
        if guessed:
            r["year_assumed"] = dt.year
        if said and said != actual:
            back = (dt.weekday() - DAYS.index(said)) % 7
            near = [dt - back * DAY, dt + (7 - back) * DAY]
            r["said"] = said
            r["ask"] = (f"{MONTHS[dt.month - 1]} {dt.day} is a {actual}. Did they mean {actual}, {MONTHS[dt.month - 1]} {dt.day}, or "
                        + " or ".join(f"{said}, {MONTHS[n.month - 1]} {n.day}" for n in near if n > today) + "?")
        out.append(r)
    if not out:
        raise InputError("items: list at least one {date, weekday}.")
    return {"status": "ok", "all_match": all(r.get("matches", True) for r in out), "items": out}


def read_date(s, today, where):
    """YYYY-MM-DD, or a month and day, in which case the next one to come is used."""
    s = str(s).strip()
    if re.match(r"\d{4}-", s):
        return parse_date(s, where), False
    m = re.fullmatch(r"([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?", s)
    month = next((i + 1 for i, n in enumerate(MONTHS) if m and n.lower().startswith(m[1].lower())), None)
    if month:
        for y in ([int(m[3])] if m[3] else range(today.year, today.year + 5)):
            try:
                got = date(y, month, int(m[2]))
            except ValueError:
                continue
            if m[3] or got >= today:
                return got, not m[3]
    raise InputError(f"{where}: can't read the date '{s}'. Use YYYY-MM-DD or 'January 5'.")


# ---------------------------------------------------------------- nudges and holds

class Halves:
    """Business time counted in half days. Half 0 is the one a message lands in: a message sent
    after hours, on a weekend or on a holiday lands the next business morning."""

    def __init__(self, z, hol, hours):
        self.z, self.hol, self.hours = z, hol, hours

    def next_day(self, d):
        d += DAY
        while not self.hol.business(d):
            d += DAY
        return d

    def of(self, t):
        t = t.astimezone(self.z)
        d, m = t.date(), t.hour * 60 + t.minute
        if not self.hol.business(d) or m >= self.hours[1]:
            return self.next_day(d), 0
        return d, int(m >= 720)

    def add(self, half, n):
        d, h = half
        for _ in range(abs(n)):
            if n > 0:
                d, h = (d, 1) if h == 0 else (self.next_day(d), 0)
            elif h == 1:
                h = 0
            else:
                d -= DAY
                while not self.hol.business(d):
                    d -= DAY
                h = 1
        return d, h

    def start(self, half):
        return localize(half[0], 720 if half[1] else self.hours[0], self.z, "half day")

    def end(self, half):
        return localize(half[0], self.hours[1] if half[1] else 720, self.z, "half day")


def hold_expiry(offered_at, hz, hol, days, slot_start=None):
    """Close of the third business day after the offer, or the slot itself if that comes first."""
    h = Halves(hz, hol, (480, 1020))
    d, _ = h.of(offered_at)
    for _ in range(days):
        d = h.next_day(d)
    exp = localize(d, 1020, hz, "hold expiry")
    return min(exp, slot_start) if slot_start else exp


THREAD_KEYS = {"thread", "sent_at", "guest_zone", "guest_zone_label", "guest_hours", "guest_holidays", "nudges_sent",
               "heads_up_given", "reply_times", "do_not_nudge", "replied", "offered"}


def cmd_nudge(raw):
    errs = []
    d = clean(raw, {"now", "host_zone", "host_zone_label", "holidays", "threads"} | THREAD_KEYS, "input", errs,
              {"zone": "host_zone"})
    if errs:
        raise InputError(errs)
    hz = zone(d.get("host_zone"), "host_zone")
    now, hol = parse_now(d.get("now"), hz), Holidays(d.get("holidays", DEFAULTS["holidays"]))
    threads = d.get("threads") or [{k: v for k, v in d.items() if k in THREAD_KEYS}]
    out = []
    for i, t in enumerate(as_list(threads)):
        try:
            out.append(nudge_one(clean(t, THREAD_KEYS, f"threads[{i}]", errs), i, now, hz, hol, d.get("host_zone_label")))
        except InputError as x:
            errs += x.errors
    if errs:
        raise InputError(errs)
    return {"status": "ok", "now_used": iso(now, hz), "holidays_list": hol.base, "threads": out}


def nudge_one(t, i, now, hz, hol, host_label):
    where = str(t.get("thread") or f"threads[{i}]")
    gz = zone(t.get("guest_zone"), f"{where}: guest_zone")
    glab = t.get("guest_zone_label")
    if not t.get("sent_at"):
        raise InputError(f"{where}: add 'sent_at', when the message they haven't answered was sent.")
    sent = parse_dt(t["sent_at"], hz, f"{where}: sent_at")
    if sent > now:
        raise InputError(f"{where}: sent_at is in the future.")
    ghol = Holidays(t["guest_holidays"], f"{where}: guest_holidays") if t.get("guest_holidays") is not None else hol
    hours = parse_hours(t.get("guest_hours") or DEFAULTS["hours"], f"{where}: guest_hours")
    if not hours[0] < 720 < hours[1]:
        raise InputError(f"{where}: guest_hours must include noon, because days are counted as mornings and afternoons.")
    nudges = [parse_dt(n, hz, f"{where}: nudges_sent") for n in as_list(t.get("nudges_sent"))]
    if any(n < sent or n > now for n in nudges) or len(nudges) > 2:
        raise InputError(f"{where}: nudges_sent must be at most two times, after sent_at and not in the future.")
    nudges.sort()
    flag = {k: as_bool(t.get(k, False), f"{where}: {k}") for k in ("heads_up_given", "do_not_nudge", "replied")}
    h = Halves(gz, ghol, hours)

    replies = [parse_dt(r, gz, f"{where}: reply_times").astimezone(gz) for r in as_list(t.get("reply_times"))]
    usual = None
    if len(replies) >= 3:
        usual = int(statistics.median(r.hour * 60 + r.minute for r in replies))
        usual = min(max(usual, hours[0]), hours[1] - 30) // 15 * 15

    def two(x):
        return say(x, None, [(gz, glab)], hz, host_label)

    def plan(half):
        due = h.start(half)
        if usual is None:
            best = due + 60 * MIN
        else:
            best = localize(half[0], usual, gz, "nudge")
            if best < due:
                best = localize(h.next_day(half[0]), usual, gz, "nudge")
        opens = h.start(h.add(half, -2))
        return {"due": due, "best": best, "opens": max(opens, sent), "closes": max(h.end(h.add(half, -1)), sent)}

    first = plan(h.add(h.of(sent), NUDGE_1_HALVES))
    second_half = h.add(h.of(sent), NUDGE_2_HALVES)
    if nudges:  # a late first nudge pushes the second back, so they're never closer than 1.5 days
        second_half = max(second_half, h.add(h.of(nudges[0]), NUDGE_1_HALVES))
    second = plan(second_half)
    expiry = hold_expiry(sent, hz, hol, HOLD_DAYS)
    last_offer = nudges[1] if len(nudges) == 2 else second["best"]
    close_half = h.add(h.of(last_offer), CLOSE_HALVES)
    close = h.start(close_half)
    renewed = localize(close.astimezone(hz).date(), 1020, hz, "renewed hold")

    def show(p):
        return {"due_from": two(p["due"]), "best_sent": two(p["best"]), "due_from_iso": iso(p["due"], hz),
                "best_sent_iso": iso(p["best"], hz), "heads_up_from": two(p["opens"]), "heads_up_by": two(p["closes"])}

    n, nxt = len(nudges), [first, second][min(len(nudges), 1)]
    send_at = nxt["best"]
    if send_at <= now:      # overdue: their usual hour, next time it comes round, or straight away if there's no pattern
        d = now.astimezone(gz).date()
        send_at = now if usual is None else localize(d, usual, gz, "nudge")
        if usual is not None and (send_at <= now or not ghol.business(d)):
            send_at = localize(h.next_day(d), usual, gz, "nudge")
    if flag["replied"]:
        action, why = "read_reply", "They've replied, so no nudge."
    elif n == 2:
        action = "suggest_close" if now >= close else "wait"
        why = ("Two nudges went unanswered. Tell the requester and suggest closing it." if now >= close else
               f"Second nudge is out. Tell the requester, and suggest closing if nothing comes by {two(close)}.")
    elif flag["do_not_nudge"]:
        action = "tell_requester" if now >= expiry else "wait"
        why = "Marked don't nudge." + (" The holds have run out, so ask the requester what to do." if now >= expiry else "")
    elif now >= nxt["due"]:
        action = f"nudge_{n + 1}"
        why = "Due now." + (f" Suggest sending it {two(send_at)}." if send_at > now else " Suggest sending it now.")
        if not flag["heads_up_given"]:
            why += " The requester hasn't had a heads-up, so show it as the nudge you plan to send and let them decide."
    elif now >= nxt["opens"] and not flag["heads_up_given"]:
        action, why = f"heads_up_{n + 1}", f"Show the requester the nudge planned for {two(nxt['best'])}."
    else:
        action, why = "wait", f"Next nudge is due {two(nxt['due'])}."

    r = {"thread": where, "do_now": action, "why": why, "nudge_1": show(first), "nudge_2": show(second),
         "usual_reply_time": say_clock(localize(now.astimezone(gz).date(), usual, gz, "usual"), None, gz) + " " + zone_label(gz, glab)
         if usual is not None else "not enough past replies (needs 3), so mid-morning or early afternoon",
         "holds": {"expire": iso(expiry, hz), "expired": now >= expiry,
                   "if_nudge_2_repeats_times": f"re-date those holds to {iso(renewed, hz)} in the same yes",
                   "nudge_2_lands_after_expiry": second["best"] >= expiry}}
    if n == 2 or now >= second["due"]:
        r["suggest_close_from"] = iso(close, hz)
    slots = []
    host_floor = floor_time({"_now": now, "_zone": hz, "_holidays": hol})
    for j, w in enumerate(as_list(t.get("offered"))):
        s, e, _, _ = parse_window(w, hz, (480, 1020), f"{where}: offered[{j}]")
        state = "passed" if s <= now else "too soon now, replace it" if s < host_floor else "recheck the calendar, then keep"
        slots.append({"text": say(s, None, [(gz, glab)], hz, host_label), "hold_expires": iso(min(expiry, s), hz), "state": state})
    if slots:
        r["offered"] = slots
    return r


# ---------------------------------------------------------------- leaks

# Words that turn up in any scheduling email, so a match on them says nothing.
COMMON = set("""a about after again all also am an and any are as at available back be before best both but by call
can catch chat check coffee company confirm could day demo discuss do does either email first follow for free friday from get
going happy hello hi hold hour i if in inc intro introduction invite is it january february march april may june july august
september october november december join kickoff let link llc lunch ltd me meet meeting minutes monday morning my new next no
not of office on one online open or our out plan planning please pm prep project quarterly quick reply review saturday
schedule see send session set should so sorry sunday sync talk team teams thank thanks that the them then there these they
this three thursday time times to today tomorrow tuesday two up update us video virtual want we wednesday week weekly well
when which will with work works would yes you your zoom""".split())


def words(text):
    return re.findall(r"[^\W_][\w'’&-]*[^\W_]|[^\W_]", text)


def key(word):
    return re.sub(r"['’]s$", "", word.lower())


def cmd_leaks(raw):
    errs = []
    for f in ("draft", "thread"):
        if not raw.get(f):
            errs.append(f"{f}: missing.")
    if "private" not in raw:
        errs.append("private: missing. Use [] only if no calendar entry or other thread was read.")
    if errs:
        raise InputError(errs)
    thread = " ".join(str(x) for x in as_list(raw["thread"]))
    known = {key(w) for w in words(thread)}
    draft = {key(w): w for w in words(str(raw["draft"]))}
    found = {}
    for item in as_list(raw["private"]):
        for w in words(str(item)):
            k = key(w)
            short_name = len(k) == 2 and (w.isupper() or any(c.isdigit() for c in w))  # GE, 3M
            if (len(k) > 2 or short_name) and not k.isdigit() and k in draft and k not in known and k not in COMMON:
                found.setdefault(draft[k], []).append(str(item))
    return {"status": "matches" if found else "clear",
            "matches": [{"word": w, "from": sorted(set(src))} for w, src in sorted(found.items())],
            "note": "Copied words only. Read the draft for reasons and paraphrases too."}


# ---------------------------------------------------------------- command line

COMMANDS = {"slots": cmd_slots, "check": cmd_check, "intersect": cmd_intersect, "format": cmd_format,
            "weekday": cmd_weekday, "nudge": cmd_nudge, "leaks": cmd_leaks}


def run(command, raw):
    try:
        return COMMANDS[command](raw), 0
    except InputError as x:
        return {"status": "error", "errors": x.errors,
                "note": "Nothing was worked out. Fix the input and run again. Don't work the times out by hand."}, 2
    except Exception as x:  # a value of the wrong shape: still say so in JSON, never half an answer
        return {"status": "error", "errors": [f"Couldn't process this input ({type(x).__name__}: {x}). Check it against references/script.md."],
                "note": "Nothing was worked out. Don't work the times out by hand."}, 2


def main(argv):
    if len(argv) not in (1, 2) or argv[0] not in COMMANDS:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        text = open(argv[1], encoding="utf-8").read() if len(argv) == 2 and argv[1] != "-" else sys.stdin.read()
        raw = json.loads(text)
    except (OSError, ValueError) as x:
        out, code = {"status": "error", "errors": [f"Can't read the JSON: {x}"]}, 2
    else:
        out, code = run(argv[0], raw)
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
