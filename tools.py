import json
import random
import threading
from datetime import datetime
from pathlib import Path
from uuid import uuid4

DATA_DIR = Path(__file__).parent / "data"
RESULTS_PATH = DATA_DIR / "results.json"

# Не дає двом іспитам одночасно перезаписати results.json
_lock = threading.Lock()


class ExamError(Exception):
    """Очікувана помилка, текст якої можна показати моделі."""


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def load_json(path: Path, default=None):
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if not text.strip() and default is not None:
        return default
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Файл {path.name} порожній або пошкоджений: {e}") from e


def save_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def same_name(a: str, b: str) -> bool:
    """Порівнює імена без урахування регістру та порядку слів."""
    return sorted(a.casefold().split()) == sorted(b.casefold().split())


class ExamTools:
    """Інструменти та стан одного іспиту."""

    def __init__(self, results_path: Path = RESULTS_PATH):
        self.results_path = results_path
        self.exam_id = None
        self.email = None
        self.remaining = []
        self.finished = False

    def start_exam(self, email: str, name: str) -> list[str]:
        """Перевіряє студента, записує початок іспиту, повертає 2-3 теми."""
        if self.exam_id:
            raise ExamError("Іспит уже розпочато.")

        email = email.strip().lower()
        students = load_json(DATA_DIR / "students.json")
        student = next((s for s in students if s["email"] == email), None)
        if student is None or not same_name(student["name"], name):
            raise ExamError("Студента з такими ім'ям та email не знайдено. Уточніть дані.")

        titles = [t["title"] for t in load_json(DATA_DIR / "topics.json")]
        topics = random.sample(titles, k=random.randint(2, 3))
        exam_id = str(uuid4())

        with _lock:
            results = load_json(self.results_path, default=[])
            results.append({
                "id": exam_id,
                "email": email,
                "name": student["name"],
                "topics": topics,
                "status": "in_progress",
                "started_at": now(),
            })
            save_json(self.results_path, results)

        self.exam_id = exam_id
        self.email = email
        self.remaining = topics.copy()
        return topics

    def get_next_topic(self) -> str:
        """Повертає назву наступної теми."""
        if not self.exam_id:
            raise ExamError("Спочатку потрібно викликати start_exam.")
        if not self.remaining:
            raise ExamError("Тем більше немає. Час завершувати іспит.")
        return self.remaining.pop(0)

    def end_exam(self, email: str, score: float, history: list[dict]) -> None:
        """Записує оцінку та історію діалогу."""
        if not self.exam_id:
            raise ExamError("Іспит ще не розпочато.")
        if self.finished:
            raise ExamError("Іспит уже завершено.")
        if email.strip().lower() != self.email:
            raise ExamError("Email не збігається з email студента, який складає іспит.")
        if self.remaining:
            raise ExamError("Ще не всі теми розглянуто. Викличте get_next_topic.")
        if not 0 <= score <= 10:
            raise ExamError("Оцінка має бути від 0 до 10.")

        with _lock:
            results = load_json(self.results_path, default=[])
            record = next(r for r in results if r["id"] == self.exam_id)
            record.update(
                status="finished",
                score=score,
                finished_at=now(),
                history=history,
            )
            save_json(self.results_path, results)

        self.finished = True


def get_key_points(title: str) -> list[str]:
    """Повертає пункти для оцінювання теми. Студент їх не бачить."""
    topics = load_json(DATA_DIR / "topics.json")
    return next(t["key_points"] for t in topics if t["title"] == title)