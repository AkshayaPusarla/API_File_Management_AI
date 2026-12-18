import os
import re
import zipfile
import tempfile
import asyncio
import logging
from collections import OrderedDict
from pathlib import Path

import pymupdf
from openpyxl import load_workbook

from services.retrieval_service import retrieve_relevant_chunks
from services.text_extractor import (
    extract_text,
    extract_docx,
    extract_docx_images
)
from services.text_chunker import split_text_into_chunks
from services.ai_service import generate_response
from services.multimodal_pdf_service import process_pdf_multimodal
from services.vision_service import analyze_image

logger = logging.getLogger(__name__)

FILE_TYPES = {
    ".pdf": "PDF document",
    ".docx": "Microsoft Word document",
    ".xlsx": "Excel spreadsheet",
    ".xlsm": "Excel macro-enabled spreadsheet",
    ".xls": "Legacy Excel spreadsheet",
    ".csv": "CSV spreadsheet",
    ".txt": "Plain text file",
    ".text": "Plain text file",
    ".md": "Markdown text document",
    ".rst": "reStructuredText document",
    ".zip": "ZIP archive",
}

SUPPORTED_ZIP_DOCUMENT_EXTENSIONS = {
    ".pdf", ".docx", ".xlsx", ".xlsm", ".xls",
    ".csv", ".txt", ".text", ".md", ".rst",
}

SUPPORTED_ZIP_IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".webp", ".ppm",
}

MAX_ZIP_MEMBERS = 100
MAX_ZIP_MEMBER_SIZE = 10 * 1024 * 1024
MAX_ZIP_TOTAL_SIZE = 50 * 1024 * 1024
COPY_CHUNK_SIZE = 1024 * 1024

# Limit simultaneous external vision requests to avoid rate limits.
ZIP_PROCESSING_CONCURRENCY = 3

# In-memory cache: avoids re-running OCR/vision on every follow-up question.
ZIP_CACHE_MAX_ENTRIES = 32
_zip_content_cache = OrderedDict()
_zip_processing_tasks = {}
_zip_cache_lock = asyncio.Lock()


def _zip_file_entries(archive):
    return [
        info for info in archive.infolist()
        if not info.is_dir()
    ]


def _zip_cache_key(file_path: str):
    stat = os.stat(file_path)

    return (
        os.path.abspath(file_path),
        stat.st_mtime_ns,
        stat.st_size,
    )


def _cache_zip_content(key, content: str):
    _zip_content_cache[key] = content
    _zip_content_cache.move_to_end(key)

    while len(_zip_content_cache) > ZIP_CACHE_MAX_ENTRIES:
        _zip_content_cache.popitem(last=False)


def get_file_metadata(
    file_path: str,
    display_filename: str = None
) -> dict:
    """Collect file metadata without exposing internal storage filenames."""

    extension = os.path.splitext(file_path)[1].lower()

    metadata = {
        "filename": display_filename or "Uploaded file",
        "file_type": FILE_TYPES.get(extension, "Unknown file type"),
        "extension": extension,
        "file_size_kb": round(
            os.path.getsize(file_path) / 1024,
            2
        ),
    }

    if extension == ".pdf":

        with pymupdf.open(file_path) as pdf:
            metadata["page_count"] = len(pdf)

    elif extension in {".xlsx", ".xlsm"}:

        workbook = load_workbook(
            file_path,
            read_only=True,
            data_only=True
        )

        try:
            metadata["sheet_count"] = len(workbook.sheetnames)
            metadata["sheet_names"] = workbook.sheetnames

            metadata["sheets"] = {
                sheet.title: {
                    "rows": sheet.max_row,
                    "columns": sheet.max_column,
                }
                for sheet in workbook.worksheets
            }

        finally:
            workbook.close()

    elif extension == ".xls":

        import xlrd

        workbook = xlrd.open_workbook(file_path)

        metadata["sheet_count"] = workbook.nsheets
        metadata["sheet_names"] = workbook.sheet_names()

        metadata["sheets"] = {
            sheet.name: {
                "rows": sheet.nrows,
                "columns": sheet.ncols
            }
            for sheet in workbook.sheets()
        }

    elif extension == ".zip":

        with zipfile.ZipFile(file_path, "r") as archive:

            entries = _zip_file_entries(archive)

            non_encrypted = [
                x for x in entries
                if not (x.flag_bits & 0x1)
            ]

            documents = [
                x for x in non_encrypted
                if Path(x.filename).suffix.lower()
                in SUPPORTED_ZIP_DOCUMENT_EXTENSIONS
            ]

            images = [
                x for x in non_encrypted
                if Path(x.filename).suffix.lower()
                in SUPPORTED_ZIP_IMAGE_EXTENSIONS
            ]

            supported = (
                SUPPORTED_ZIP_DOCUMENT_EXTENSIONS
                | SUPPORTED_ZIP_IMAGE_EXTENSIONS
            )

            unsupported = [
                x for x in non_encrypted
                if Path(x.filename).suffix.lower() not in supported
            ]

            encrypted = [
                x for x in entries
                if x.flag_bits & 0x1
            ]

            metadata.update({
                "archive_total_file_count": len(entries),
                "archive_file_count": len(documents) + len(images),
                "archive_document_count": len(documents),
                "archive_image_count": len(images),
                "archive_unsupported_count": len(unsupported),
                "archive_encrypted_count": len(encrypted),

                "archive_files": [
                    Path(x.filename).name for x in entries
                ],

                "archive_document_files": [
                    Path(x.filename).name for x in documents
                ],

                "archive_image_files": [
                    Path(x.filename).name for x in images
                ],

                "archive_unsupported_files": [
                    Path(x.filename).name for x in unsupported
                ],
            })

    return metadata


def is_overview_question(question: str) -> bool:

    question = question.lower().strip()

    overview_phrases = [
        "give me an overview",
        "provide an overview",
        "summarize this document",
        "summarize this file",
        "summarize the documents inside",
        "what is this document about",
        "what is this file about",
        "what is this zip about",
        "tell me about this file",
        "tell me what this file is about",
        "what does this file contain",
        "what is in this file",
        "what's in this file",
        "what is inside this file",
        "what is inside this zip",
        "what does this zip contain",
        "give me the contents of this file",
        "explain the contents of this archive",
        "what is the file about",
        "what is the main objective of this report",
        "what is the main objective of this file",
        "what is the purpose of this report",
        "what is this spreadsheet about",
        "what is the main purpose of this spreadsheet",
        "explain the main objective of this document",
        "what are the key findings in this report",

        # Image-related overview questions
        "describe this image",
        "describe the image",
        "tell me about this image",
        "what is shown in this image",
        "what does this picture show",
        "explain this picture",
        "summarize the images",
    ]

    if any(
        phrase in question
        for phrase in overview_phrases
    ):
        return True

    action = (
        r"\b(explain|describe|overview|summarize|summarise)\b"
    )

    target = (
        r"\b(file|document|spreadsheet|excel|pdf|text|"
        r"markdown|archive|zip|image|picture|photo)\b"
    )

    return bool(
        re.search(action, question)
        and re.search(target, question)
    )


def is_metadata_question(question: str) -> bool:

    question = question.lower()

    keywords = [
        "file type",
        "file format",
        "file extension",
        "file size",
        "how many pages",
        "number of pages",
        "page count",
        "how many sheets",
        "number of sheets",
        "worksheets",
        "sheet names",
        "how many files",
        "number of files",
        "files inside",
        "contents of the archive",
        "what files are included",
        "list the files",
        "list files",
        "which files are inside",
    ]

    return any(
        keyword in question
        for keyword in keywords
    )


def format_metadata(metadata: dict) -> str:

    details = [
        f"File name: {metadata['filename']}",
        f"File type: {metadata['file_type']}",
        f"File size: {metadata['file_size_kb']} KB",
    ]

    if "page_count" in metadata:
        details.append(
            f"Number of pages: {metadata['page_count']}"
        )

    if "sheet_count" in metadata:

        details.append(
            f"Number of worksheets: {metadata['sheet_count']}"
        )

        details.append(
            f"Worksheet names: {', '.join(metadata['sheet_names'])}"
        )

        for name, info in metadata["sheets"].items():

            details.append(
                f"Sheet '{name}': "
                f"{info['rows']} rows and "
                f"{info['columns']} columns"
            )

    if "archive_total_file_count" in metadata:

        details.extend([
            f"Total files in archive: {metadata['archive_total_file_count']}",
            f"Supported documents: {metadata['archive_document_count']}",
            f"Supported images: {metadata['archive_image_count']}",
            f"Unsupported files: {metadata['archive_unsupported_count']}",
            f"Encrypted files: {metadata['archive_encrypted_count']}",
        ])

        for key, label in (
            ("archive_files", "All archive files"),
            ("archive_document_files", "Document files"),
            ("archive_image_files", "Image files"),
            ("archive_unsupported_files", "Unsupported files"),
        ):

            if metadata.get(key):
                details.append(
                    f"{label}: {', '.join(metadata[key])}"
                )

    return "\n".join(details)


def format_conversation_history(conversation_history):

    if not conversation_history:
        return "No previous conversation."

    messages = []

    for message in conversation_history[-8:]:

        role = message.get("role", "").lower()
        content = message.get("content", "").strip()

        if role in {"user", "assistant"} and content:

            speaker = (
                "User" if role == "user"
                else "Assistant"
            )

            messages.append(
                f"{speaker}: {content[:4000]}"
            )

    return "\n".join(messages) or "No previous conversation."


def _copy_zip_member_safely(
    archive,
    info,
    destination
):
    """Copy a member to a generated path and enforce actual byte limits."""

    if info.flag_bits & 0x1:
        raise ValueError(
            "Encrypted ZIP entries are not supported."
        )

    if info.file_size > MAX_ZIP_MEMBER_SIZE:
        raise ValueError(
            "ZIP member exceeds the 10 MB size limit."
        )

    copied = 0

    with archive.open(info, "r") as source, open(
        destination,
        "wb"
    ) as target:

        while True:

            chunk = source.read(COPY_CHUNK_SIZE)

            if not chunk:
                break

            copied += len(chunk)

            if copied > MAX_ZIP_MEMBER_SIZE:
                raise ValueError(
                    "ZIP member exceeds the 10 MB size limit."
                )

            target.write(chunk)

    return copied


# ============================================================
# DOCX MULTIMODAL PROCESSING
# ============================================================

async def process_docx_multimodal(
    file_path: str
) -> str:
    """
    Extract text and embedded images from a DOCX file.
    Image descriptions are generated by the configured vision model.
    """

    sections = []

    # Step 1: Extract paragraphs and tables.
    try:

        document_text = await asyncio.to_thread(
            extract_docx,
            file_path
        )

        if document_text and document_text.strip():

            sections.append(
                "[DOCX text]\n" + document_text.strip()
            )

    except Exception as exc:

        logger.exception(
            "Could not extract text from DOCX: %s",
            file_path
        )

        sections.append(
            "[DOCX text]\nText extraction failed: "
            f"{type(exc).__name__}: {exc}"
        )

    # Step 2: Extract embedded images.
    # Temporary files remain available until vision analysis finishes.

    with tempfile.TemporaryDirectory(
        prefix="fileflow_docx_"
    ) as temp_dir:

        try:

            image_paths = await asyncio.to_thread(
                extract_docx_images,
                file_path,
                temp_dir
            )

        except Exception as exc:

            logger.exception(
                "Could not extract embedded DOCX images: %s",
                file_path
            )

            image_paths = []

            sections.append(
                "[DOCX images]\nImage extraction failed: "
                f"{type(exc).__name__}: {exc}"
            )

        semaphore = asyncio.Semaphore(
            ZIP_PROCESSING_CONCURRENCY
        )

        async def describe_one_image(
            image_path: str
        ) -> str:

            image_name = os.path.basename(image_path)

            async with semaphore:

                try:

                    description = await analyze_image(
                        image_path,
                        (
                            "Describe this image accurately. "
                            "Include visible objects, people, diagrams, "
                            "charts, scene details and readable text. "
                            "Do not guess information that is not visible."
                        ),
                    )

                    if (
                        not description
                        or not description.strip()
                    ):
                        raise ValueError(
                            "Vision model returned an empty description."
                        )

                    return (
                        f"[Embedded image: {image_name}]\n"
                        f"{description.strip()}"
                    )

                except Exception as exc:

                    logger.exception(
                        "Failed to analyze embedded DOCX image %s",
                        image_name
                    )

                    return (
                        f"[Embedded image: {image_name}]\n"
                        "Image analysis failed: "
                        f"{type(exc).__name__}: {exc}"
                    )

        if image_paths:

            # gather preserves the order in which images were extracted.
            image_descriptions = await asyncio.gather(
                *(
                    describe_one_image(path)
                    for path in image_paths
                )
            )

            sections.extend(image_descriptions)

        else:

            sections.append(
                "[DOCX images]\n"
                "No supported embedded images were found."
            )

    # Step 3: Combine text and image descriptions.
    combined_content = "\n\n".join(
        section
        for section in sections
        if section.strip()
    )

    if not combined_content.strip():

        return (
            "No readable text or supported embedded images "
            "were found in this DOCX."
        )

    return combined_content


# ============================================================
# ZIP MEMBER PROCESSING
# ============================================================

async def _process_one_zip_member(
    display_name: str,
    extension: str,
    temp_path: str,
    semaphore: asyncio.Semaphore,
) -> str:
    """Analyze one extracted ZIP member, with bounded concurrency."""

    async with semaphore:

        try:

            if extension in SUPPORTED_ZIP_IMAGE_EXTENSIONS:

                description = await analyze_image(
                    temp_path,
                    (
                        "Describe this image accurately. "
                        "Include visible objects, people, scene, "
                        "readable text and relevant details. "
                        "Do not guess information that is not visible."
                    ),
                )

                if (
                    not description
                    or not description.strip()
                ):
                    raise ValueError(
                        "Vision model returned an empty description."
                    )

                return (
                    f"[Image: {display_name}]\n"
                    f"{description}"
                )

            if extension == ".pdf":

                content = await process_pdf_multimodal(
                    temp_path
                )

            elif extension == ".docx":

                content = await process_docx_multimodal(
                    temp_path
                )

            else:

                content = await asyncio.to_thread(
                    extract_text,
                    temp_path
                )

            if content and content.strip():

                return (
                    f"[Document: {display_name}]\n"
                    f"{content}"
                )

            return (
                f"[Document: {display_name}]\n"
                "No extractable text was found."
            )

        except Exception as exc:

            logger.exception(
                "Failed to process ZIP member %s",
                display_name
            )

            return (
                f"[{display_name}]\n"
                f"Unable to process this file: "
                f"{type(exc).__name__}: {exc}"
            )


async def _process_zip_archive_uncached(
    file_path: str
) -> str:
    """Extract ZIP members safely, then process them with bounded concurrency."""

    prepared_members = []
    total_uncompressed = 0
    results = []

    with zipfile.ZipFile(
        file_path,
        "r"
    ) as archive:

        entries = _zip_file_entries(archive)

        if len(entries) > MAX_ZIP_MEMBERS:

            raise ValueError(
                f"ZIP archive contains more than "
                f"{MAX_ZIP_MEMBERS} files."
            )

        supported = (
            SUPPORTED_ZIP_DOCUMENT_EXTENSIONS
            | SUPPORTED_ZIP_IMAGE_EXTENSIONS
        )

        with tempfile.TemporaryDirectory(
            prefix="fileflow_zip_"
        ) as temp_dir:

            for index, info in enumerate(
                entries,
                start=1
            ):

                display_name = Path(
                    info.filename
                ).name

                extension = Path(
                    info.filename
                ).suffix.lower()

                if info.flag_bits & 0x1:

                    results.append(
                        f"[{display_name}]\n"
                        "Skipped: encrypted archive entry."
                    )

                    continue

                if extension not in supported:

                    results.append(
                        f"[{display_name}]\n"
                        "Skipped: unsupported file format."
                    )

                    continue

                if info.file_size > MAX_ZIP_MEMBER_SIZE:

                    results.append(
                        f"[{display_name}]\n"
                        "Skipped: file exceeds the 10 MB limit."
                    )

                    continue

                if (
                    total_uncompressed + info.file_size
                    > MAX_ZIP_TOTAL_SIZE
                ):

                    results.append(
                        "Stopped processing additional files because "
                        "the archive's 50 MB extraction limit was reached."
                    )

                    break

                temp_path = os.path.join(
                    temp_dir,
                    f"member_{index}{extension}"
                )

                try:

                    actual_size = _copy_zip_member_safely(
                        archive,
                        info,
                        temp_path
                    )

                    total_uncompressed += actual_size

                    prepared_members.append(
                        (
                            display_name,
                            extension,
                            temp_path
                        )
                    )

                except Exception as exc:

                    logger.exception(
                        "Could not extract ZIP member %s",
                        display_name
                    )

                    results.append(
                        f"[{display_name}]\n"
                        f"Unable to extract this file: {exc}"
                    )

            semaphore = asyncio.Semaphore(
                ZIP_PROCESSING_CONCURRENCY
            )

            tasks = [
                _process_one_zip_member(
                    name,
                    ext,
                    path,
                    semaphore
                )
                for name, ext, path in prepared_members
            ]

            # gather preserves archive order even though tasks run concurrently.
            if tasks:

                processed = await asyncio.gather(
                    *tasks
                )

                results.extend(processed)

    if not results:

        return (
            "No supported documents or images "
            "were found in this ZIP archive."
        )

    return "\n\n".join(results)


async def process_zip_archive(
    file_path: str
) -> str:
    """
    Process a ZIP once per file version and reuse its extracted content
    for follow-up questions. Cache is process-local and bounded.
    """

    key = _zip_cache_key(file_path)

    async with _zip_cache_lock:

        cached = _zip_content_cache.get(key)

        if cached is not None:

            _zip_content_cache.move_to_end(key)

            logger.info(
                "[ZIP CACHE] Reusing cached analysis for %s",
                os.path.basename(file_path)
            )

            return cached

        task = _zip_processing_tasks.get(key)

        if task is None:

            task = asyncio.create_task(
                _process_zip_archive_uncached(file_path)
            )

            _zip_processing_tasks[key] = task

    try:

        content = await task

        async with _zip_cache_lock:

            _cache_zip_content(
                key,
                content
            )

        return content

    finally:

        async with _zip_cache_lock:

            if _zip_processing_tasks.get(key) is task:

                _zip_processing_tasks.pop(
                    key,
                    None
                )


def _remove_processing_messages(document_text: str) -> str:
    """Remove ZIP processing failures/status blocks from model context."""
    if not document_text:
        return ""

    ignored_markers = (
        "unable to process this file:",
        "unable to extract this file:",
        "image analysis failed:",
        "text extraction failed:",
        "skipped: encrypted archive entry.",
        "skipped: unsupported file format.",
        "skipped: file exceeds the 10 mb size limit.",
        "stopped processing additional files because",
        "no extractable text was found.",
        "no supported embedded images were found.",
    )

    blocks = re.split(r"\n\s*\n", document_text)
    useful_blocks = []

    for block in blocks:
        lowered = block.lower()
        if any(marker in lowered for marker in ignored_markers):
            continue
        if block.strip():
            useful_blocks.append(block.strip())

    return "\n\n".join(useful_blocks)


def _select_overview_context(
    chunks: list,
    max_chars: int = 18000
) -> str:
    """
    Build a broad overview context without sending an unlimited prompt.
    If the archive is large, sample chunks across the whole archive rather
    than using only the first few chunks.
    """
    if not chunks:
        return ""

    total_chars = sum(len(chunk) for chunk in chunks)

    if total_chars <= max_chars:
        return "\n\n".join(chunks)

    # Keep the context within the prompt budget while sampling across
    # the archive so later files/images are not always ignored.
    selected = []
    used_chars = 0
    count = len(chunks)
    sample_count = max(1, min(count, max_chars // 700))
    indexes = sorted({
        round(i * (count - 1) / max(1, sample_count - 1))
        for i in range(sample_count)
    })

    for index in indexes:
        chunk = chunks[index]
        remaining = max_chars - used_chars
        if remaining <= 0:
            break

        if len(chunk) > remaining:
            chunk = chunk[:remaining]

        selected.append(chunk)
        used_chars += len(chunk)

    return "\n\n".join(selected)


# ============================================================
# MAIN DOCUMENT QUESTION ANSWERING
# ============================================================

async def answer_document_question(
    file_path: str,
    question: str,
    original_filename: str = None,
    conversation_history: list = None,
) -> str:
    """Answer questions about uploaded documents and ZIP archives."""

    metadata = get_file_metadata(
        file_path,
        display_filename=original_filename,
    )

    # Metadata questions do not invoke vision or document extraction.
    if is_metadata_question(question):

        prompt = f"""
You are a document metadata assistant.

Answer using only this verified metadata.
If information is unavailable, say so.
Do not invent file counts or archive contents.

For ZIP questions asking how many files are inside,
use the total file count.

File metadata:
{format_metadata(metadata)}

User question:
{question}

Answer:
"""

        return await generate_response(prompt)

    extension = Path(
        file_path
    ).suffix.lower()

    if extension == ".pdf":

        document_text = await process_pdf_multimodal(
            file_path
        )

    elif extension == ".zip":

        document_text = await process_zip_archive(
            file_path
        )

    elif extension == ".docx":

        document_text = await process_docx_multimodal(
            file_path
        )

    else:

        document_text = await asyncio.to_thread(
            extract_text,
            file_path
        )

    # Remove internal processing errors/status messages before asking
    # the language model to describe the actual file contents.
    clean_document_text = _remove_processing_messages(document_text)

    chunks = split_text_into_chunks(
        clean_document_text,
        chunk_size=1000,
        overlap=150,
    )

    if not chunks:

        return (
            "I couldn't find readable document content or successfully "
            "analyzed images in this file."
        )

    overview = is_overview_question(question)

    if overview:

        context = _select_overview_context(chunks)

    else:

        selected_chunks = retrieve_relevant_chunks(
            file_path=file_path,
            question=question,
            top_k=3,
            document_text=clean_document_text,
        )

        if not selected_chunks:
            selected_chunks = chunks[:5]

        context = "\n\n".join(selected_chunks)

    conversation_context = format_conversation_history(
        conversation_history
    )

    if overview and extension == ".zip":
        response_instructions = """
For this ZIP overview, use this exact structure:

**Overview**
Write one short paragraph describing what the archive contains.

**Key Points**
- Give the most important topics or findings.
- Combine related information from documents and image descriptions.
- Mention meaningful patterns or connections only when supported.

**Overall Purpose**
Explain the archive's likely purpose only when the contents provide
clear evidence. Otherwise say that the purpose cannot be determined
from the available content.

Keep the answer concise and easy to read. Do not create a file-by-file
table or list every filename unless the user explicitly asks for that.
Do not mention internal processing errors, skipped files, rate limits,
or unavailable descriptions as if they were part of the archive.
"""
    else:
        response_instructions = """
Answer the user's specific question directly and clearly.
Use short paragraphs or bullets when useful. Do not add unrelated
file-by-file reports or processing details.
"""

    prompt = f"""
You are FileFlow AI, an intelligent document assistant.

FILE INFORMATION:
{format_metadata(metadata)}

RELEVANT EXTRACTED CONTENT:
{context}

PREVIOUS CONVERSATION:
{conversation_context}

USER QUESTION:
{question}

INSTRUCTIONS:
1. Use only the supplied extracted content, image descriptions
   and verified file metadata.
2. For ZIP archives, consider both document text and successfully
   analyzed image descriptions.
3. Preserve names, dates, numbers and values exactly when available.
4. If the answer is not supported by the extracted content, say so.
5. Never invent information or infer details that are not visible
   or stated in the source.
6. Do not reveal internal server paths, UUIDs or storage filenames.
7. Use conversation history only to understand follow-up references;
   do not treat previous assistant answers as verified facts.

{response_instructions}

Answer:
"""

    return await generate_response(prompt)