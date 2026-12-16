import json
from pathlib import Path

DATA = Path(__file__).parent / "data"

students = json.loads((DATA / "students.json").read_text(encoding="utf-8"))
topics = json.loads((DATA / "topics.json").read_text(encoding="utf-8"))

emails = [s["email"] for s in students]
titles = [t["title"] for t in topics]

assert all(s["name"].strip() for s in students), "Є студент без імені"
assert all(e == e.strip().lower() for e in emails), "Email має бути малими літерами без пробілів"
assert len(emails) == len(set(emails)), "Є однакові email"
assert len(titles) == len(set(titles)), "Є однакові теми"
assert len(topics) >= 10, f"Потрібно щонайменше 10 тем, зараз {len(topics)}"
for t in topics:
    assert 3 <= len(t["key_points"]) <= 5, f"Має бути 3-5 пунктів: {t['title']}"

print(f"Усе гаразд: студентів {len(students)}, тем {len(topics)}")
for title in titles:
    print(" -", title)