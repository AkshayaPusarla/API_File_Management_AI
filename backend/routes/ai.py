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
from services.conversion_service import SUPPORTED_CONVERSIONS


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
):
    """Create a secure, expiring confirmation token for one file operation."""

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

    try:
        # Database statistics must be calculated from actual records.
        statistics_result = build_file_statistics(db, command)

        if statistics_result is not None:
            return statistics_result

        # Step 1: Interpret the user's command.
        interpretation = await interpret_file_command(command)

        intent = interpretation["intent"]
        filename = interpretation.get("filename")
        query = interpretation.get("query")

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

            target_format = interpretation.get("target_format")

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

            target_extension = f".{target_format}"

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

            original_name = os.path.splitext(
                selected_file.original_filename
            )[0]

            preview_filename = (
                f"{original_name}_converted.{target_format}"
            )

            return {
                "success": True,
                "intent": "convert",
                "message": (
                    f"Ready to convert "
                    f"'{selected_file.original_filename}' "
                    f"to {target_format.upper()}."
                ),
                "matched_files": [
                    serialize_file_match(selected_file)
                ],
                "convert_file_id": selected_file.id,
                "source_filename": selected_file.original_filename,
                "source_extension": source_extension,
                "target_format": target_format,
                "preview_filename": preview_filename,
                "requires_selection": False,
                "requires_confirmation": True
            }

        # =====================================================
        # MERGE PDF FILES
        # =====================================================

        if intent == "merge":

            requested_filenames = interpretation.get("filenames", [])

            if (
                not isinstance(requested_filenames, list)
                or len(requested_filenames) < 2
            ):
                return {
                    "success": True,
                    "intent": "merge",
                    "message": "Please specify at least two PDF filenames to merge.",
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

                if get_file_extension(selected_file) != ".pdf":
                    return {
                        "success": True,
                        "intent": "merge",
                        "message": (
                            f"'{selected_file.original_filename}' "
                            "is not a PDF file. Only PDFs can be merged."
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

            selected_ids = [
                file.id for file in selected_files
            ]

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

            return {
                "success": True,
                "intent": "merge",
                "message": "The following PDF files are ready to be merged.",
                "matched_files": [
                    serialize_file_match(file)
                    for file in selected_files
                ],
                "merge_file_ids": selected_ids,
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

                new_filename = interpretation.get("new_filename")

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

                new_description = interpretation.get("description")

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
