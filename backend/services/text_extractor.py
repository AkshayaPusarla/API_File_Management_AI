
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
    ".go", ".php", ".rb", ".kt"
}

# File formats that can be extracted from ZIP archives
ZIP_SUPPORTED_EXTENSIONS = (
    TEXT_EXTENSIONS
    | {
        ".pdf", ".docx", ".xlsx", ".xlsm",
        ".xls", ".csv"
    }
)

# ZIP security limits
MAX_ZIP_FILES = 100
MAX_ZIP_MEMBER_SIZE = 10 * 1024 * 1024  # 10 MB per file
MAX_ZIP_TOTAL_SIZE = 50 * 1024 * 1024  # 50 MB total


def extract_pdf(file_path: str) -> str:
    extracted_text = []

    with pymupdf.open(file_path) as pdf:
        for page_number, page in enumerate(pdf, start=1):
            page_text = page.get_text("text")

            if page_text.strip():
                extracted_text.append(
                    f"\n--- Page {page_number} ---\n{page_text}"
                )

    return "\n".join(extracted_text).strip()


def extract_docx(file_path: str) -> str:
    document = Document(file_path)
    extracted_text = []

    for paragraph in document.paragraphs:
        if paragraph.text.strip():
            extracted_text.append(paragraph.text)

    for table in document.tables:
        for row in table.rows:
            row_data = [cell.text for cell in row.cells]
            extracted_text.append(" | ".join(row_data))

    return "\n".join(extracted_text).strip()


def extract_excel(file_path: str) -> str:
    workbook = load_workbook(
        file_path,
        read_only=True,
        data_only=True
    )

    extracted_text = []

    try:
        for sheet in workbook.worksheets:
            extracted_text.append(
                f"\n--- Sheet: {sheet.title} ---"
            )

            for row in sheet.iter_rows(values_only=True):
                row_values = [
                    str(value)
                    for value in row
                    if value is not None
                ]

                if row_values:
                    extracted_text.append(" | ".join(row_values))

    finally:
        workbook.close()

    return "\n".join(extracted_text).strip()


def extract_legacy_excel(file_path: str) -> str:
    import xlrd

    workbook = xlrd.open_workbook(file_path)
    extracted_text = []

    for sheet in workbook.sheets():
        extracted_text.append(
            f"\n--- Sheet: {sheet.name} ---"
        )

        for row_index in range(sheet.nrows):
            row_values = [
                str(value)
                for value in sheet.row_values(row_index)
                if value != ""
            ]

            if row_values:
                extracted_text.append(" | ".join(row_values))

    return "\n".join(extracted_text).strip()


def extract_text_file(file_path: str) -> str:
    with open(
        file_path,
        "r",
        encoding="utf-8-sig",
        errors="replace"
    ) as file:
        return file.read().strip()


def extract_csv(file_path: str) -> str:
    extracted_text = []

    with open(
        file_path,
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as file:
        reader = csv.reader(file)

        for row in reader:
            extracted_text.append(" | ".join(row))

    return "\n".join(extracted_text).strip()


def extract_zip(file_path: str) -> str:
    """
    Safely extract readable documents from a ZIP archive.

    Files are extracted into a temporary directory.
    No archive member is executed or permanently stored.
    """

    extracted_documents = []
    total_uncompressed_size = 0

    with tempfile.TemporaryDirectory() as temp_dir:

        with zipfile.ZipFile(file_path, "r") as archive:

            members = [
                info for info in archive.infolist()
                if not info.is_dir()
            ]

            if len(members) > MAX_ZIP_FILES:
                raise ValueError(
                    f"ZIP contains too many files. "
                    f"Maximum allowed: {MAX_ZIP_FILES}."
                )

            supported_members = []

            for info in members:

                # Ignore encrypted files
                if info.flag_bits & 0x1:
                    continue

                extension = Path(info.filename).suffix.lower()

                # Ignore unsupported files and nested archives
                if extension not in ZIP_SUPPORTED_EXTENSIONS:
                    continue

                # Reject unusually large individual files
                if info.file_size > MAX_ZIP_MEMBER_SIZE:
                    raise ValueError(
                        f"ZIP member exceeds the 10 MB limit: "
                        f"{Path(info.filename).name}"
                    )

                total_uncompressed_size += info.file_size

                if total_uncompressed_size > MAX_ZIP_TOTAL_SIZE:
                    raise ValueError(
                        "ZIP extracted content exceeds the 50 MB limit."
                    )

                supported_members.append(info)

            for index, info in enumerate(supported_members):

                # Use a generated temporary name instead of the
                # archive's path, preventing path traversal.
                extension = Path(info.filename).suffix.lower()

                safe_temp_path = os.path.join(
                    temp_dir,
                    f"archive_file_{index}{extension}"
                )

                written_size = 0

                with archive.open(info, "r") as source:
                    with open(safe_temp_path, "wb") as destination:

                        while True:
                            chunk = source.read(1024 * 1024)

                            if not chunk:
                                break

                            written_size += len(chunk)

                            if written_size > MAX_ZIP_MEMBER_SIZE:
                                raise ValueError(
                                    "ZIP member exceeded its extraction limit."
                                )

                            destination.write(chunk)

                # Extract text using the existing format handlers
                try:
                    content = extract_text(safe_temp_path)

                    if content.strip():
                        extracted_documents.append(
                            f"\n--- Archive file: "
                            f"{Path(info.filename).name} ---\n"
                            f"{content}"
                        )

                except (ValueError, RuntimeError, OSError) as error:
                    # A supported extension may still contain
                    # invalid or unreadable content.
                    extracted_documents.append(
                        f"\n--- Archive file: "
                        f"{Path(info.filename).name} ---\n"
                        f"Content could not be extracted: {error}"
                    )

    if not extracted_documents:
        raise ValueError(
            "No readable supported documents were found in this ZIP archive."
        )

    return "\n".join(extracted_documents).strip()


def extract_text(file_path: str) -> str:
    """
    Identifies the uploaded file format and extracts readable content.
    """

    if not os.path.isfile(file_path):
        raise FileNotFoundError("Uploaded file not found.")

    extension = os.path.splitext(file_path)[1].lower()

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
        raise ValueError(
            f"Unsupported file format: {extension}"
        )

    if not text.strip():
        raise ValueError(
            "No extractable text found in the document."
        )

    return text
