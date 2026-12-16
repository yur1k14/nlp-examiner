import os
import readline

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError

from agent import ExamAgent
from prompts import GREETING

load_dotenv()
client = OpenAI(
    api_key=os.environ["LLM_API_KEY"],
    base_url=os.environ["LLM_BASE_URL"],
    timeout=60,
    max_retries=1,
)
agent = ExamAgent(client, os.environ["LLM_MODEL"])

print(f"Екзаменатор: {GREETING}")
while not agent.tools.finished:
    text = input("\nВи: ").strip()
    if not text:
        continue
    if text == "/exit":
        break

    shown = len(agent.history)
    try:
        reply = agent.send(text)
    except OpenAIError as e:
        print(f"\n[Помилка API] {e}")
        continue

    for item in agent.history[shown:]:
        if item["role"] == "tool_call":
            print(f"  [функція] {item['content']}")
    print(f"\nЕкзаменатор: {reply}")