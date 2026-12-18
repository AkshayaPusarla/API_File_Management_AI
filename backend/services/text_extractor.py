import os
import csv
import zipfile
import tempfile
from pathlib import Path

import pymupdf
from docx import Document
from openpyxl import load_workbook

# Extensions that can be read as plain text
TEXT_EXTENSIONS = {
    ".txt", ".text", ".md", ".rst",
    ".py", ".java", ".js", ".jsx",
    ".ts", ".tsx", ".html", ".css",
    ".xml", ".json", ".yaml", ".yml",
    ".toml", ".ini", ".sql", ".sh",
    ".bat", ".ps1", ".log", ".properties",
    ".c", ".cpp", ".h", ".cs",
    ".go", ".php", ".rb", ".kt",
}

# Document formats supported by the text-only ZIP extractor.
# Image files are analyzed separately by document_qa_service.py.
ZIP_SUPPORTED_EXTENSIONS = TEXT_EXTENSIONS | {
    ".pdf", ".docx", ".xlsx", ".xlsm", ".xls", ".csv",
}

MAX_ZIP_FILES = 100
MAX_ZIP_MEMBER_SIZE = 10 * 1024 * 1024
MAX_ZIP_TOTAL_SIZE = 50 * 1024 * 1024
COPY_CHUNK_SIZE = 1024 * 1024


def extract_pdf(file_path: str) -> str:
    extracted_text = []
    with pymupdf.open(file_path) as pdf:
        if pdf.is_encrypted:
            raise ValueError("Password-protected PDFs are not supported.")
        for page_number, page in enumerate(pdf, start=1):
            page_text = page.get_text("text")
            if page_text.strip():
                extracted_text.append(
                    f"\n--- Page {page_number} ---\n{page_text}"
                )
    return "\n".join(extracted_text).strip()


def extract_docx_images(file_path: str, output_dir: str) -> list[str]:
    """
    Extract embedded images from a DOCX file.
    Returns the paths of extracted images.
    """
    os.makedirs(output_dir, exist_ok=True)
    extracted_images = []

    supported_extensions = {
        ".png", ".jpg", ".jpeg", ".webp", ".ppm"
    }

    with zipfile.ZipFile(file_path, "r") as archive:
        media_files = [
            item for item in archive.infolist()
            if item.filename.startswith("word/media/")
            and not item.is_dir()
        ]

        for index, item in enumerate(media_files, start=1):
            extension = Path(item.filename).suffix.lower()

            if extension not in supported_extensions:
                continue

            if item.flag_bits & 0x1:
                continue

            if item.file_size > MAX_ZIP_MEMBER_SIZE:
                continue

            output_path = os.path.join(
                output_dir,
                f"docx_image_{index}{extension}"
            )

            try:
                with archive.open(item) as source:
                    written = 0

                    with open(output_path, "wb") as target:
                        while True:
                            chunk = source.read(COPY_CHUNK_SIZE)
                            if not chunk:
                                break

                            written += len(chunk)

                            if written > MAX_ZIP_MEMBER_SIZE:
                                raise ValueError(
                                    "Embedded image exceeds 10 MB limit."
                                )

                            target.write(chunk)

                extracted_images.append(output_path)

            except Exception:
                if os.path.exists(output_path):
                    os.remove(output_path)

    return extracted_images

def extract_docx(file_path: str) -> str:
    document = Document(file_path)
    extracted_text = []

    for paragraph in document.paragraphs:
        if paragraph.text.strip():
            extracted_text.append(paragraph.text)

    for table in document.tables:
        for row in table.rows:
            extracted_text.append(
                " | ".join(cell.text for cell in row.cells)
            )

    return "\n".join(extracted_text).strip()


def extract_excel(file_path: str) -> str:
    workbook = load_workbook(
        file_path,
        read_only=True,
        data_only=True,
    )
    extracted_text = []

    try:
        for sheet in workbook.worksheets:
            extracted_text.append(f"\n--- Sheet: {sheet.title} ---")
            for row in sheet.iter_rows(values_only=True):
                values = [str(value) for value in row if value is not None]
                if values:
                    extracted_text.append(" | ".join(values))
    finally:
        workbook.close()

    return "\n".join(extracted_text).strip()


def extract_legacy_excel(file_path: str) -> str:
    import xlrd

    workbook = xlrd.open_workbook(file_path)
    extracted_text = []

    for sheet in workbook.sheets():
        extracted_text.append(f"\n--- Sheet: {sheet.name} ---")
        for row_index in range(sheet.nrows):
            values = [
                str(value)
                for value in sheet.row_values(row_index)
                if value != ""
            ]
            if values:
                extracted_text.append(" | ".join(values))

    return "\n".join(extracted_text).strip()


def extract_text_file(file_path: str) -> str:
    with open(
        file_path,
        "r",
        encoding="utf-8-sig",
        errors="replace",
    ) as file:
        return file.read().strip()


def extract_csv(file_path: str) -> str:
    extracted_text = []
    with open(
        file_path,
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as file:
        for row in csv.reader(file):
            extracted_text.append(" | ".join(row))
    return "\n".join(extracted_text).strip()


def _copy_zip_member_safely(archive, info, destination: str) -> int:
    """Copy one ZIP member to a generated path with actual-byte limits."""
    if info.flag_bits & 0x1:
        raise ValueError("Encrypted ZIP entries are not supported.")
    if info.file_size > MAX_ZIP_MEMBER_SIZE:
        raise ValueError(
            f"ZIP member exceeds the 10 MB limit: {Path(info.filename).name}"
        )

    written = 0
    with archive.open(info, "r") as source, open(destination, "wb") as target:
        while True:
            chunk = source.read(COPY_CHUNK_SIZE)
            if not chunk:
                break
            written += len(chunk)
            if written > MAX_ZIP_MEMBER_SIZE:
                raise ValueError("ZIP member exceeded its extraction limit.")
            target.write(chunk)
    return written


def extract_zip(file_path: str) -> str:
    """
    Safely extract text from supported document members in a ZIP.
    Images are intentionally skipped here; multimodal ZIP processing
    is handled by document_qa_service.py.
    """
    extracted_documents = []
    total_uncompressed_size = 0

    with zipfile.ZipFile(file_path, "r") as archive:
        members = [info for info in archive.infolist() if not info.is_dir()]

        if len(members) > MAX_ZIP_FILES:
            raise ValueError(
                f"ZIP contains too many files. Maximum allowed: {MAX_ZIP_FILES}."
            )

        with tempfile.TemporaryDirectory(prefix="fileflow_extract_") as temp_dir:
            for index, info in enumerate(members):
                if info.flag_bits & 0x1:
                    continue

                extension = Path(info.filename).suffix.lower()
                if extension not in ZIP_SUPPORTED_EXTENSIONS:
                    continue

                if info.file_size > MAX_ZIP_MEMBER_SIZE:
                    extracted_documents.append(
                        f"\n--- Archive file: {Path(info.filename).name} ---\n"
                        "Skipped: file exceeds the 10 MB limit."
                    )
                    continue

                if total_uncompressed_size + info.file_size > MAX_ZIP_TOTAL_SIZE:
                    extracted_documents.append(
                        "\nStopped processing because the ZIP extraction "
                        "limit of 50 MB was reached."
                    )
                    break

                safe_path = os.path.join(
                    temp_dir,
                    f"archive_file_{index}{extension}",
                )

                try:
                    actual_size = _copy_zip_member_safely(
                        archive, info, safe_path
                    )
                    total_uncompressed_size += actual_size

                    content = extract_text(safe_path)
                    if content.strip():
                        extracted_documents.append(
                            f"\n--- Archive file: {Path(info.filename).name} ---\n"
                            f"{content}"
                        )

                except (
                    ValueError,
                    RuntimeError,
                    OSError,
                    zipfile.BadZipFile,
                ) as error:
                    extracted_documents.append(
                        f"\n--- Archive file: {Path(info.filename).name} ---\n"
                        f"Content could not be extracted: {error}"
                    )
                finally:
                    if os.path.exists(safe_path):
                        os.remove(safe_path)

    if not extracted_documents:
        raise ValueError(
            "No readable supported documents were found in this ZIP archive."
        )

    return "\n".join(extracted_documents).strip()


def extract_text(file_path: str) -> str:
    """Identify the uploaded file format and extract readable content."""
    if not os.path.isfile(file_path):
        raise FileNotFoundError("Uploaded file not found.")

    extension = Path(file_path).suffix.lower()

    if extension == ".pdf":
        text = extract_pdf(file_path)
    elif extension == ".docx":
        text = extract_docx(file_path)
    elif extension in {".xlsx", ".xlsm"}:
        text = extract_excel(file_path)
    elif extension == ".xls":
        text = extract_legacy_excel(file_path)
    elif extension == ".csv":
        text = extract_csv(file_path)
    elif extension == ".zip":
        text = extract_zip(file_path)
    elif extension in TEXT_EXTENSIONS:
        text = extract_text_file(file_path)
    else:
        raise ValueError(f"Unsupported file format: {extension}")

    if not text.strip():
        raise ValueError("No extractable text found in the document.")

    return text