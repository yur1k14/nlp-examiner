import json

from prompts import GREETING, SYSTEM_PROMPT
from tools import ExamError, ExamTools, get_key_points, now

MAX_STEPS = 6  # найбільше звернень до моделі на одне повідомлення студента


def tool_schema(name: str, description: str, properties: dict) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": list(properties),
            },
        },
    }


TOOLS = [
    tool_schema(
        "start_exam",
        "Починає іспит і повертає список тем. Викликай, коли студент назвав ім'я та email.",
        {
            "email": {"type": "string", "description": "Email студента"},
            "name": {"type": "string", "description": "Ім'я та прізвище студента"},
        },
    ),
    tool_schema(
        "get_next_topic",
        "Повертає наступну тему та пункти для оцінювання. "
        "Викликай після start_exam і щоразу, коли поточну тему завершено.",
        {},
    ),
    tool_schema(
        "end_exam",
        "Завершує іспит, показує студентові оцінку й відгук і зберігає результат. "
        "Викликай, коли всі теми обговорено.",
        {
            "email": {"type": "string", "description": "Email студента"},
            "topic_scores": {
                "type": "array",
                "description": "Оцінка кожної теми іспиту",
                "items": {
                    "type": "object",
                    "properties": {
                        "topic": {"type": "string", "description": "Точна назва теми"},
                        "comment": {
                            "type": "string",
                            "description": "Звернення до студента на «ви»: що розкрито і чого бракує, 1-2 речення",
                        },
                        "score": {"type": "number", "description": "Оцінка від 0 до 10"},
                    },
                    "required": ["topic", "comment", "score"],
                },
            },
            "feedback": {
                "type": "string",
                "description": "Загальний відгук на «ви»: що було добре і над чим попрацювати",
            },
        },
    ),
]


def make_message(role: str, content: str) -> dict:
    return {"role": role, "content": content, "datetime": now()}


class ExamAgent:
    """Агент, який проводить один іспит з одним студентом."""

    def __init__(self, client, model: str, tools: ExamTools | None = None):
        self.client = client
        self.model = model
        self.tools = tools or ExamTools()
        # messages надсилаємо моделі, history зберігаємо в результатах іспиту
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        self.history = [make_message("system", GREETING)]
        self.topics = []
        self.topic_given = False
        self.final_reply = ""
        self.awaiting_reply = False  # чи є повідомлення студента без відповіді

    def send(self, text: str) -> str:
        """Приймає повідомлення студента і повертає відповідь екзаменатора."""
        self.add_student_message(text)
        return self.reply()

    def add_student_message(self, text: str) -> None:
        # Прибираємо пошкоджені символи, які може лишити термінал
        text = text.encode("utf-8", errors="ignore").decode("utf-8")
        self.messages.append({"role": "user", "content": text})
        self.history.append(make_message("user", text))
        self.topic_given = False
        self.awaiting_reply = True

    def reply(self) -> str:
        """Формує відповідь. Після помилки API метод можна викликати ще раз."""
        if self.tools.finished:
            return "Іспит уже завершено. Щоб скласти ще раз, почніть новий."

        tool_choice = "auto"
        for _ in range(MAX_STEPS):
            response = self.client.chat.completions.create(
                model=self.model,
                messages=self.messages,
                tools=TOOLS,
                tool_choice=tool_choice,
                reasoning_effort="low",
            )
            message = response.choices[0].message
            tool_choice = "auto"

            # Модель відповіла текстом: повертаємо його студентові
            if not message.tool_calls:
                if not message.content:
                    continue
                if self.forgot_next_topic(message.content):
                    tool_choice = "required"  # наступна відповідь має викликати функцію
                    continue
                self.messages.append(message.model_dump(exclude_none=True))
                self.history.append(make_message("system", message.content))
                self.awaiting_reply = False
                return message.content

            # Модель просить викликати функції: виконуємо і повертаємо результати
            self.messages.append(message.model_dump(exclude_none=True))
            for call in message.tool_calls:
                result = self.run_tool(call.function.name, call.function.arguments)
                self.messages.append({
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(result, ensure_ascii=False),
                })

            if self.tools.finished:
                self.awaiting_reply = False
                return self.final_reply

        reply = "Не вдалося сформувати відповідь. Напишіть, будь ласка, ще раз."
        self.history.append(make_message("system", reply))
        self.awaiting_reply = False
        return reply

    def run_tool(self, name: str, raw_args: str) -> dict:
        """Виконує функцію. Помилку повертає моделі, щоб та могла виправитися."""
        try:
            args = json.loads(raw_args or "{}")

            if name == "start_exam":
                self.topics = self.tools.start_exam(str(args["email"]), str(args["name"]))
                result = {"topics": self.topics}
            elif name == "get_next_topic":
                self.check_topic_discussed()
                topic = self.tools.get_next_topic()
                self.topic_given = True
                result = {"topic": topic, "key_points": get_key_points(topic)}
            elif name == "end_exam":
                self.check_topic_discussed()
                return self.finish(args)
            else:
                raise ExamError(f"Невідома функція: {name}")
        except ExamError as e:
            result = {"error": str(e)}
        except (KeyError, TypeError, ValueError) as e:
            result = {"error": f"Неправильні аргументи: {e!r}"}

        self.history.append(self.tool_message(name, raw_args, result))
        return result

    def forgot_next_topic(self, text: str) -> bool:
        """Модель оголосила перехід до нової теми, але не викликала функцію."""
        text = text.lower()
        announced = "перейд" in text and ("наступн" in text or "останн" in text)
        return announced and bool(self.topics) and not self.topic_given

    def check_topic_discussed(self) -> None:
        """Не дає пропустити тему, на яку студент ще не мав змоги відповісти."""
        if self.topic_given:
            raise ExamError("Спочатку постав студентові запитання за поточною темою.")

    def finish(self, args: dict) -> dict:
        """Обчислює оцінку, додає до історії результат і зберігає іспит."""
        email = str(args["email"])
        items = {item["topic"]: item for item in args["topic_scores"]}
        if set(items) != set(self.topics):
            raise ExamError(f"Потрібна оцінка для кожної з тем: {self.topics}")

        scores = [float(items[topic]["score"]) for topic in self.topics]
        if not all(0 <= s <= 10 for s in scores):
            raise ExamError("Оцінка кожної теми має бути від 0 до 10.")
        score = round(sum(scores) / len(scores), 1)

        lines = [
            f"- **{topic}**: {s:g}/10. {items[topic]['comment']}"
            for topic, s in zip(self.topics, scores)
        ]
        reply = "\n".join([
            f"**Іспит завершено. Оцінка: {score:g}/10**", "", *lines, "", args["feedback"],
        ])

        result = {"status": "saved", "score": score}
        call_args = json.dumps(
            {"email": email, "topic_scores": dict(zip(self.topics, scores))},
            ensure_ascii=False,
        )
        history = self.history + [
            make_message("system", reply),
            self.tool_message("end_exam", call_args, result),
        ]
        self.tools.end_exam(email, score, history)
        self.history = history
        self.final_reply = reply
        return result

    @staticmethod
    def tool_message(name: str, arguments: str, result: dict) -> dict:
        content = {"name": name, "arguments": arguments, "result": result}
        return make_message("tool_call", json.dumps(content, ensure_ascii=False))