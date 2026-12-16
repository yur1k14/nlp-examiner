import json
import os

import gradio as gr
from dotenv import load_dotenv
from openai import APIConnectionError, InternalServerError, OpenAI, OpenAIError, RateLimitError

from agent import ExamAgent
from tools import DATA_DIR

load_dotenv()
BASE_URL = os.getenv("LLM_BASE_URL") or "https://generativelanguage.googleapis.com/v1beta/openai/"
MODEL = os.getenv("LLM_MODEL") or "gemini-3.5-flash-lite"

DESCRIPTION = """
# 🎓 AI-екзаменатор з NLP

Агент проводить усний іспит: ставить запитання за 2-3 випадковими темами,
уточнює неповні відповіді, а наприкінці показує оцінку та відгук.

**Як почати:** вставте API-ключ Gemini, а потім напишіть у чат ім'я та email студента.
"""

students = json.loads((DATA_DIR / "students.json").read_text(encoding="utf-8"))
STUDENTS = "\n".join(f"- {s['name']}, {s['email']}" for s in students)


def to_chat(agent: ExamAgent) -> list[dict]:
    """Перетворює історію іспиту на формат чату. Виклики функцій не показуємо."""
    roles = {"system": "assistant", "user": "user"}
    return [
        {"role": roles[m["role"]], "content": m["content"]}
        for m in agent.history
        if m["role"] in roles
    ]


def view(agent: ExamAgent, text: str = "", busy: bool = False):
    """Повертає новий стан усіх елементів інтерфейсу."""
    can_write = not busy and not agent.tools.finished
    return (
        agent,
        to_chat(agent),
        gr.Textbox(value=text, interactive=can_write),
        gr.Button(interactive=can_write),
        gr.Button(visible=agent.awaiting_reply and not busy),
    )


def new_exam():
    return view(ExamAgent(client=None, model=MODEL))


def add_message(text: str, api_key: str, agent: ExamAgent):
    """Крок 1: одразу показує повідомлення студента."""
    if not api_key.strip():
        gr.Warning("Спочатку вставте API-ключ.")
        return view(agent, text)
    if not text.strip():
        return view(agent)
    agent.add_student_message(text.strip())
    return view(agent, busy=True)


def get_reply(api_key: str, agent: ExamAgent):
    """Крок 2: отримує відповідь екзаменатора."""
    if not agent.awaiting_reply:
        return [gr.skip()] * 5  # відповідати нема на що, інтерфейс не змінюємо
    if not api_key.strip():
        gr.Warning("Спочатку вставте API-ключ.")
        return view(agent)

    agent.client = OpenAI(api_key=api_key.strip(), base_url=BASE_URL, timeout=60, max_retries=1)
    try:
        agent.reply()
    except RateLimitError:
        gr.Warning("Вичерпано ліміт запитів. Зачекайте хвилину й натисніть «Повторити».")
    except (APIConnectionError, InternalServerError):
        gr.Warning("Модель зараз недоступна. Зачекайте трохи й натисніть «Повторити».")
    except OpenAIError as e:
        print(f"Помилка API: {type(e).__name__}, код {getattr(e, 'status_code', '-')}")
        gr.Warning("Помилка API. Перевірте ключ і натисніть «Повторити».")
    return view(agent)


with gr.Blocks(title="AI-екзаменатор з NLP") as demo:
    agent = gr.State(None)

    gr.Markdown(DESCRIPTION)
    api_key = gr.Textbox(
        label="API-ключ Gemini",
        type="password",
        placeholder="Вставте ключ",
        info="Ключ використовується лише для запитів до моделі й не зберігається.",
    )
    with gr.Accordion("Тестові студенти", open=False):
        gr.Markdown(STUDENTS)

    chatbot = gr.Chatbot(label="Іспит", height=480, buttons=["copy"])
    with gr.Row():
        message = gr.Textbox(
            show_label=False, placeholder="Ваша відповідь...", lines=1, max_lines=6, scale=5
        )
        send = gr.Button("Надіслати", variant="primary", scale=1)
    retry = gr.Button("Повторити", visible=False)
    restart = gr.Button("Почати заново")

    outputs = [agent, chatbot, message, send, retry]
    demo.load(new_exam, outputs=outputs)

    added = gr.on(
        [send.click, message.submit], add_message, [message, api_key, agent], outputs
    )
    answered = added.then(get_reply, [api_key, agent], outputs)
    retried = retry.click(get_reply, [api_key, agent], outputs)
    gr.on(
        [restart.click, chatbot.clear], new_exam, outputs=outputs, cancels=[answered, retried]
    )

demo.queue(default_concurrency_limit=10)

if __name__ == "__main__":
    demo.launch(run_history=False, footer_links=["gradio", "settings"])