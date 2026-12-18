import os
import re
import secrets
import hashlib
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Literal
from sqlalchemy.orm import Session

from database import get_db
from model import FileModel, PendingFileOperation

from services.ai_service import (
    generate_response,
    interpret_file_command
)

from services.document_service import (
    summarize_document,
    extract_key_points
)

from services.document_qa_service import answer_document_question
from services.vision_service import analyze_image

import uuid
import mimetypes
from pathlib import Path

from services.merge_service import merge_files, MERGE_METADATA, SUPPORTED_MERGE_TYPES
from services.conversion_service import (
    SUPPORTED_CONVERSIONS,
    convert_file
)


router = APIRouter(
    prefix="/ai",
    tags=["AI Assistant"]
)


# =====================================================
# REQUEST MODELS
# =====================================================

class PromptRequest(BaseModel):
    prompt: str


class ConversationMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class DocumentQuestionRequest(BaseModel):
    question: str
    conversation_history: list[ConversationMessage] = Field(
        default_factory=list,
        max_length=10
    )


class ImageQuestionRequest(BaseModel):
    question: str


class FileCommandRequest(BaseModel):
    command: str
    selected_file_id: int | None = None


class ConfirmFileOperationRequest(BaseModel):
    confirmation_token: str


# =====================================================
# FILE SEARCH CONFIGURATION
# =====================================================

FILE_TYPE_EXTENSIONS = {
    "pdf": [".pdf"],
    "word": [".doc", ".docx", ".rtf"],
    "excel": [".xlsx", ".xls", ".xlsm", ".csv"],
    "spreadsheet": [".xlsx", ".xls", ".xlsm", ".csv"],
    "image": [".jpg", ".jpeg", ".png", ".gif", ".webp"],
    "text": [".txt", ".text", ".md", ".rst"],
    "zip": [".zip"],
    "archive": [".zip"]
}


# =====================================================
# FILE SEARCH HELPERS
# =====================================================

def get_file_extension(file):
    filename = file.original_filename or ""
    return os.path.splitext(filename)[1].lower()


def infer_file_type_from_command(command):
    """
    Identify an explicitly requested file type from the user's message.
    This provides a fallback when the AI interpreter omits the query.
    """

    normalized = command.casefold()

    type_aliases = {
        "pdf": ["pdf", "pdfs"],
        "word": ["word", "doc", "docx", "document", "documents"],
        "excel": ["excel", "xlsx", "xls", "spreadsheet", "spreadsheets"],
        "image": ["image", "images", "photo", "photos", "picture", "pictures"],
        "text": ["text", "txt"],
        "zip": ["zip", "archive", "archives"]
    }

    words = set(
        normalized.replace(".", " ").replace(",", " ").split()
    )

    for file_type, aliases in type_aliases.items():
        if words.intersection(aliases):
            return file_type

    return None


def find_matching_files(db, filename):
    """
    Find files by original filename.
    Prefer exact matches over partial matches.
    """

    requested = filename.strip().casefold()

    all_files = db.query(FileModel).all()

    exact_matches = [
        file for file in all_files
        if file.original_filename.casefold() == requested
    ]

    if exact_matches:
        return exact_matches

    return [
        file for file in all_files
        if requested in file.original_filename.casefold()
    ]


def search_files_by_query(db, query):
    """
    Search uploaded files by file type, filename or description.
    Command filler words are removed before matching.
    """

    all_files = (
        db.query(FileModel)
        .order_by(FileModel.id.desc())
        .all()
    )

    if not query or not str(query).strip():
        return all_files

    normalized_query = str(query).casefold().strip()

    type_aliases = {
        "pdf": ["pdf", "pdfs"],
        "word": ["word", "doc", "docx", "document", "documents"],
        "excel": ["excel", "xlsx", "xls", "spreadsheet", "spreadsheets", "csv"],
        "image": ["image", "images", "photo", "photos", "picture", "pictures"],
        "text": ["text", "txt"],
        "zip": ["zip", "archive", "archives"]
    }

    requested_type = None
    query_words = set(re.findall(r"[a-z0-9_.-]+", normalized_query))

    for file_type, aliases in type_aliases.items():
        if query_words.intersection(aliases):
            requested_type = file_type
            break

    if requested_type:
        allowed_extensions = FILE_TYPE_EXTENSIONS[requested_type]

        all_files = [
            file for file in all_files
            if get_file_extension(file) in allowed_extensions
        ]

    ignored_words = {
        "find", "search", "show", "list", "get", "locate",
        "all", "my", "the", "a", "an", "of", "for", "in",
        "containing", "contains", "with", "having", "uploaded",
        "recent", "latest", "files", "file", "documents",
        "document", "reports", "report", "pdf", "pdfs",
        "word", "doc", "docx", "excel", "xlsx", "xls",
        "spreadsheet", "spreadsheets", "csv", "image", "images",
        "photo", "photos", "picture", "pictures", "text", "txt",
        "archive", "archives", "zip"
    }

    keywords = [
        token.strip(".,!?;:")
        for token in re.findall(r"[a-z0-9_.-]+", normalized_query)
        if token.strip(".,!?;:") not in ignored_words
    ]

    if keywords:
        all_files = [
            file for file in all_files
            if any(
                keyword in (file.original_filename or "").casefold()
                or keyword in (file.description or "").casefold()
                for keyword in keywords
            )
        ]

    return all_files


def serialize_file_match(file):
    """
    Return safe file information without exposing physical paths.
    """

    return {
        "id": file.id,
        "filename": file.original_filename,
        "content_type": file.content_type,
        "file_size": file.file_size,
        "description": file.description
    }


def create_pending_operation(
    db: Session,
    operation: str,
    file_id: int,
    new_filename: str = None,
    new_description: str = None,
    operation_data: dict = None,
):
    """Create a secure, expiring, one-time confirmation token."""

    token = secrets.token_urlsafe(32)

    token_hash = hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()

    pending = PendingFileOperation(
        token_hash=token_hash,
        operation=operation,
        file_id=file_id,
        new_filename=new_filename,
        new_description=new_description,
        operation_data=operation_data,
        expires_at=datetime.utcnow() + timedelta(minutes=10),
        used=False,
    )

    db.add(pending)
    db.commit()

    return token

# =====================================================
# DATABASE FILE STATISTICS
# =====================================================

def format_file_size(size_bytes):
    """Format a file size using readable binary units."""

    size = float(size_bytes or 0)

    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.2f} {unit}"

        size /= 1024


def build_file_statistics(db: Session, command: str):
    """
    Answer deterministic file-statistics questions using database values.
    Return None when the command is not a statistics request.
    """

    normalized = command.casefold()

    files = db.query(FileModel).all()

    total_files = len(files)

    total_bytes = sum(
        int(file.file_size or 0)
        for file in files
    )

    requested_type = infer_file_type_from_command(command)

    filtered_files = files

    if requested_type:
        allowed_extensions = FILE_TYPE_EXTENSIONS.get(
            requested_type,
            []
        )

        filtered_files = [
            file for file in files
            if get_file_extension(file) in allowed_extensions
        ]

    # Largest file
    if re.search(
        r"\b(largest|biggest|maximum|heaviest|largest file|biggest file)\b",
        normalized
    ):

        if not filtered_files:
            return {
                "success": True,
                "intent": "statistics",
                "message": "No matching files were found.",
                "matched_files": [],
            }

        largest = max(
            filtered_files,
            key=lambda file: int(file.file_size or 0)
        )

        return {
            "success": True,
            "intent": "statistics",
            "message": (
                f"The largest matching file is "
                f"**{largest.original_filename}** "
                f"({format_file_size(largest.file_size)})."
            ),
            "matched_files": [
                serialize_file_match(largest)
            ],
            "statistics": {
                "total_files": total_files,
                "total_size": format_file_size(total_bytes)
            }
        }

    # Smallest file
    if re.search(
        r"\b(smallest|lightest|minimum|smallest file)\b",
        normalized
    ):

        if not filtered_files:
            return {
                "success": True,
                "intent": "statistics",
                "message": "No matching files were found.",
                "matched_files": [],
            }

        smallest = min(
            filtered_files,
            key=lambda file: int(file.file_size or 0)
        )

        return {
            "success": True,
            "intent": "statistics",
            "message": (
                f"The smallest matching file is "
                f"**{smallest.original_filename}** "
                f"({format_file_size(smallest.file_size)})."
            ),
            "matched_files": [
                serialize_file_match(smallest)
            ],
            "statistics": {
                "total_files": total_files,
                "total_size": format_file_size(total_bytes)
            }
        }

    # Total storage
    if re.search(
        r"\b(total storage|storage used|storage space|total size|"
        r"how much space|how much storage|space used)\b",
        normalized
    ):

        return {
            "success": True,
            "intent": "statistics",
            "message": (
                f"You have **{total_files}** uploaded file(s), "
                f"using **{format_file_size(total_bytes)}** of storage."
            ),
            "matched_files": [],
            "statistics": {
                "total_files": total_files,
                "total_size_bytes": total_bytes,
                "total_size": format_file_size(total_bytes)
            }
        }

    # File count
    count_request = re.search(
        r"\b(how many|count|number of|total number)\b",
        normalized
    )

    if count_request and re.search(
        r"\b(files?|documents?|pdfs?|images?|photos?|spreadsheets?)\b",
        normalized
    ):

        if requested_type is None:
            filtered_files = files
            label = "files"
        else:
            label = requested_type.upper()

        return {
            "success": True,
            "intent": "statistics",
            "message": (
                f"You have **{len(filtered_files)} {label} file(s)** uploaded."
            ),
            "matched_files": [],
            "count": len(filtered_files),
            "statistics": {
                "total_files": total_files,
                "filtered_count": len(filtered_files)
            }
        }

    return None
# =====================================================
# NLP COMMAND INTERPRETATION
# =====================================================

@router.post("/file-command/interpret")
async def interpret_file_management_command(
    request: FileCommandRequest
):

    command = request.command.strip()

    if not command:
        raise HTTPException(
            status_code=400,
            detail="Command cannot be empty."
        )

    if len(command) > 1000:
        raise HTTPException(
            status_code=400,
            detail="Command cannot exceed 1000 characters."
        )

    try:
        interpretation = await interpret_file_command(command)
        print("\n--- FILE COMMAND DEBUG ---")
        print("User message:", command)
        print("Interpreted result:", interpretation)
        print("Intent:", interpretation.get("intent"))
        print("File ID:", interpretation.get("file_id"))
        print("Target format:", interpretation.get("target_format"))
        print("--------------------------\n")

        return {
            "success": True,
            "original_command": command,
            "interpretation": interpretation
        }

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error)
        )

    except Exception as error:
        print(f"File command interpretation error: {error}")

        raise HTTPException(
            status_code=502,
            detail="Unable to interpret the file command. Please try again."
        )


# =====================================================
# NLP DATABASE FILE RESOLUTION
# =====================================================

@router.post("/file-command/resolve")
async def resolve_file_management_command(
    request: FileCommandRequest,
    db: Session = Depends(get_db)
):

    command = request.command.strip()

    if not command:
        raise HTTPException(
            status_code=400,
            detail="Command cannot be empty."
        )

    if len(command) > 1000:
        raise HTTPException(
            status_code=400,
            detail="Command cannot exceed 1000 characters."
        )

    # -----------------------------------------------------
    # Deterministic numbered-file commands
    # -----------------------------------------------------
    # The File Library and this endpoint both use id DESC ordering. A visible
    # number is only a position in that ordered list; it is never a DB id.
    # Normalize ordinal numbers:
    # 1st -> 1, 2nd -> 2, 3rd -> 3, 4th -> 4
    command = re.sub(
        r"\b(\d+)(st|nd|rd|th)\b",
        r"\1",
        command,
        flags=re.IGNORECASE
    )

    # Normalize ordinal words.
    ordinal_words = {
        "first": "1",
        "second": "2",
        "third": "3",
        "fourth": "4",
        "fifth": "5",
        "sixth": "6",
        "seventh": "7",
        "eighth": "8",
        "ninth": "9",
        "tenth": "10"
    }

    for word, number in ordinal_words.items():
        command = re.sub(
            rf"\b{word}\b",
            number,
            command,
            flags=re.IGNORECASE
        )
    action_match = re.match(r"^\s*(?:please\s+)?(delete|remove|merge|combine|convert|rename|download)\b(.*)$", command, re.I)
    if action_match:
        action = action_match.group(1).lower()
        remainder = action_match.group(2)
        number_scope = remainder
        separator_match = None

        if action in {"convert", "rename"}:
            separator_match = re.search(
                r"\b(?:to|into|as)\b",
                remainder,
                re.I
            )

        if separator_match:
            number_scope = remainder[:separator_match.start()]

        if separator_match:
            number_scope = remainder[:separator_match.start()]
        
        positions = [int(value) for value in re.findall(r"(?<![A-Za-z])(?:file\s*)?#?([0-9]+)\b", number_scope, re.I)]
        # Ignore non-numbered commands here and retain the existing AI resolver.
        if positions:
            if len(positions) != len(set(positions)):
                return {
                    "success": True, "intent": action,
                    "message": "The same file number was provided more than once.",
                    "matched_files": [], "requires_selection": False,
                    "requires_confirmation": False
                }

            ordered_files = db.query(FileModel).order_by(FileModel.id.desc()).all()
            if any(position < 1 or position > len(ordered_files) for position in positions):
                return {
                    "success": True, "intent": action,
                    "message": f"A requested file number is outside the current library range (1–{len(ordered_files)}). Please refresh the library and try again.",
                    "matched_files": [], "requires_selection": False,
                    "requires_confirmation": False
                }
            selected_files = [ordered_files[position - 1] for position in positions]
            matched = [serialize_file_match(item) for item in selected_files]

            if action in {"delete", "remove"}:
                token = create_pending_operation(
                    db=db, operation="delete_multi", file_id=selected_files[0].id,
                    operation_data={"file_ids": [item.id for item in selected_files]}
                )
                names = "\n".join(f"{i + 1}. {item.original_filename}" for i, item in enumerate(selected_files))
                return {
                    "success": True, "intent": "delete", "matched_files": matched,
                    "confirmation_token": token, "requires_selection": False,
                    "requires_confirmation": True,
                    "message": f"Please confirm deletion of these {len(selected_files)} file(s):\n{names}"
                }

            if action in {"merge", "combine"}:
                if len(selected_files) < 2:
                    return {"success": True, "intent": "merge", "message": "Select at least two files to merge.", "matched_files": matched, "requires_selection": False, "requires_confirmation": False}
                extensions = {get_file_extension(item) for item in selected_files}
                invalid = [item.original_filename for item in selected_files if get_file_extension(item) not in SUPPORTED_MERGE_TYPES]
                if invalid:
                    return {"success": True, "intent": "merge", "message": "Only PDF, DOCX and XLSX files can be merged. Unsupported: " + ", ".join(invalid), "matched_files": matched, "requires_selection": False, "requires_confirmation": False}
                if len(extensions) != 1:
                    return {"success": True, "intent": "merge", "message": "Please select files of the same type. PDF, Word and Excel files cannot be mixed in one merge.", "matched_files": matched, "requires_selection": False, "requires_confirmation": False}
                missing = [item.original_filename for item in selected_files if not os.path.isfile(item.file_path)]
                if missing:
                    return {"success": True, "intent": "merge", "message": "Physical file not found: " + ", ".join(missing), "matched_files": matched, "requires_selection": False, "requires_confirmation": False}
                token = create_pending_operation(
                    db=db, operation="merge", file_id=selected_files[0].id,
                    operation_data={"file_ids": [item.id for item in selected_files]}
                )
                return {
                    "success": True, "intent": "merge", "matched_files": matched,
                    "merge_file_ids": [item.id for item in selected_files],
                    "confirmation_token": token, "requires_selection": False,
                    "requires_confirmation": True,
                    "file_type": next(iter(extensions)).lstrip("."),
                    "message": f"The numbered {next(iter(extensions)).lstrip(chr(46)).upper()} files are ready to be merged in the order shown."
                }

            if action == "convert":
                if len(selected_files) != 1:
                    return {"success": True, "intent": "convert", "message": "Convert one file at a time. Please provide one file number.", "matched_files": matched, "requires_selection": False, "requires_confirmation": False}
                target_match = re.search(
                    r"\b(?:to|into|as|in)\s+\.?([a-zA-Z0-9]+)\b",
                    remainder,
                    re.I
                )
                if not target_match:
                    return {"success": True, "intent": "convert", "message": "Please specify the target format, for example: convert 1 to PDF.", "matched_files": matched, "requires_selection": False, "requires_confirmation": False}
                target = target_match.group(1).lower()
                if target == "jpeg": target = "jpg"
                source = selected_files[0]
                if f".{target}" not in SUPPORTED_CONVERSIONS.get(get_file_extension(source), []):
                    available = SUPPORTED_CONVERSIONS.get(get_file_extension(source), [])
                    return {"success": True, "intent": "convert", "message": f"Conversion to {target.upper()} is not supported for {source.original_filename}. Available: {', '.join(x.lstrip('.').upper() for x in available) or 'None'}.", "matched_files": matched, "requires_selection": False, "requires_confirmation": False}
                stem = Path(source.original_filename).stem
                token = create_pending_operation(db=db, operation="convert", file_id=source.id, operation_data={"target_format": target})
                return {
                    "success": True, "intent": "convert", "matched_files": matched,
                    "convert_file_id": source.id, "source_filename": source.original_filename,
                    "source_extension": get_file_extension(source), "target_format": target,
                    "preview_filename": f"{stem}_converted.{target}",
                    "confirmation_token": token, "requires_selection": False,
                    "requires_confirmation": True,
                    "message": f"Ready to convert '{source.original_filename}' to {target.upper()}."
                }

            if action == "download":
                if len(selected_files) != 1:
                    return {"success": True, "intent": "download", "message": "Please download one file at a time by number.", "matched_files": matched, "requires_selection": False, "requires_confirmation": False}
                source = selected_files[0]
                return {"success": True, "intent": "download", "matched_files": matched, "file_id": source.id, "message": f"Found '{source.original_filename}'. Your download is ready.", "requires_selection": False, "requires_confirmation": False}

            if action == "rename":
                if len(selected_files) != 1:
                    return {"success": True, "intent": "rename", "message": "Rename one file at a time. Please provide one file number.", "matched_files": matched, "requires_selection": False, "requires_confirmation": False}
                new_name_match = re.search(r"\bto\s+(.+?)\s*$", remainder, re.I)
                if not new_name_match:
                    return {"success": True, "intent": "rename", "message": "Please provide the new filename, for example: rename 3 to Report.pdf.", "matched_files": matched, "requires_selection": False, "requires_confirmation": False}
                new_name = new_name_match.group(1).strip().strip('"\'')
                if not Path(new_name).suffix:
                    new_name += Path(selected_files[0].original_filename).suffix
                if os.path.basename(new_name) != new_name or "/" in new_name or "\\" in new_name:
                    raise HTTPException(status_code=400, detail="Invalid filename.")
                duplicate = db.query(FileModel).filter(FileModel.original_filename == new_name, FileModel.id != selected_files[0].id).first()
                if duplicate:
                    raise HTTPException(status_code=409, detail="A file with that name already exists.")
                token = create_pending_operation(db=db, operation="rename", file_id=selected_files[0].id, new_filename=new_name)
                return {"success": True, "intent": "rename", "matched_files": matched, "filename": selected_files[0].original_filename, "new_filename": new_name, "confirmation_token": token, "requires_selection": False, "requires_confirmation": True, "message": f"Ready to rename '{selected_files[0].original_filename}' to '{new_name}'."}

    try:
        # Database statistics must be calculated from actual records.
        statistics_result = build_file_statistics(db, command)

        if statistics_result is not None:
            return statistics_result

        # Step 1: Interpret the user's command.
        interpretation = await interpret_file_command(command)

        # Read all actions returned by the AI.
        actions = interpretation.get("actions", [])

        # Backward compatibility with the old single-action response.
        if not actions and interpretation.get("intent"):
            actions = [{
                "intent": interpretation.get("intent"),
                "filename": interpretation.get("filename"),
                "query": interpretation.get("query"),
                "target_format": interpretation.get("target_format"),
                "filenames": interpretation.get("filenames"),
                "new_filename": interpretation.get("new_filename"),
                "description": interpretation.get("description")
            }]

        if not actions:
            return {
                "success": True,
                "intent": "unsupported",
                "message": "I couldn't understand this file operation.",
                "matched_files": [],
                "requires_selection": False,
                "requires_confirmation": False
            }
        # Process read-only document actions first. These actions do not need
        # confirmation. A later file-changing action (for example, convert)
        # will return its normal confirmation preview.
        document_results = []
        action_data = None
        selected_file_for_command = None

        # Resolve the file selected in the frontend. The selected database ID
        # is the reliable reference when the user says "this file".
        if request.selected_file_id is not None:
            selected_file_for_command = (
                db.query(FileModel)
                .filter(FileModel.id == request.selected_file_id)
                .first()
            )
            if selected_file_for_command is None:
                raise HTTPException(
                    status_code=404,
                    detail="The selected file no longer exists. Please refresh the file library."
                )

        for current_action in actions:
            current_intent = str(current_action.get("intent", "")).strip().lower()
            if current_intent in {"extract_key_points", "extract key points", "key-points", "key points"}:
                current_intent = "key_points"

            if current_intent not in {"summarize", "summary", "key_points"}:
                action_data = dict(current_action)
                action_data["intent"] = current_intent
                break

            # Resolve this document action to the selected file, or to the
            # explicitly named file if no file is selected in the UI.
            action_filename = current_action.get("filename") or interpretation.get("filename")
            document_file = selected_file_for_command

            if document_file is not None and action_filename:
                valid_matches = find_matching_files(db, action_filename)
                if not any(item.id == document_file.id for item in valid_matches):
                    raise HTTPException(
                        status_code=409,
                        detail="The selected file does not match the filename in the command."
                    )
            elif document_file is None and action_filename:
                matches = find_matching_files(db, action_filename)
                if len(matches) > 1:
                    return {
                        "success": True,
                        "intent": current_intent,
                        "message": "Multiple files match that filename. Please select the correct file.",
                        "matched_files": [serialize_file_match(item) for item in matches],
                        "requires_selection": True,
                        "requires_confirmation": False
                    }
                document_file = matches[0] if matches else None

            if document_file is None:
                return {
                    "success": True,
                    "intent": current_intent,
                    "message": "Please select a file or specify its filename first.",
                    "matched_files": [],
                    "requires_selection": True,
                    "requires_confirmation": False
                }

            if not os.path.isfile(document_file.file_path):
                raise HTTPException(status_code=404, detail="Physical source file not found.")

            if current_intent in {"summarize", "summary"}:
                summary_text = await summarize_document(file_path=document_file.file_path)
                document_results.append({"intent": "summarize", "summary": summary_text})
            else:
                key_points_result = await extract_key_points(file_path=document_file.file_path)
                document_results.append({"intent": "key_points", "key_points": key_points_result})

        # If the command contained only read-only document actions, return them.
        if action_data is None:
            if not document_results:
                action_data = dict(actions[0])
            else:
                result = {
                    "success": True,
                    "intent": "document_analysis",
                    "matched_files": ([serialize_file_match(selected_file_for_command)]
                                      if selected_file_for_command else []),
                    "document_results": document_results,
                    "requires_selection": False,
                    "requires_confirmation": False
                }
                result["message"] = "\n\n".join(
                    ("Summary:\n" + str(item["summary"])) if item["intent"] == "summarize"
                    else ("Key points:\n" + str(item["key_points"]))
                    for item in document_results
                )
                return result

        intent = action_data.get("intent")
        filename = action_data.get("filename") or interpretation.get("filename")
        query = action_data.get("query")
        target_format = action_data.get("target_format") or interpretation.get("target_format")

        # A pronoun such as "this" refers to the file selected in the UI.
        if not filename and selected_file_for_command is not None:
            filename = selected_file_for_command.original_filename

        # Unsupported command.
        if intent == "unsupported":
            return {
                "success": True,
                "intent": intent,
                "message": "I couldn't understand this file operation.",
                "matched_files": [],
                "requires_selection": False,
                "requires_confirmation": False
            }

        # =====================================================
        # DOWNLOAD OPERATION
        # =====================================================

        if intent == "download":

            if filename:
                matched_files = find_matching_files(db, filename)
                # If the frontend has selected a specific matching file,
                # verify that it belongs to the original matching results.
                if request.selected_file_id is not None:

                    selected_file = next(
                        (
                            file for file in matched_files
                            if file.id == request.selected_file_id
                        ),
                        None
                    )

                    if selected_file is None:
                        raise HTTPException(
                            status_code=409,
                            detail=(
                                "The selected file is not part of the original "
                                "matching results. Please search again."
                            )
                        )

                    # Continue with only the verified file.
                    matched_files = [selected_file]
            else:
                matched_files = search_files_by_query(db, query)

            if not matched_files:
                return {
                    "success": True,
                    "intent": "download",
                    "message": "No matching files were found.",
                    "matched_files": [],
                    "requires_selection": False,
                    "requires_confirmation": False
                }

            if len(matched_files) > 1:
                return {
                    "success": True,
                    "intent": "download",
                    "message": (
                        "Multiple matching files were found. "
                        "Please specify the exact filename."
                    ),
                    "matched_files": [
                        serialize_file_match(file)
                        for file in matched_files
                    ],
                    "count": len(matched_files),
                    "requires_selection": True,
                    "requires_confirmation": False
                }

            selected_file = matched_files[0]

            return {
                "success": True,
                "intent": "download",
                "message": (
                    f"Found '{selected_file.original_filename}'. "
                    "Your download is ready."
                ),
                "matched_files": [
                    serialize_file_match(selected_file)
                ],
                "file_id": selected_file.id,
                "download_url": (
                    f"/files/{selected_file.id}/download"
                ),
                "requires_selection": False,
                "requires_confirmation": False
            }

        # =====================================================
        # FILE CONVERSION
        # =====================================================

        if intent == "convert":

            target_format = action_data.get("target_format") or interpretation.get("target_format")

            if not filename:
                return {
                    "success": True,
                    "intent": "convert",
                    "message": "Please specify which file you want to convert.",
                    "matched_files": [],
                    "requires_selection": True,
                    "requires_confirmation": False
                }

            if not target_format:
                return {
                    "success": True,
                    "intent": "convert",
                    "message": "Please specify the target format.",
                    "matched_files": [],
                    "requires_selection": False,
                    "requires_confirmation": False
                }

            target_format = (
                target_format.strip().lower().lstrip(".")
            )

            if target_format == "jpeg":
                target_format = "jpg"

            target_extension = f".{target_format}"

            if (
                selected_file_for_command is not None
                and selected_file_for_command.original_filename.casefold() == filename.casefold()
            ):
                matched_files = [selected_file_for_command]
            else:
                matched_files = find_matching_files(db, filename)

            if not matched_files:
                return {
                    "success": True,
                    "intent": "convert",
                    "message": f"No file matching '{filename}' was found.",
                    "matched_files": [],
                    "requires_selection": False,
                    "requires_confirmation": False
                }

            if len(matched_files) > 1:
                return {
                    "success": True,
                    "intent": "convert",
                    "message": (
                        "Multiple matching files were found. "
                        "Please specify the exact filename."
                    ),
                    "matched_files": [
                        serialize_file_match(file)
                        for file in matched_files
                    ],
                    "requires_selection": True,
                    "requires_confirmation": False
                }

            selected_file = matched_files[0]

            source_extension = get_file_extension(selected_file)

            supported_targets = SUPPORTED_CONVERSIONS.get(
                source_extension,
                []
            )

            if target_extension not in supported_targets:

                available_formats = [
                    extension.lstrip(".").upper()
                    for extension in supported_targets
                ]

                return {
                    "success": True,
                    "intent": "convert",
                    "message": (
                        f"Conversion from "
                        f"{source_extension.lstrip('.').upper()} "
                        f"to {target_format.upper()} is not supported. "
                        f"Available formats: "
                        f"{', '.join(available_formats) if available_formats else 'None'}."
                    ),
                    "matched_files": [
                        serialize_file_match(selected_file)
                    ],
                    "requires_selection": False,
                    "requires_confirmation": False
                }

            if not os.path.isfile(selected_file.file_path):
                return {
                    "success": True,
                    "intent": "convert",
                    "message": "The physical source file could not be found.",
                    "matched_files": [
                        serialize_file_match(selected_file)
                    ],
                    "requires_selection": False,
                    "requires_confirmation": False
                }

            original_name = Path(
                selected_file.original_filename
            ).stem

            preview_filename = (
                f"{original_name}_converted.{target_format}"
            )

            confirmation_token = create_pending_operation(
                db=db,
                operation="convert",
                file_id=selected_file.id,
                operation_data={
                    "target_format": target_format
                }
            )

            return {
                "success": True,
                "intent": "convert",
                "message": (
                    ("\n\n".join(
                        ("Summary:\n" + str(item["summary"])) if item["intent"] == "summarize"
                        else ("Key points:\n" + str(item["key_points"]))
                        for item in document_results
                    ) + "\n\n" if document_results else "")
                    + f"Ready to convert '{selected_file.original_filename}' to {target_format.upper()}. Please confirm to continue."
                ),
                "document_results": document_results,
                "matched_files": [
                    serialize_file_match(selected_file)
                ],
                "convert_file_id": selected_file.id,
                "source_filename": selected_file.original_filename,
                "source_extension": source_extension,
                "target_format": target_format,
                "preview_filename": preview_filename,
                "confirmation_token": confirmation_token,
                "expires_in_seconds": 600,
                "requires_selection": False,
                "requires_confirmation": True
            }

        # =====================================================
        # MERGE PDF FILES
        # =====================================================

        if intent == "merge":

            requested_filenames = action_data.get("filenames", interpretation.get("filenames", []))

            if (
                not isinstance(requested_filenames, list)
                or len(requested_filenames) < 2
            ):
                return {
                    "success": True,
                    "intent": "merge",
                    "message": "Please specify at least two PDF, DOCX or XLSX filenames of the same type to merge.",
                    "matched_files": [],
                    "requires_selection": False,
                    "requires_confirmation": False
                }

            selected_files = []
            normalized_names = set()

            for requested_name in requested_filenames:

                if (
                    not isinstance(requested_name, str)
                    or not requested_name.strip()
                ):
                    return {
                        "success": True,
                        "intent": "merge",
                        "message": "One or more filenames are invalid.",
                        "matched_files": [],
                        "requires_selection": False,
                        "requires_confirmation": False
                    }

                requested_name = requested_name.strip()

                if requested_name.casefold() in normalized_names:
                    return {
                        "success": True,
                        "intent": "merge",
                        "message": "Duplicate filenames cannot be merged.",
                        "matched_files": [],
                        "requires_selection": False,
                        "requires_confirmation": False
                    }

                normalized_names.add(requested_name.casefold())

                matched_files = find_matching_files(
                    db,
                    requested_name
                )

                if not matched_files:
                    return {
                        "success": True,
                        "intent": "merge",
                        "message": f"File '{requested_name}' was not found.",
                        "matched_files": [
                            serialize_file_match(file)
                            for file in selected_files
                        ],
                        "requires_selection": False,
                        "requires_confirmation": False
                    }

                if len(matched_files) > 1:
                    return {
                        "success": True,
                        "intent": "merge",
                        "message": (
                            f"Multiple files match '{requested_name}'. "
                            "Please specify the exact filename."
                        ),
                        "matched_files": [
                            serialize_file_match(file)
                            for file in matched_files
                        ],
                        "requires_selection": True,
                        "requires_confirmation": False
                    }

                selected_file = matched_files[0]

                if get_file_extension(selected_file) not in SUPPORTED_MERGE_TYPES:
                    return {
                        "success": True,
                        "intent": "merge",
                        "message": (
                            f"'{selected_file.original_filename}' has an unsupported type. "
                            "Only PDF, DOCX and XLSX files can be merged."
                        ),
                        "matched_files": [
                            serialize_file_match(file)
                            for file in selected_files + [selected_file]
                        ],
                        "requires_selection": False,
                        "requires_confirmation": False
                    }

                if not os.path.isfile(selected_file.file_path):
                    return {
                        "success": True,
                        "intent": "merge",
                        "message": (
                            f"The physical file "
                            f"'{selected_file.original_filename}' "
                            "could not be found."
                        ),
                        "matched_files": [
                            serialize_file_match(file)
                            for file in selected_files
                        ],
                        "requires_selection": False,
                        "requires_confirmation": False
                    }

                selected_files.append(selected_file)

            selected_extensions = {get_file_extension(file) for file in selected_files}
            if len(selected_extensions) != 1:
                return {
                    "success": True, "intent": "merge",
                    "message": "Please select files of the same type. PDF, Word and Excel files cannot be mixed in one merge.",
                    "matched_files": [serialize_file_match(file) for file in selected_files],
                    "requires_selection": False, "requires_confirmation": False
                }

            selected_ids = [file.id for file in selected_files]

            if len(selected_ids) != len(set(selected_ids)):
                return {
                    "success": True,
                    "intent": "merge",
                    "message": "The same file cannot be selected more than once.",
                    "matched_files": [
                        serialize_file_match(file)
                        for file in selected_files
                    ],
                    "requires_selection": False,
                    "requires_confirmation": False
                }

            confirmation_token = create_pending_operation(
                db=db,
                operation="merge",
                file_id=selected_ids[0],
                operation_data={
                    "file_ids": selected_ids
                }
            )

            return {
                "success": True,
                "intent": "merge",
                "file_type": next(iter(selected_extensions)).lstrip("."),
                "message": f"The following {next(iter(selected_extensions)).lstrip(chr(46)).upper()} files are ready to be merged.",
                "matched_files": [
                    serialize_file_match(file)
                    for file in selected_files
                ],
                "merge_file_ids": selected_ids,
                "confirmation_token": confirmation_token,
                "expires_in_seconds": 600,
                "requires_selection": False,
                "requires_confirmation": True
            }
                # =====================================================
        # SEARCH AND LIST OPERATIONS
        # =====================================================

        if intent in {"search", "list"}:

            inferred_type = infer_file_type_from_command(command)

            if inferred_type:
                query = inferred_type

            elif intent == "list" and re.search(
                r"\b(all|every|uploaded|my files|all files)\b",
                command.casefold()
            ):
                query = None

            elif not query:
                query = command

            matched_files = search_files_by_query(db, query)

            return {
                "success": True,
                "intent": intent,
                "matched_files": [
                    serialize_file_match(file)
                    for file in matched_files
                ],
                "count": len(matched_files),
                "requires_selection": False,
                "requires_confirmation": False
            }

        # =====================================================
        # RENAME, DELETE AND DESCRIPTION UPDATE
        # =====================================================

        if intent in {
            "rename",
            "delete",
            "update_description"
        }:

            if not filename:
                return {
                    "success": True,
                    "intent": intent,
                    "message": "Please specify which file you mean.",
                    "matched_files": [],
                    "requires_selection": True,
                    "requires_confirmation": False
                }

            matched_files = find_matching_files(
                db,
                filename
            )

            # If the frontend has selected a duplicate, verify that the ID
            # belongs to the files matched by the original filename.
            # Never trust an arbitrary file ID from the client.
            if request.selected_file_id is not None:
                selected_file = next(
                    (
                        file for file in matched_files
                        if file.id == request.selected_file_id
                    ),
                    None
                )

                if selected_file is None:
                    raise HTTPException(
                        status_code=409,
                        detail=(
                            "The selected file is not part of the original "
                            "matching results. Please search again."
                        )
                    )

                matched_files = [selected_file]

            if not matched_files:
                return {
                    "success": True,
                    "intent": intent,
                    "message": f"No file matching '{filename}' was found.",
                    "matched_files": [],
                    "requires_selection": False,
                    "requires_confirmation": False
                }

            if len(matched_files) > 1:
                return {
                    "success": True,
                    "intent": intent,
                    "message": (
                        "Multiple matching files were found. "
                        "Please select one."
                    ),
                    "matched_files": [
                        serialize_file_match(file)
                        for file in matched_files
                    ],
                    "requires_selection": True,
                    "requires_confirmation": False
                }

            selected_file = matched_files[0]

            # =================================================
            # RENAME PREVIEW
            # =================================================

            if intent == "rename":

                new_filename = action_data.get("new_filename") or interpretation.get("new_filename")

                if not new_filename:
                    raise HTTPException(
                        status_code=422,
                        detail="New filename is required."
                    )

                if (
                    os.path.basename(new_filename) != new_filename
                    or "/" in new_filename
                    or "\\" in new_filename
                ):
                    raise HTTPException(
                        status_code=400,
                        detail="Invalid filename."
                    )

                duplicate = (
                    db.query(FileModel)
                    .filter(
                        FileModel.original_filename == new_filename,
                        FileModel.id != selected_file.id
                    )
                    .first()
                )

                if duplicate:
                    raise HTTPException(
                        status_code=409,
                        detail="A file with that name already exists."
                    )

                confirmation_token = create_pending_operation(
                    db=db,
                    operation="rename",
                    file_id=selected_file.id,
                    new_filename=new_filename,
                )

                return {
                    "success": True,
                    "intent": intent,
                    "matched_files": [
                        serialize_file_match(selected_file)
                    ],
                    "proposed_filename": new_filename,
                    "confirmation_token": confirmation_token,
                    "expires_in_seconds": 600,
                    "requires_selection": False,
                    "requires_confirmation": True,
                    "message": (
                        f"Ready to rename "
                        f"'{selected_file.original_filename}' "
                        f"to '{new_filename}'."
                    )
                }

            # =================================================
            # DESCRIPTION UPDATE PREVIEW
            # =================================================

            if intent == "update_description":

                new_description = action_data.get("description") if action_data.get("description") is not None else interpretation.get("description")

                if new_description is None:
                    raise HTTPException(
                        status_code=422,
                        detail="New description is required."
                    )

                if len(new_description) > 500:
                    raise HTTPException(
                        status_code=400,
                        detail="Description cannot exceed 500 characters."
                    )

                confirmation_token = create_pending_operation(
                    db=db,
                    operation="update_description",
                    file_id=selected_file.id,
                    new_description=new_description,
                )

                return {
                    "success": True,
                    "intent": intent,
                    "matched_files": [
                        serialize_file_match(selected_file)
                    ],
                    "proposed_description": new_description,
                    "confirmation_token": confirmation_token,
                    "expires_in_seconds": 600,
                    "requires_selection": False,
                    "requires_confirmation": True,
                    "message": (
                        f"Ready to update the description of "
                        f"'{selected_file.original_filename}'."
                    )
                }

            # =================================================
            # DELETE PREVIEW
            # =================================================

            if intent == "delete":

                confirmation_token = create_pending_operation(
                    db=db,
                    operation="delete",
                    file_id=selected_file.id,
                )

                return {
                    "success": True,
                    "intent": intent,
                    "matched_files": [
                        serialize_file_match(selected_file)
                    ],
                    "confirmation_token": confirmation_token,
                    "expires_in_seconds": 600,
                    "requires_selection": False,
                    "requires_confirmation": True,
                    "message": (
                        f"Are you sure you want to delete "
                        f"'{selected_file.original_filename}'?"
                    )
                }

        return {
            "success": True,
            "intent": "unsupported",
            "matched_files": [],
            "requires_selection": False,
            "requires_confirmation": False
        }

    except HTTPException:
        raise

    except Exception as error:
        import traceback

        print("\n========== FILE RESOLUTION ERROR ==========")
        traceback.print_exc()
        print("============================================\n")

        raise HTTPException(
            status_code=500,
            detail=f"Unable to resolve the file command: {str(error)}"
        )
    # =====================================================
# CONFIRM AND EXECUTE FILE OPERATION
# =====================================================

@router.post("/file-command/confirm")
def confirm_file_management_operation(
    request: ConfirmFileOperationRequest,
    db: Session = Depends(get_db),
):
    """Execute a previously previewed operation using its one-time token."""

    token = request.confirmation_token.strip()

    if not token:
        raise HTTPException(
            status_code=400,
            detail="Confirmation token is required."
        )

    token_hash = hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()

    pending = (
        db.query(PendingFileOperation)
        .filter(PendingFileOperation.token_hash == token_hash)
        .first()
    )

    if pending is None:
        raise HTTPException(
            status_code=404,
            detail="Invalid confirmation token."
        )

    if pending.used:
        raise HTTPException(
            status_code=409,
            detail="This confirmation token has already been used."
        )

    if pending.expires_at < datetime.utcnow():
        raise HTTPException(
            status_code=410,
            detail="Confirmation token has expired. Please preview the operation again."
        )

    claimed = (
        db.query(PendingFileOperation)
        .filter(
            PendingFileOperation.id == pending.id,
            PendingFileOperation.used.is_(False),
            PendingFileOperation.expires_at >= datetime.utcnow(),
        )
        .update(
            {PendingFileOperation.used: True},
            synchronize_session=False
        )
    )

    if claimed != 1:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="This confirmation token is no longer valid. Please preview the operation again."
        )

    db.refresh(pending)

    # =====================================================
    # CONFIRMED FILE MERGE (PDF, DOCX, XLSX)
    # =====================================================

    if pending.operation == "merge":
        generated_path = None
        try:
            operation_data = pending.operation_data or {}
            file_ids = operation_data.get("file_ids", [])
            if (not isinstance(file_ids, list) or len(file_ids) < 2
                or not all(isinstance(file_id, int) and not isinstance(file_id, bool) for file_id in file_ids)
                or len(file_ids) != len(set(file_ids))):
                raise HTTPException(status_code=400, detail="Invalid merge information.")

            files = db.query(FileModel).filter(FileModel.id.in_(file_ids)).all()
            files_by_id = {file.id: file for file in files}
            selected_files = [files_by_id[file_id] for file_id in file_ids if file_id in files_by_id]
            if len(selected_files) != len(file_ids):
                raise HTTPException(status_code=404, detail="One or more selected files no longer exist.")

            extensions = {get_file_extension(file) for file in selected_files}
            if len(extensions) != 1:
                raise HTTPException(status_code=400, detail="All files must have the same type. Mixed-format merging is not supported.")
            extension = next(iter(extensions))
            if extension not in SUPPORTED_MERGE_TYPES:
                raise HTTPException(status_code=400, detail="Only PDF, DOCX and XLSX files can be merged.")
            for selected_file in selected_files:
                if not os.path.isfile(selected_file.file_path):
                    raise HTTPException(status_code=404, detail=f"Physical file not found: {selected_file.original_filename}")

            extension_name, content_type, description = MERGE_METADATA[extension]
            output_dir = os.path.dirname(os.path.abspath(selected_files[0].file_path))
            os.makedirs(output_dir, exist_ok=True)
            unique_filename = f"{uuid.uuid4().hex}{extension}"
            display_filename = f"merged_document_{uuid.uuid4().hex[:8]}{extension}"
            generated_path = os.path.join(output_dir, unique_filename)

            merge_files([file.file_path for file in selected_files], generated_path, extension)
            if not os.path.isfile(generated_path):
                raise RuntimeError("The merged output file was not generated.")

            merged_file = FileModel(
                filename=unique_filename, original_filename=display_filename,
                file_path=generated_path, content_type=content_type,
                file_size=os.path.getsize(generated_path), description=description
            )
            db.add(merged_file)
            db.commit()
            db.refresh(merged_file)
            return {
                "success": True, "operation": "merge", "merged_file": {
                    "id": merged_file.id, "filename": merged_file.filename,
                    "original_filename": merged_file.original_filename,
                    "content_type": merged_file.content_type,
                    "file_size": merged_file.file_size,
                    "description": merged_file.description
                },
                "message": f"{extension_name.upper()} files merged successfully into '{merged_file.original_filename}'."
            }
        except HTTPException:
            db.rollback()
            if generated_path and os.path.isfile(generated_path): os.remove(generated_path)
            raise
        except Exception as error:
            db.rollback()
            if generated_path and os.path.isfile(generated_path): os.remove(generated_path)
            print(f"Confirmed file merge error: {error}")
            raise HTTPException(status_code=500, detail=f"Unable to merge the selected files: {str(error)}")

    # =====================================================
    # CONFIRMED FILE CONVERSION
    # =====================================================

    if pending.operation == "convert":
        generated_paths = []
        stored_paths = []

        try:
            operation_data = pending.operation_data or {}
            target_format = operation_data.get("target_format")

            if not isinstance(target_format, str) or not target_format.strip():
                raise HTTPException(
                    status_code=400,
                    detail="Conversion format is missing."
                )

            target_format = (
                target_format.strip().lower().lstrip(".")
            )

            if target_format == "jpeg":
                target_format = "jpg"

            target_extension = f".{target_format}"

            source_file = (
                db.query(FileModel)
                .filter(FileModel.id == pending.file_id)
                .first()
            )

            if source_file is None:
                raise HTTPException(
                    status_code=404,
                    detail="Source file no longer exists."
                )

            if not os.path.isfile(source_file.file_path):
                raise HTTPException(
                    status_code=404,
                    detail="Physical source file not found."
                )

            source_extension = get_file_extension(source_file)
            supported_targets = SUPPORTED_CONVERSIONS.get(
                source_extension,
                []
            )

            if target_extension not in supported_targets:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Conversion from {source_extension} "
                        f"to {target_extension} is not supported."
                    )
                )

            # Use a dedicated temporary directory so conversion output names
            # cannot overwrite files from an earlier conversion.
            uploads_dir = os.path.dirname(
                os.path.abspath(source_file.file_path)
            )
            conversion_dir = os.path.join(
                uploads_dir,
                f".conversion_{uuid.uuid4().hex}"
            )
            os.makedirs(conversion_dir, exist_ok=False)

            try:
                generated_paths = convert_file(
                    source_path=source_file.file_path,
                    target_extension=target_extension,
                    output_dir=conversion_dir
                )

                if not generated_paths:
                    raise RuntimeError(
                        "No converted files were generated."
                    )

                source_stem = Path(
                    source_file.original_filename
                ).stem

                converted_records = []

                for index, output_path in enumerate(
                    generated_paths,
                    start=1
                ):
                    if not os.path.isfile(output_path):
                        raise RuntimeError(
                            "A generated conversion file could not be found."
                        )

                    output_extension = Path(
                        output_path
                    ).suffix.lower()

                    if len(generated_paths) > 1:
                        display_filename = (
                            f"{source_stem}_page_{index:03d}"
                            f"{output_extension}"
                        )
                    else:
                        display_filename = (
                            f"{source_stem}_converted"
                            f"{output_extension}"
                        )

                    unique_filename = (
                        f"{uuid.uuid4().hex}{output_extension}"
                    )
                    final_path = os.path.join(
                        uploads_dir,
                        unique_filename
                    )

                    os.replace(output_path, final_path)
                    stored_paths.append(final_path)

                    content_type = (
                        mimetypes.guess_type(display_filename)[0]
                        or "application/octet-stream"
                    )

                    converted_file = FileModel(
                        filename=unique_filename,
                        original_filename=display_filename,
                        file_path=final_path,
                        content_type=content_type,
                        file_size=os.path.getsize(final_path),
                        description=(
                            f"Converted from "
                            f"{source_file.original_filename} "
                            f"to {output_extension.lstrip('.').upper()}"
                        )
                    )

                    db.add(converted_file)
                    converted_records.append(converted_file)

                db.commit()

                for record in converted_records:
                    db.refresh(record)

                return {
                    "success": True,
                    "operation": "convert",
                    "source_file_id": source_file.id,
                    "converted_files": [
                        {
                            "id": record.id,
                            "filename": record.filename,
                            "original_filename": record.original_filename,
                            "content_type": record.content_type,
                            "file_size": record.file_size,
                            "description": record.description
                        }
                        for record in converted_records
                    ],
                    "message": (
                        "File conversion completed successfully."
                    )
                }

            finally:
                # Remove the temporary conversion directory and any remaining
                # intermediate files. Final outputs have already been moved.
                import shutil
                shutil.rmtree(conversion_dir, ignore_errors=True)

        except HTTPException:
            db.rollback()

            for path in stored_paths:
                if os.path.isfile(path):
                    os.remove(path)

            raise

        except Exception as error:
            db.rollback()

            for path in stored_paths:
                if os.path.isfile(path):
                    os.remove(path)

            print(f"Confirmed file conversion error: {error}")

            raise HTTPException(
                status_code=500,
                detail="Unable to convert the selected file."
            )

    if pending.operation == "delete_multi":
        operation_data = pending.operation_data or {}
        file_ids = operation_data.get("file_ids", [])
        if (not isinstance(file_ids, list) or not file_ids or
                not all(isinstance(value, int) and not isinstance(value, bool) for value in file_ids) or
                len(file_ids) != len(set(file_ids))):
            raise HTTPException(status_code=400, detail="Invalid multi-file deletion information.")
        records = db.query(FileModel).filter(FileModel.id.in_(file_ids)).all()
        by_id = {record.id: record for record in records}
        if len(by_id) != len(file_ids):
            raise HTTPException(status_code=404, detail="One or more selected files no longer exist. Please refresh and try again.")
        ordered_records = [by_id[file_id] for file_id in file_ids]
        paths = [record.file_path for record in ordered_records]
        names = [record.original_filename for record in ordered_records]
        try:
            for record in ordered_records:
                db.delete(record)
            db.commit()
        except Exception as error:
            db.rollback()
            print(f"Confirmed multi-file delete error: {error}")
            raise HTTPException(status_code=500, detail="Unable to delete the selected files.")
        cleanup_failed = []
        for path in paths:
            try:
                if path and os.path.isfile(path):
                    os.remove(path)
            except OSError:
                cleanup_failed.append(os.path.basename(path))
        return {
            "success": True,
            "operation": "delete_multi",
            "deleted_file_ids": file_ids,
            "deleted_files": names,
            "message": (f"Successfully deleted {len(names)} file(s): " + ", ".join(names)) if not cleanup_failed else (f"Deleted {len(names)} file record(s), but some physical files could not be removed."),
            "physical_cleanup_failures": cleanup_failed
        }

    file_record = (
        db.query(FileModel)
        .filter(FileModel.id == pending.file_id)
        .first()
    )

    if file_record is None:
        raise HTTPException(
            status_code=404,
            detail="The target file no longer exists."
        )

    physical_path_to_remove = None
    result_filename = file_record.original_filename

    try:
        if pending.operation == "rename":

            new_filename = (pending.new_filename or "").strip()

            if (
                not new_filename
                or os.path.basename(new_filename) != new_filename
                or "/" in new_filename
                or "\\" in new_filename
            ):
                raise HTTPException(
                    status_code=400,
                    detail="Invalid filename stored in confirmation."
                )

            duplicate = (
                db.query(FileModel)
                .filter(
                    FileModel.original_filename == new_filename,
                    FileModel.id != file_record.id,
                )
                .first()
            )

            if duplicate:
                raise HTTPException(
                    status_code=409,
                    detail="A file with that name already exists."
                )

            file_record.original_filename = new_filename
            result_filename = new_filename

        elif pending.operation == "update_description":

            new_description = pending.new_description

            if (
                new_description is None
                or len(new_description) > 500
            ):
                raise HTTPException(
                    status_code=400,
                    detail="Invalid description stored in confirmation."
                )

            file_record.description = new_description

        elif pending.operation == "delete":

            physical_path_to_remove = file_record.file_path
            result_filename = file_record.original_filename

            db.delete(file_record)

        else:
            raise HTTPException(
                status_code=400,
                detail="Unsupported pending operation."
            )

        db.commit()

    except HTTPException:
        db.rollback()
        raise

    except Exception as error:
        db.rollback()

        print(f"Confirmed file operation error: {error}")

        raise HTTPException(
            status_code=500,
            detail="Unable to complete the file operation."
        )

    physical_file_removed = None

    if physical_path_to_remove:
        try:
            if os.path.isfile(physical_path_to_remove):
                os.remove(physical_path_to_remove)

            physical_file_removed = True

        except OSError as error:
            print(f"Physical file cleanup error: {error}")
            physical_file_removed = False

    return {
        "success": True,
        "operation": pending.operation,
        "file_id": pending.file_id,
        "filename": result_filename,
        "message": {
            "rename": "File renamed successfully.",
            "update_description": "File description updated successfully.",
            "delete": (
                "File deleted successfully."
                if physical_file_removed is not False
                else "File record deleted, but physical file cleanup failed."
            ),
        }[pending.operation],
        "physical_file_removed": physical_file_removed,
    }

# =====================================================
# ASK QUESTIONS ABOUT A DOCUMENT
# =====================================================

@router.post("/ask/{file_id}")
async def ask_document(
    file_id: int,
    request: DocumentQuestionRequest,
    db: Session = Depends(get_db)
):
    try:
        # Find the uploaded file
        file_record = (
            db.query(FileModel)
            .filter(FileModel.id == file_id)
            .first()
        )

        if not file_record:
            raise HTTPException(
                status_code=404,
                detail="File not found."
            )

        # Verify physical file exists
        if not os.path.isfile(file_record.file_path):
            raise HTTPException(
                status_code=404,
                detail="Physical file not found."
            )

        # Convert Pydantic messages to dictionaries
        conversation_history = [
            message.model_dump()
            for message in request.conversation_history
        ]

        # Ask the document question
        answer = await answer_document_question(
            file_path=file_record.file_path,
            question=request.question,
            original_filename=file_record.original_filename,
            conversation_history=conversation_history
        )

        return {
            "success": True,
            "file_id": file_record.id,
            "filename": file_record.original_filename,
            "question": request.question,
            "answer": answer
        }

    except HTTPException:
        raise

    except Exception as error:
        import traceback
        traceback.print_exc()

        raise HTTPException(
            status_code=500,
            detail="Unable to analyze the document."
        )



# =====================================================
# DOCUMENT SUMMARIZATION
# =====================================================

@router.post("/summarize/{file_id}")
async def summarize_uploaded_document(
    file_id: int,
    db: Session = Depends(get_db)
):
    try:
        file_record = (
            db.query(FileModel)
            .filter(FileModel.id == file_id)
            .first()
        )

        if not file_record:
            raise HTTPException(
                status_code=404,
                detail="File not found."
            )

        if not os.path.isfile(file_record.file_path):
            raise HTTPException(
                status_code=404,
                detail="Physical file not found."
            )

        summary = await summarize_document(
            file_path=file_record.file_path
        )

        return {
            "success": True,
            "file_id": file_record.id,
            "filename": file_record.original_filename,
            "summary": summary
        }

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception:
        import traceback
        traceback.print_exc()

        raise HTTPException(
            status_code=500,
            detail="Unable to summarize the document."
        )


# =====================================================
# DOCUMENT KEY POINT EXTRACTION
# =====================================================

@router.post("/key-points/{file_id}")
async def get_document_key_points(
    file_id: int,
    db: Session = Depends(get_db)
):
    try:
        file_record = (
            db.query(FileModel)
            .filter(FileModel.id == file_id)
            .first()
        )

        if not file_record:
            raise HTTPException(
                status_code=404,
                detail="File not found."
            )

        if not os.path.isfile(file_record.file_path):
            raise HTTPException(
                status_code=404,
                detail="Physical file not found."
            )

        key_points = await extract_key_points(
            file_path=file_record.file_path
        )

        return {
            "success": True,
            "file_id": file_record.id,
            "filename": file_record.original_filename,
            "key_points": key_points
        }

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception:
        import traceback
        traceback.print_exc()

        raise HTTPException(
            status_code=500,
            detail="Unable to extract document key points."
        )


# =====================================================
# ANALYZE AN UPLOADED IMAGE
# =====================================================

@router.post("/analyze-image/{file_id}")
async def analyze_uploaded_image(
    file_id: int,
    request: ImageQuestionRequest,
    db: Session = Depends(get_db)
):
    try:
        # Find the uploaded image in the database
        file_record = (
            db.query(FileModel)
            .filter(FileModel.id == file_id)
            .first()
        )

        if not file_record:
            raise HTTPException(
                status_code=404,
                detail="Image record not found."
            )

        # Verify the physical image exists
        if not os.path.isfile(file_record.file_path):
            raise HTTPException(
                status_code=404,
                detail="Physical image file not found."
            )

        # Analyze the image using the vision service
        answer = await analyze_image(
            file_path=file_record.file_path,
            question=request.question
        )

        return {
            "success": True,
            "file_id": file_record.id,
            "filename": file_record.original_filename,
            "question": request.question,
            "answer": answer
        }

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except FileNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except Exception:
        import traceback
        traceback.print_exc()

        raise HTTPException(
            status_code=500,
            detail="Unable to analyze the image."
        )