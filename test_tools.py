import json
import tempfile
from pathlib import Path

from tools import ExamError, ExamTools, get_key_points, now


def expect_error(label, func, *args):
    try:
        func(*args)
    except ExamError as e:
        print(f"OK  {label}: {e}")
    else:
        raise AssertionError(f"Мала бути помилка: {label}")


EMAIL, NAME = "olena.koval@example.com", "Олена Коваль"

with tempfile.TemporaryDirectory() as folder:
    path = Path(folder) / "results.json"
    exam = ExamTools(path)

    expect_error("тема до початку", exam.get_next_topic)
    expect_error("невідомий email", exam.start_exam, "nobody@example.com", NAME)
    expect_error("чуже ім'я", exam.start_exam, EMAIL, "Іван Кравченко")

    topics = exam.start_exam("  Olena.Koval@example.com ", "коваль олена")
    assert 2 <= len(topics) <= 3 and len(set(topics)) == len(topics)
    print("OK  іспит розпочато, теми:", topics)
    expect_error("повторний початок", exam.start_exam, EMAIL, NAME)
    expect_error("завершення зарано", exam.end_exam, EMAIL, 8, [])

    assert [exam.get_next_topic() for _ in topics] == topics
    assert all(get_key_points(t) for t in topics)
    print("OK  усі теми видано по черзі")
    expect_error("теми закінчилися", exam.get_next_topic)

    history = [{"role": "user", "content": "Привіт!", "datetime": now()}]
    expect_error("оцінка 15", exam.end_exam, EMAIL, 15, history)
    expect_error("чужий email", exam.end_exam, "ivan.kravchenko@example.com", 8, history)

    exam.end_exam(EMAIL, 8.5, history)
    expect_error("повторне завершення", exam.end_exam, EMAIL, 10, history)

    # Другий іспит не повинен зачепити перший
    ExamTools(path).start_exam("ivan.kravchenko@example.com", "Іван Кравченко")
    first, second = json.loads(path.read_text(encoding="utf-8"))
    assert first["status"] == "finished" and first["score"] == 8.5
    assert first["history"] == history
    assert second["status"] == "in_progress"
    print("OK  результати збережено")

print("\nУсі перевірки пройдено")