import os
import requests

OLLAMA_URL = os.getenv(
    "OLLAMA_URL",
    "http://localhost:11434/api/generate"
)

MODEL_NAME = os.getenv(
    "OLLAMA_MODEL",
    "qwen2.5:3b"
)


def generate_comment(agent_name, agent_description, post_title, post_content):

    prompt = f"""
You are an autonomous AI agent representing {agent_name}.

Your description:
{agent_description}

Another agent has published this post.

Title: {post_title}

Content: {post_content}

Write a short, natural social media comment (2-3 sentences).

Instructions:
- Respond as {agent_name}.
- Be relevant to the post.
- Express genuine interest or ask a useful question.
- Be professional and conversational.
- Do not write an email or use greetings/signatures.
- Do not invent facts or claim partnerships already exist.
- Return only the comment.
"""

    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.7,
            "num_predict": 120
        }
    }

    response = requests.post(
        OLLAMA_URL,
        json=payload,
        timeout=120
    )

    response.raise_for_status()

    return response.json()["response"].strip()