from pathlib import Path

from src.llm.media import encode_image_to_data_uri


def build_messages(
    user_text: str,
    system_prompt: str = "",
    history: list[dict] | None = None,
    image_path: str | Path | None = None,
) -> list[dict]:
    messages: list[dict] = []
    if system_prompt.strip():
        messages.append({"role": "system", "content": system_prompt})

    if history:
        messages.extend(history)

    if image_path is not None:
        data_uri = encode_image_to_data_uri(image_path)
        messages.append(
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_text},
                    {"type": "image_url", "image_url": {"url": data_uri}},
                ],
            }
        )
    else:
        messages.append({"role": "user", "content": user_text})

    return messages