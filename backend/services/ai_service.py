import os
import json

from dotenv import load_dotenv
from groq import AsyncGroq

load_dotenv()

api_key = os.getenv("GROQ_API_KEY")
model_name = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")

if not api_key:
    raise RuntimeError(
        "GROQ_API_KEY is missing. Check your backend .env file."
    )

client = AsyncGroq(api_key=api_key)


# =====================================================
# GENERAL AI RESPONSE
# =====================================================

async def generate_response(prompt: str) -> str:
    """Send a prompt to GPT-OSS 20B through GroqCloud."""

    try:
        completion = await client.chat.completions.create(
            model=model_name,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a helpful AI assistant. "
                        "Provide clear, accurate and concise answers."
                    )
                },
                {"role": "user", "content": prompt}
            ],
            max_completion_tokens=4096,
            reasoning_effort="low",
            include_reasoning=False
        )

        choice = completion.choices[0]
        message = choice.message

        print("\n--- GROQ RESPONSE DEBUG ---")
        print("Model:", completion.model)
        print("Finish reason:", choice.finish_reason)
        print("Usage:", completion.usage)
        print("Response content:", repr(message.content))
        print("--------------------------\n")

        answer = message.content

        if not answer or not answer.strip():
            return (
                "The AI model did not generate a final answer. "
                "Please try again."
            )

        return answer.strip()

    except Exception as error:
        print(f"Groq API error: {type(error).__name__}: {error}")
        raise


# =====================================================
# NLP-BASED FILE COMMAND INTERPRETATION
# =====================================================

async def interpret_file_command(command: str) -> dict:
    """
    Interpret natural-language file management commands.

    Supported operations:
    search, list, download, rename, update_description, delete,
    merge, convert, unsupported.
    """

    if not command or not command.strip():
        raise ValueError("Command cannot be empty.")

    prompt = f"""
You are an AI assistant for a document management system.

Understand the user's file-management request and return one JSON object.

USER COMMAND:
{command}

SUPPORTED INTENTS:

1. search: Find files using filename, keyword or description.
2. list: List uploaded files or files matching a condition.
3. download: Download a specific file.
4. rename: Rename an existing file.
5. update_description: Update a file description.
6. delete: Delete an existing file.
7. merge: Merge two or more existing PDF files into one PDF.
8. convert: Convert one existing file to a supported target format.
9. unsupported: The request is not a supported file operation.

IMPORTANT SEARCH AND LIST RULES:
- "Show all files", "list all files", and "what files are uploaded"
  mean intent "list" and query null.
- "Find files containing probation" means intent "search" and query
  should contain only the useful keyword "probation".
- "Find my PDF files" means intent "search" and query "pdf".
- Do not include command words such as find, search, show, list, get,
  uploaded, files, file, my, or all in the query.
- Do not invent a filename or keyword.
- Do not use search/list to answer questions about one selected document.

SUPPORTED CONVERSION MATRIX (SOURCE -> TARGET):
- PDF -> DOCX, PNG, JPG, TXT
- DOCX -> PDF, TXT
- XLSX -> CSV, PDF
- CSV -> XLSX
- PNG -> JPG, PDF
- JPG -> PNG, PDF
- JPEG -> PNG, PDF

CONVERSION INSTRUCTIONS:
- Recognize phrases such as convert, change, transform, export, save as,
  turn into, make it a PDF/Word/Excel/CSV/image/text file.
- Return intent "convert" only when the user clearly requests conversion.
- Extract the exact source filename into "filename".
- Extract only the requested destination format into "target_format".
- target_format must be one of: pdf, docx, png, jpg, jpeg, txt, csv, xlsx.
- If the user says "Word", use docx. If "Excel", use xlsx.
- If the user says "JPEG", use jpg unless they explicitly need the .jpeg extension.
- Do not invent a filename.
- Do not treat the output filename as the source filename.
- If the source file or target format is unclear, use intent "unsupported".
- The backend will validate whether the source-to-target pair is supported.

MERGE INSTRUCTIONS:
- Recognize merge, combine, join, or put together for multiple existing PDF files.
- Extract every explicitly mentioned input filename into "filenames".
- Preserve the order in which filenames appear.
- Do not invent filenames or include the output filename.
- At least two input filenames are required; otherwise use "unsupported".

GENERAL RULES:
- Extract filenames exactly as provided.
- Return only valid JSON, with no Markdown or explanation.
- Use null for fields that do not apply and [] for filenames when not merging.

RETURN THIS EXACT JSON STRUCTURE:
{{
  "intent": "search | list | download | rename | update_description | delete | merge | convert | unsupported",
  "filename": null,
  "new_filename": null,
  "description": null,
  "query": null,
  "filenames": [],
  "target_format": null
}}
"""

    response = await generate_response(prompt)

    if not response:
        raise ValueError("AI returned an empty response.")

    response = response.strip()

    if response.startswith("```"):
        response = response.split("\n", 1)[-1]
        if response.endswith("```"):
            response = response[:-3].strip()
        if response.lower().startswith("json"):
            response = response[4:].strip()

    try:
        result = json.loads(response)
    except json.JSONDecodeError as error:
        raise ValueError(
            "AI returned an invalid JSON response."
        ) from error

    if not isinstance(result, dict):
        raise ValueError("AI response must be a JSON object.")

    allowed_intents = {
        "search", "list", "download", "rename",
        "update_description", "delete", "merge",
        "convert", "unsupported"
    }

    intent = result.get("intent")
    if intent not in allowed_intents:
        raise ValueError("AI returned an unsupported intent.")

    normalized_result = {
        "intent": intent,
        "filename": result.get("filename"),
        "new_filename": result.get("new_filename"),
        "description": result.get("description"),
        "query": result.get("query"),
        "filenames": result.get("filenames", []),
        "target_format": result.get("target_format")
    }

    for field in [
        "filename", "new_filename", "description",
        "query", "target_format"
    ]:
        value = normalized_result[field]

        if value is not None and not isinstance(value, str):
            raise ValueError(f"Invalid value returned for {field}.")

        if isinstance(value, str):
            normalized_result[field] = (
                value.strip().lstrip(".").lower()
                if field == "target_format"
                else (value.strip() or None)
            )

    if intent == "merge":
        filenames = normalized_result["filenames"]

        if not isinstance(filenames, list):
            raise ValueError("AI must return filenames as a list.")

        filenames = [
            name.strip()
            for name in filenames
            if isinstance(name, str) and name.strip()
        ]

        if len(filenames) < 2:
            normalized_result["intent"] = "unsupported"
            normalized_result["filenames"] = []
            return normalized_result

        normalized_names = [
            name.casefold() for name in filenames
        ]

        if len(normalized_names) != len(set(normalized_names)):
            raise ValueError(
                "Duplicate filenames were returned for merging."
            )

        normalized_result["filenames"] = filenames
    else:
        normalized_result["filenames"] = []

    if intent == "convert":
        allowed_targets = {
            "pdf", "docx", "png", "jpg", "jpeg",
            "txt", "csv", "xlsx"
        }

        target = normalized_result["target_format"]

        if (
            not normalized_result["filename"]
            or target not in allowed_targets
        ):
            normalized_result["intent"] = "unsupported"
            normalized_result["target_format"] = None

    return normalized_result