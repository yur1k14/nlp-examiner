import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(
    api_key=os.environ["LLM_API_KEY"],
    base_url=os.environ["LLM_BASE_URL"],
)
model = os.getenv("LLM_MODEL")

if not model:
    print("Доступні моделі:")
    for m in client.models.list():
        print(" ", m.id.removeprefix("models/"))
    raise SystemExit("Оберіть модель і впишіть її в LLM_MODEL у файлі .env")

# Опис функції, яку модель може попросити викликати
tools = [{
    "type": "function",
    "function": {
        "name": "get_next_topic",
        "description": "Повертає наступну тему іспиту",
        "parameters": {"type": "object", "properties": {}},
    },
}]

response = client.chat.completions.create(
    model=model,
    messages=[{"role": "user", "content": "Отримай наступну тему іспиту."}],
    tools=tools,
)

message = response.choices[0].message
print("Модель:", model)
print("Текст:", message.content)
print("Виклики функцій:", [c.function.name for c in message.tool_calls or []])