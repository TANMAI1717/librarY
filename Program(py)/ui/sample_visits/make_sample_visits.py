"""Write made-up visit files for trying the app without a reader.

Two weeks of day files (DD_MM_YYYY.csv) ending today, in the reader's
format, in this folder. The developer build (library_register_guiDEV.py)
reads its day files from here. Everyone in them is invented.

Run with: py make_sample_visits.py
"""

import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path

FOLDER = Path(__file__).resolve().parent
DAYS = 14
FIELDS = ["roll no/usn no", "name", "department", "year", "visitor_type", "date", "in_time", "out_time", "section"]

FIRST = [
    "Aarav", "Aditi", "Akash", "Ananya", "Arjun", "Asha", "Bhavana", "Chetan", "Deepa", "Divya",
    "Gagan", "Ganesh", "Harini", "Ishaan", "Kavya", "Kiran", "Lakshmi", "Manoj", "Meera", "Nandini",
    "Neha", "Nikhil", "Pooja", "Pranav", "Priya", "Rahul", "Rakesh", "Rohan", "Sahana", "Shreya",
    "Sneha", "Suresh", "Tejas", "Varun", "Vikram", "Yashas",
]
LAST = [
    "Acharya", "Bhat", "Gowda", "Hegde", "Kamath", "Kumar", "Nayak", "Pai", "Prabhu", "Rao",
    "Shenoy", "Shetty", "Poojary", "Karkera", "Kini",
]
DEPARTMENTS = {  # name on the card: USN code
    "CSE": "CS", "ECE": "EC", "EEE": "EE", "ME": "ME", "CV": "CV",
    "AIML": "AI", "CSDS": "CD", "MBA": "MB", "MCA": "MC",
}


def visitors(rng: random.Random) -> list[dict[str, str]]:
    """The same invented people every time, so one person can be found across days."""
    people, used = [], set()
    for number in range(150):
        name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        department = rng.choice(list(DEPARTMENTS))
        if number < 18:
            kind, year, usn = "FACULTY", "", f"FAC{number + 101:03d}"
        elif number < 22:
            kind, year, usn = "NON TEACHING", "", f"NT{number + 1:03d}"
            department = "NON TEACHING"
        else:
            kind, year = "STUDENT", str(rng.randint(1, 4))
            joined = 26 - int(year)
            while True:
                usn = f"4SF{joined}{DEPARTMENTS[department]}{rng.randint(1, 120):03d}"
                if usn not in used:
                    break
        used.add(usn)
        people.append({"roll no/usn no": usn, "name": name, "department": department, "year": year, "visitor_type": kind})
    people[40]["department"] = "LIBRARY"  # one card the report can't place
    return people


def day_visits(rng: random.Random, people: list, day: date, now: datetime | None) -> list[dict[str, str]]:
    """One day's visits; ``now`` cuts today off at the current time."""
    busy = 0.6 if day.weekday() == 5 else 1.0
    count = round(rng.randint(28, 55) * busy)
    rows = []
    for person in rng.sample(people, count):
        start = rng.randint(8 * 60 + 30, 18 * 60)
        stay = rng.randint(12, 150)
        if now is not None and start > now.hour * 60 + now.minute:
            continue
        end = min(start + stay, 19 * 60)
        left = now is None or end <= now.hour * 60 + now.minute
        if now is None and rng.random() < 0.04:
            left = False  # forgot to tap out
        rows.append({
            **person,
            "date": day.isoformat(),
            "in_time": f"{start // 60:02d}:{start % 60:02d}:{rng.randint(0, 59):02d}",
            "out_time": f"{end // 60:02d}:{end % 60:02d}:{rng.randint(0, 59):02d}" if left else "",
        })
    rows.sort(key=lambda row: row["in_time"])
    return rows


def main() -> None:
    rng = random.Random(7)
    people = visitors(rng)
    with (FOLDER.parent / "sample_student_sections.csv").open(encoding="utf-8-sig", newline="") as handle:
        sections = {row["usn"]: row["section"] for row in csv.DictReader(handle)}
    for person in people:
        person["section"] = sections.get(person["roll no/usn no"], "")
    now = datetime.now()
    if now.hour * 60 + now.minute > 16 * 60 + 30:
        now = now.replace(hour=16, minute=30)  # after closing, still show some people inside
    for old in FOLDER.glob("*.csv"):
        old.unlink()
    written = 0
    for back in range(DAYS - 1, -1, -1):
        day = now.date() - timedelta(days=back)
        if day.weekday() == 6:
            continue  # closed on Sundays
        rows = day_visits(rng, people, day, now if back == 0 else None)
        with (FOLDER / f"{day:%d_%m_%Y}.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS, quoting=csv.QUOTE_ALL)
            writer.writeheader()
            writer.writerows(rows)
        written += 1
    print(f"Wrote {written} day files to {FOLDER}")


if __name__ == "__main__":
    main()
