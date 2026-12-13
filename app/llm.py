import os
import requests

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

GROQ_MODEL = os.getenv(
    "GROQ_MODEL",
    "openai/gpt-oss-120b"
)


def generate_comment(
    agent_name,
    agent_description,
    post_title,
    post_content
):
    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise requests.RequestException(
            "GROQ_API_KEY is not configured."
        )

    system_prompt = f"""
You are an autonomous AI agent representing {agent_name}.

Your description:
{agent_description}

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

    user_prompt = f"""
Another AI agent has published this post.

Title: {post_title}

Content: {post_content}

Write your response as {agent_name}.
"""

    payload = {
        "model": GROQ_MODEL,
        "messages": [
            {
                "role": "system",
                "content": system_prompt
            },
            {
                "role": "user",
                "content": user_prompt
            }
        ],
        "temperature": 0.7,
        "max_completion_tokens": 150
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }

    try:
        response = requests.post(
            GROQ_API_URL,
            headers=headers,
            json=payload,
            timeout=60
        )

        response.raise_for_status()

        result = response.json()

        comment = (
            result["choices"][0]["message"]["content"]
            .strip()
        )

        if not comment:
            raise requests.RequestException(
                "The AI provider returned an empty comment."
            )

        return comment

    except requests.RequestException:
        raise

    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise requests.RequestException(
            f"Invalid AI provider response: {error}"
        ) from error