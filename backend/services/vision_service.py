
import os
import base64
import mimetypes

from services.ai_service import client

VISION_MODEL = os.getenv(
    "GROQ_VISION_MODEL",
    "qwen/qwen3.8-27b"
)

ALLOWED_IMAGE_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp"
}


async def analyze_image(file_path: str, question: str) -> str:

    if not os.path.isfile(file_path):
        raise FileNotFoundError("Image file not found.")

    mime_type, _ = mimetypes.guess_type(file_path)

    if mime_type not in ALLOWED_IMAGE_TYPES:
        raise ValueError("Unsupported image format.")

    file_size = os.path.getsize(file_path)

    if file_size > 10 * 1024 * 1024:
        raise ValueError("Image size must not exceed 10 MB.")

    with open(file_path, "rb") as image_file:
        encoded_image = base64.b64encode(
            image_file.read()
        ).decode("utf-8")

    image_url = f"data:{mime_type};base64,{encoded_image}"

    completion = await client.chat.completions.create(
        model=VISION_MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are an intelligent image analysis assistant. "
                    "Analyze the image carefully and answer questions "
                    "based on visible information. "
                    "Do not invent details."
                )
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": question
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": image_url
                        }
                    }
                ]
            }
        ],
        max_completion_tokens=1024
    )

    return completion.choices[0].message.content or ""
