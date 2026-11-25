
import os
from pathlib import Path


# Maximum upload size: 10 MB
MAX_FILE_SIZE = 10 * 1024 * 1024


# File formats accepted for upload
ALLOWED_EXTENSIONS = {
    ".pdf",
    ".doc",
    ".docx",
    ".rtf",
    ".xlsx",
    ".xls",
    ".xlsm",
    ".csv",
    ".txt",
    ".text",
    ".md",
    ".rst",
    ".zip",
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".webp",
}


def validate_uploaded_file(
    file_path: str,
    original_filename: str
) -> bool:
    """
    Validate uploaded file existence, extension and size.

    This validates upload eligibility, not whether every
    accepted format can be processed by the AI services.
    """

    if not os.path.isfile(file_path):
        raise ValueError("Uploaded file does not exist.")

    extension = Path(original_filename).suffix.lower()

    if not extension:
        raise ValueError("File must have an extension.")

    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"File format '{extension}' is not supported for upload."
        )

    file_size = os.path.getsize(file_path)

    if file_size == 0:
        raise ValueError("Empty files cannot be uploaded.")

    if file_size > MAX_FILE_SIZE:
        raise ValueError("File size exceeds the 10 MB limit.")

    return True
