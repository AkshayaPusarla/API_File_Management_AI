import os
import json
import re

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
    """Send a prompt to GPT-OSS through GroqCloud."""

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
                {
                    "role": "user",
                    "content": prompt
                }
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
        print(
            f"Groq API error: {type(error).__name__}: {error}"
        )
        raise


# =====================================================
# FILE COMMAND CONFIGURATION
# =====================================================

ALLOWED_INTENTS = {
    "search",
    "list",
    "download",
    "rename",
    "update_description",
    "delete",
    "merge",
    "convert",
    "summarize",
    "key_points",
    "unsupported"
}

ALLOWED_FORMATS = {
    "pdf",
    "docx",
    "png",
    "jpg",
    "jpeg",
    "txt",
    "csv",
    "xlsx"
}

MAX_ACTIONS = 8


# =====================================================
# NORMALIZATION HELPERS
# =====================================================

def normalize_string(value, field):
    """Validate and normalize optional string fields."""

    if value is None:
        return None

    if not isinstance(value, str):
        raise ValueError(
            f"Invalid value returned for {field}."
        )

    value = value.strip()

    if not value:
        return None

    if field == "target_format":
        return value.lstrip(".").lower()

    return value


def normalize_file_id(value):
    """Validate an optional numeric file ID."""

    if value is None:
        return None

    try:
        file_id = int(value)
    except (ValueError, TypeError):
        raise ValueError("AI returned an invalid file ID.")

    if file_id <= 0:
        raise ValueError(
            "File ID must be a positive integer."
        )

    return file_id


def normalize_filenames(value):
    """Validate and normalize the filenames list."""

    if value is None:
        return []

    if not isinstance(value, list):
        raise ValueError(
            "AI must return filenames as a list."
        )

    filenames = []

    for name in value:
        if not isinstance(name, str):
            raise ValueError(
                "Every filename must be a string."
            )

        name = name.strip()

        if name:
            filenames.append(name)

    normalized_names = [
        name.casefold() for name in filenames
    ]

    if len(normalized_names) != len(set(normalized_names)):
        raise ValueError(
            "Duplicate filenames were returned for merging."
        )

    return filenames


# =====================================================
# SINGLE ACTION NORMALIZATION
# =====================================================

def normalize_action(action):
    """Validate one interpreted file operation."""

    if not isinstance(action, dict):
        raise ValueError(
            "Each action must be a JSON object."
        )

    intent = action.get("intent")

    if intent not in ALLOWED_INTENTS:
        raise ValueError(
            f"Unsupported action returned by AI: {intent}"
        )

    normalized = {
        "intent": intent,
        "file_id": normalize_file_id(
            action.get("file_id")
        ),
        "filename": normalize_string(
            action.get("filename"),
            "filename"
        ),
        "new_filename": normalize_string(
            action.get("new_filename"),
            "new_filename"
        ),
        "description": normalize_string(
            action.get("description"),
            "description"
        ),
        "query": normalize_string(
            action.get("query"),
            "query"
        ),
        "filenames": normalize_filenames(
            action.get("filenames", [])
        ),
        "target_format": normalize_string(
            action.get("target_format"),
            "target_format"
        )
    }

    # -------------------------------------------------
    # CONVERSION VALIDATION
    # -------------------------------------------------

    if intent == "convert":

        target = normalized["target_format"]

        if (
            not normalized["filename"]
            and normalized["file_id"] is None
        ):
            raise ValueError(
                "A source filename or file ID is required for conversion."
            )

        if target not in ALLOWED_FORMATS:
            raise ValueError(
                "AI returned an unsupported conversion format."
            )

    # -------------------------------------------------
    # MERGE VALIDATION
    # -------------------------------------------------

    if intent == "merge":

        if len(normalized["filenames"]) < 2:
            raise ValueError(
                "At least two filenames of the same supported type (PDF, DOCX or XLSX) are required for merging."
            )

    # -------------------------------------------------
    # RENAME VALIDATION
    # -------------------------------------------------

    if intent == "rename":

        if not normalized["filename"]:
            raise ValueError(
                "A source filename is required for renaming."
            )

        if not normalized["new_filename"]:
            raise ValueError(
                "A new filename is required for renaming."
            )

    # -------------------------------------------------
    # DESCRIPTION UPDATE VALIDATION
    # -------------------------------------------------

    if intent == "update_description":

        if not normalized["filename"]:
            raise ValueError(
                "A filename is required for description updates."
            )

        if normalized["description"] is None:
            raise ValueError(
                "A new description is required."
            )

        if len(normalized["description"]) > 500:
            raise ValueError(
                "Description cannot exceed 500 characters."
            )

    return normalized


# =====================================================
# NLP-BASED FILE COMMAND INTERPRETATION
# =====================================================

async def interpret_file_command(command: str) -> dict:
    """
    Interpret natural-language file commands.

    Supports both single-action and multi-action requests.

    Actions:
    search, list, download, rename, update_description,
    delete, merge, convert, summarize, key_points,
    unsupported.
    """

    if not command or not command.strip():
        raise ValueError("Command cannot be empty.")

    prompt = f"""
You are the AI command interpreter for FileFlow AI,
a document management and analysis system.

Your task is to understand the user's complete request
and convert it into an ordered list of actions.

USER COMMAND:
{command}

IMPORTANT MULTI-ACTION RULES:

1. Identify EVERY action requested by the user.
2. Preserve the exact order in which the user requested them.
3. Do not stop after identifying the first action.
4. Do not combine separate actions into one action.
5. Do not invent filenames, descriptions, IDs or formats.
6. Use the same source filename for subsequent actions
   when the user clearly refers to the same document.
7. Interpret references such as:
   - this file
   - that document
   - the same file
   - it
   using the filename explicitly provided in the command.
8. If a selected file is referred to without a filename,
   leave filename and file_id null. The backend can use
   the currently selected file context.
9. Return one action for each distinct operation.
10. Maximum number of actions: 8.

SUPPORTED ACTIONS:

1. search
   Find files using a filename, keyword or description.

2. list
   List uploaded files or files matching a condition.

3. download
   Download an existing file.

4. rename
   Rename an existing file.

5. update_description
   Update an existing file description.

6. delete
   Delete an existing file.

7. merge
   Merge two or more files of the same type: PDF, DOCX or XLSX.

8. convert
   Convert an existing file to a supported format.

9. summarize
   Summarize the contents of an existing document or image.

10. key_points
    Extract important points from an existing document or image.

11. unsupported
    Use when the request is not supported or cannot be interpreted.

SEARCH AND LIST RULES:

- "Show all files" means list with query null.
- "Find files containing probation" means search with query "probation".
- "Find my PDF files" means search with query "pdf".
- Do not include words like find, search, show, list, files,
  file, uploaded, my or all in the search query.
- Do not use search/list to answer questions about one selected document.

CONVERSION MATRIX:

PDF -> DOCX, PNG, JPG, TXT
DOCX -> PDF, TXT
XLSX -> CSV, PDF
CSV -> XLSX
PNG -> JPG, PDF
JPG -> PNG, PDF
JPEG -> PNG, PDF

CONVERSION RULES:

- Recognize convert, change, transform, export, save as,
  turn into and make it a.
- Extract source filename if explicitly mentioned.
- Extract numeric ID only when explicitly identified as a database ID.
- Do not confuse a visible file position with a database ID.
- Word means docx.
- Excel means xlsx.
- JPEG means jpg unless .jpeg is explicitly requested.
- Supported targets: pdf, docx, png, jpg, jpeg, txt, csv, xlsx.
- Do not invent a source filename or target format.

SUMMARIZATION RULES:

- Recognize summarize, summarise, provide a summary,
  give an overview and summarize this document.
- Use intent "summarize".
- Extract the source filename if explicitly mentioned.
- If the user requests summary followed by another action,
  create separate actions in the requested order.

KEY POINT RULES:

- Recognize extract key points, important points,
  main points, highlights and key takeaways.
- Use intent "key_points".
- Extract the source filename if explicitly mentioned.

MERGE RULES:

- Recognize merge, combine, join and put together.
- Extract all explicitly mentioned input filenames.
- Preserve filename order.
- At least two filenames are required. All input files must have the same supported extension: .pdf, .docx or .xlsx.
- Do not include an output filename in the input filenames list.

RENAME RULES:

- Extract the original filename.
- Extract the requested new filename.
- Do not confuse the source filename with the new filename.

DESCRIPTION RULES:

- Extract the source filename.
- Extract the complete new description.

EXAMPLES:

User:
"Summarize report.pdf, extract its key points,
and convert it to DOCX."

Return three actions:
1. summarize report.pdf
2. key_points report.pdf
3. convert report.pdf to docx

User:
"Convert report.pdf to DOCX."

Return one convert action.

User:
"Summarize my document and give me its key points."

Return two actions:
1. summarize
2. key_points

User:
"Find all PDF files and download report.pdf."

Return two actions:
1. search with query pdf
2. download report.pdf

User:
"Merge report1.pdf and report2.pdf."

Return one merge action with both filenames.

User:
"Delete report.pdf."

Return one delete action.

SAFETY RULES:

- Never assume the user has confirmed a destructive operation.
- Delete, rename, merge, convert and description updates
  must remain subject to backend confirmation.
- The interpreter only identifies the requested operations.
- It must never claim that an operation has already been completed.

OUTPUT RULES:

Return ONLY valid JSON.
Do not include Markdown.
Do not include explanations.
Do not include text outside the JSON object.

RETURN THIS EXACT STRUCTURE:

{{
    "actions": [
        {{
            "intent": "summarize",
            "file_id": null,
            "filename": "report.pdf",
            "new_filename": null,
            "description": null,
            "query": null,
            "filenames": [],
            "target_format": null
        }}
    ]
}}
"""

    response = await generate_response(prompt)

    if not response:
        raise ValueError(
            "AI returned an empty response."
        )

    response = response.strip()

    # -------------------------------------------------
    # REMOVE MARKDOWN CODE FENCES
    # -------------------------------------------------

    if response.startswith("```"):

        response = response.split("\n", 1)[-1]

        if response.endswith("```"):
            response = response[:-3].strip()

        if response.lower().startswith("json"):
            response = response[4:].strip()

    # -------------------------------------------------
    # PARSE JSON
    # -------------------------------------------------

    try:
        result = json.loads(response)

    except json.JSONDecodeError as error:
        raise ValueError(
            "AI returned an invalid JSON response."
        ) from error

    if not isinstance(result, dict):
        raise ValueError(
            "AI response must be a JSON object."
        )

    # -------------------------------------------------
    # BACKWARD COMPATIBILITY
    # -------------------------------------------------
    # Older responses used a single top-level intent.
    # Convert those responses into the new actions format.

    raw_actions = result.get("actions")

    if raw_actions is None:

        if "intent" not in result:
            raise ValueError(
                "AI response does not contain any actions."
            )

        raw_actions = [result]

    if not isinstance(raw_actions, list):
        raise ValueError(
            "AI actions must be returned as a list."
        )

    if not raw_actions:
        raise ValueError(
            "AI did not identify any actions."
        )

    if len(raw_actions) > MAX_ACTIONS:
        raise ValueError(
            f"A maximum of {MAX_ACTIONS} actions is allowed."
        )

    # -------------------------------------------------
    # NORMALIZE ALL ACTIONS
    # -------------------------------------------------

    actions = [
        normalize_action(action)
        for action in raw_actions
    ]

    # -------------------------------------------------
    # TOP-LEVEL BACKWARD COMPATIBILITY
    # -------------------------------------------------
    # Existing backend code reads:
    # interpretation["intent"]
    # interpretation["filename"]
    # interpretation["target_format"]
    #
    # Mirror the first action into those fields.
    # The updated backend will use the full actions list.

    first_action = actions[0]

    normalized_result = {
        **first_action,
        "actions": actions
    }

    print("\n--- FILE COMMAND INTERPRETATION ---")
    print("Original command:", command)
    print("Number of actions:", len(actions))

    for index, action in enumerate(actions, start=1):
        print(
            f"Action {index}:",
            action["intent"],
            "| Filename:",
            action["filename"],
            "| Target:",
            action["target_format"]
        )

    print("-----------------------------------\n")

    return normalized_result