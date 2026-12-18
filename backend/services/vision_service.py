
import os
import base64
import mimetypes
import logging
from io import BytesIO

from PIL import Image

from services.ai_service import client

logger = logging.getLogger(__name__)

VISION_MODEL = os.getenv(
    "GROQ_VISION_MODEL",
    "qwen/qwen3.8-27b"
)

ALLOWED_IMAGE_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp"
}

MAX_IMAGE_SIZE = 10 * 1024 * 1024


async def analyze_image(file_path: str, question: str) -> str:
    """
    Analyze JPEG, PNG, WEBP and PPM images using
    the configured Groq-hosted vision model.

    PPM images are converted to JPEG before analysis.
    """

    if not os.path.isfile(file_path):
        raise FileNotFoundError("Image file not found.")

    file_size = os.path.getsize(file_path)

    if file_size == 0:
        raise ValueError("The image file is empty.")

    if file_size > MAX_IMAGE_SIZE:
        raise ValueError(
            "Image size must not exceed 10 MB."
        )

    extension = os.path.splitext(file_path)[1].lower()

    mime_type, _ = mimetypes.guess_type(file_path)

    # Convert PPM/PGM/PBM to JPEG
    if extension in {".ppm", ".pgm", ".pbm"}:

        try:
            with Image.open(file_path) as image:

                image = image.convert("RGB")

                buffer = BytesIO()

                image.save(
                    buffer,
                    format="JPEG",
                    quality=85
                )

                image_bytes = buffer.getvalue()

            mime_type = "image/jpeg"

        except Exception as exc:

            raise ValueError(
                "Unable to read or convert the PPM image."
            ) from exc

    else:

        if mime_type not in ALLOWED_IMAGE_TYPES:
            raise ValueError(
                f"Unsupported image format: {extension}"
            )

        with open(file_path, "rb") as image_file:
            image_bytes = image_file.read()

    # Validate converted image size too
    if len(image_bytes) > MAX_IMAGE_SIZE:
        raise ValueError(
            "Processed image size must not exceed 10 MB."
        )

    encoded_image = base64.b64encode(
        image_bytes
    ).decode("utf-8")

    image_url = (
        f"data:{mime_type};base64,{encoded_image}"
    )

    logger.info(
        "[VISION] Sending image to model: %s",
        VISION_MODEL
    )

    try:

        completion = await client.chat.completions.create(
            model=VISION_MODEL,

            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an intelligent image analysis assistant. "
                        "Analyze the image carefully and answer questions "
                        "based only on visible information. "
                        "Describe objects, people, scenes, diagrams, "
                        "charts and other relevant visual elements. "
                        "If text is visible, transcribe it accurately. "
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

        result = (
            completion.choices[0].message.content or ""
        ).strip()

        if not result:
            raise ValueError(
                "Vision model returned an empty response."
            )

        logger.info(
            "[VISION] Image analysis completed successfully."
        )

        return result

    except Exception:

        logger.exception(
            "[VISION ERROR] Image analysis failed."
        )

        raise
