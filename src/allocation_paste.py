"""Match pasted officials to the fixtures currently open in Allocation Review."""
import re
from datetime import datetime

ROLES = ("Umpire 1", "Umpire 2", "Scorer")
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
LINE = re.compile(
    r"^([a-z]+)\s+(\d{1,2})(?:[.:](\d{2}))?\s*(?:(am|pm)\b)?\s+(.+)$",
    re.IGNORECASE,
)


def _name_splits(words, people, count):
    if count == 0:
        if not words:
            yield ()
        return
    for end in range(1, len(words) - count + 2):
        name = " ".join(words[:end])
        for person in people.get(name, ()):
            for remaining in _name_splits(words[end:], people, count - 1):
                yield (person, *remaining)


def preview_allocations(pasted, fixtures, roster):
    people = {}
    for person in roster:
        people.setdefault(" ".join(person["name"].casefold().split()), []).append(person)
    slots = []
    for fixture in fixtures:
        date = datetime.strptime(fixture["Date"], "%d-%b-%Y")
        clock = datetime.strptime(fixture["Time"], "%I:%M %p")
        slots.append((fixture, date.weekday(), clock.hour, clock.minute))

    records, errors, seen = [], [], set()
    for number, line in enumerate(pasted.splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        label = f"Line {number}"
        match = LINE.fullmatch(line)
        if not match or match[1].lower()[:3] not in DAYS:
            errors.append(f"{label}: use Sat 11 AM followed by the two umpires and scorer.")
            continue
        day_name, hour_text, minute_text, meridiem, names = match.groups()
        day = DAYS.index(day_name.lower()[:3])
        hour, minute = int(hour_text), int(minute_text or "0")
        if not 1 <= hour <= 12 or not 0 <= minute < 60:
            errors.append(f"{label}: enter a valid 12-hour time.")
            continue
        hours = ((hour % 12 + (12 if meridiem.lower() == "pm" else 0)),) if meridiem else (hour % 12, hour % 12 + 12)
        matches = [fixture for fixture, weekday, h, m in slots if weekday == day and h in hours and m == minute]
        if len(matches) != 1:
            times = ", ".join(fixture["Time"] for fixture, weekday, _, _ in slots if weekday == day)
            if matches:
                errors.append(f"{label}: more than one fixture matches. Include AM or PM.")
            else:
                errors.append(f"{label}: no editable fixture at that time. Times on {day_name}: {times or 'none'}.")
            continue
        fixture = matches[0]
        fixture_id = fixture["fixture_id"]
        if fixture_id in seen:
            errors.append(f"{label}: this fixture is listed more than once.")
            continue
        seen.add(fixture_id)
        splits = list(_name_splits(names.replace(",", " ").casefold().split(), people, 3))
        if len(splits) != 1:
            errors.append(f"{label}: enter three exact names from the active roster in umpire, umpire, scorer order ({names}).")
            continue
        officials = splits[0]
        if len({person["id"] for person in officials}) != 3:
            errors.append(f"{label}: choose three different officials for this fixture.")
            continue
        invalid = [
            f"{person['name']} ({role})"
            for role, person, capability in zip(ROLES, officials, ("can_umpire", "can_umpire", "can_score"))
            if not person[capability]
        ]
        if invalid:
            errors.append(f"{label}: ineligible role for {', '.join(invalid)}.")
            continue
        records.append({**fixture, **{role: person["name"] for role, person in zip(ROLES, officials)}})
    if not records and not errors:
        errors.append("Paste at least one allocation.")
    return records, errors
