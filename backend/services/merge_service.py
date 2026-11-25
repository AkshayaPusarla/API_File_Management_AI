
from pathlib import Path
import pymupdf


def merge_pdf_files(file_paths: list[str], output_path: str) -> None:
    """
    Merge multiple PDF files into a single PDF.
    Original files remain unchanged.
    """

    if len(file_paths) < 2:
        raise ValueError("Select at least two PDF files to merge.")

    merged_pdf = pymupdf.open()

    try:
        for file_path in file_paths:
            path = Path(file_path)

            if not path.is_file():
                raise ValueError(f"File not found: {path.name}")

            if path.suffix.lower() != ".pdf":
                raise ValueError(f"{path.name} is not a PDF file.")

            try:
                source_pdf = pymupdf.open(str(path))
            except Exception as exc:
                raise ValueError(
                    f"Unable to open {path.name}. It may be corrupted."
                ) from exc

            try:
                if source_pdf.page_count == 0:
                    raise ValueError(f"{path.name} contains no pages.")

                merged_pdf.insert_pdf(source_pdf)
            finally:
                source_pdf.close()

        merged_pdf.save(output_path)

    finally:
        merged_pdf.close()
