import os
import uuid
from pathlib import Path

import pymupdf
from pdf2docx import Converter
from docx import Document
from openpyxl import load_workbook, Workbook
from PIL import Image


# =====================================================
# CONFIGURATION
# =====================================================

SUPPORTED_CONVERSIONS = {
    ".pdf": [".docx", ".png", ".jpg", ".txt"],
    ".docx": [".pdf", ".txt"],
    ".xlsx": [".csv", ".pdf"],
    ".csv": [".xlsx"],
    ".png": [".jpg", ".pdf"],
    ".jpg": [".png", ".pdf"],
    ".jpeg": [".png", ".pdf"],
}


# =====================================================
# HELPERS
# =====================================================

def get_output_path(output_dir: str, extension: str) -> str:
    os.makedirs(output_dir, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{extension}"
    return os.path.join(output_dir, filename)


def normalize_extension(extension: str) -> str:
    extension = (extension or "").strip().lower()
    if not extension:
        raise ValueError("Target format is required.")
    if not extension.startswith("."):
        extension = f".{extension}"
    if extension == ".jpeg":
        return ".jpg"
    return extension


def validate_conversion(source_path: str, target_extension: str):
    if not os.path.isfile(source_path):
        raise FileNotFoundError("Source file not found.")

    source_extension = Path(source_path).suffix.lower()
    target_extension = normalize_extension(target_extension)

    if target_extension not in SUPPORTED_CONVERSIONS.get(
        source_extension, []
    ):
        supported = SUPPORTED_CONVERSIONS.get(source_extension, [])
        supported_text = ", ".join(ext.lstrip(".").upper() for ext in supported)
        if not supported_text:
            supported_text = "none"
        raise ValueError(
            f"Conversion from {source_extension or 'unknown format'} "
            f"to {target_extension} is not supported. "
            f"Available target formats: {supported_text}."
        )


def validate_output_file(output_path: str):
    if not os.path.isfile(output_path):
        raise RuntimeError("Conversion did not produce an output file.")
    if os.path.getsize(output_path) == 0:
        raise RuntimeError("Converted file is empty.")


# =====================================================
# PDF CONVERSIONS
# =====================================================

def pdf_to_docx(source_path: str, output_path: str):
    converter = Converter(source_path)
    try:
        converter.convert(output_path)
    finally:
        converter.close()


def pdf_to_images(source_path: str, output_dir: str, image_format: str):
    output_files = []
    document = pymupdf.open(source_path)

    try:
        for page_number, page in enumerate(document, start=1):
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2))
            extension = ".png" if image_format == "png" else ".jpg"
            output_path = get_output_path(output_dir, extension)

            if image_format == "jpg":
                pixmap.save(output_path, jpg_quality=90)
            else:
                pixmap.save(output_path)

            validate_output_file(output_path)
            output_files.append(output_path)
    except Exception:
        for path in output_files:
            if os.path.exists(path):
                os.remove(path)
        raise
    finally:
        document.close()

    return output_files


def pdf_to_txt(source_path: str, output_path: str):
    document = pymupdf.open(source_path)
    try:
        with open(output_path, "w", encoding="utf-8") as file:
            for page_number, page in enumerate(document, start=1):
                file.write(f"\\n--- Page {page_number} ---\\n")
                file.write(page.get_text())
    finally:
        document.close()


# =====================================================
# WORD CONVERSIONS
# =====================================================

def docx_to_txt(source_path: str, output_path: str):
    document = Document(source_path)
    with open(output_path, "w", encoding="utf-8") as file:
        for paragraph in document.paragraphs:
            file.write(paragraph.text + "\\n")
        for table in document.tables:
            for row in table.rows:
                file.write(" | ".join(cell.text for cell in row.cells) + "\\n")


def docx_to_pdf(source_path: str, output_path: str):
    import office2pdf

    result = office2pdf.convert_path(source_path)
    pdf_data = result.pdf

    if not isinstance(pdf_data, bytes):
        raise RuntimeError("Unexpected PDF output from office2pdf.")

    with open(output_path, "wb") as file:
        file.write(pdf_data)


# =====================================================
# EXCEL AND CSV CONVERSIONS
# =====================================================

def xlsx_to_csv(source_path: str, output_path: str):
    import csv

    workbook = load_workbook(
        source_path,
        read_only=True,
        data_only=True
    )
    try:
        worksheet = workbook.active
        with open(
            output_path, "w", newline="", encoding="utf-8-sig"
        ) as file:
            writer = csv.writer(file)
            for row in worksheet.iter_rows(values_only=True):
                writer.writerow(row)
    finally:
        workbook.close()


def csv_to_xlsx(source_path: str, output_path: str):
    import csv

    workbook = Workbook()
    worksheet = workbook.active
    try:
        with open(
            source_path, "r", newline="", encoding="utf-8-sig"
        ) as file:
            reader = csv.reader(file)
            for row in reader:
                worksheet.append(row)
        workbook.save(output_path)
    finally:
        workbook.close()


def xlsx_to_pdf(source_path: str, output_path: str):
    import office2pdf

    result = office2pdf.convert_path(source_path)
    pdf_data = result.pdf

    if not isinstance(pdf_data, bytes):
        raise RuntimeError("Unexpected PDF output from office2pdf.")

    with open(output_path, "wb") as file:
        file.write(pdf_data)


# =====================================================
# IMAGE CONVERSIONS
# =====================================================

def convert_image(source_path: str, output_path: str, target_extension: str):
    with Image.open(source_path) as image:
        if target_extension in [".jpg", ".jpeg"]:
            image.convert("RGB").save(output_path, "JPEG", quality=90)
        elif target_extension == ".png":
            image.save(output_path, "PNG")
        else:
            raise ValueError(f"Unsupported image target: {target_extension}")


def image_to_pdf(source_path: str, output_path: str):
    with Image.open(source_path) as image:
        image.convert("RGB").save(output_path, "PDF")


# =====================================================
# MAIN CONVERSION FUNCTION
# =====================================================

def convert_file(source_path: str, target_extension: str, output_dir: str):
    target_extension = normalize_extension(target_extension)
    validate_conversion(source_path, target_extension)
    os.makedirs(output_dir, exist_ok=True)

    source_extension = Path(source_path).suffix.lower()

    # PDF -> PNG/JPG produces one output image per page.
    if source_extension == ".pdf" and target_extension in [".png", ".jpg"]:
        return pdf_to_images(
            source_path,
            output_dir,
            target_extension.lstrip(".")
        )

    output_path = get_output_path(output_dir, target_extension)

    try:
        if source_extension == ".pdf":
            if target_extension == ".docx":
                pdf_to_docx(source_path, output_path)
            elif target_extension == ".txt":
                pdf_to_txt(source_path, output_path)

        elif source_extension == ".docx":
            if target_extension == ".txt":
                docx_to_txt(source_path, output_path)
            elif target_extension == ".pdf":
                docx_to_pdf(source_path, output_path)

        elif source_extension == ".xlsx":
            if target_extension == ".csv":
                xlsx_to_csv(source_path, output_path)
            elif target_extension == ".pdf":
                xlsx_to_pdf(source_path, output_path)

        elif source_extension == ".csv":
            if target_extension == ".xlsx":
                csv_to_xlsx(source_path, output_path)

        elif source_extension in [".png", ".jpg", ".jpeg"]:
            if target_extension == ".pdf":
                image_to_pdf(source_path, output_path)
            else:
                convert_image(source_path, output_path, target_extension)

        validate_output_file(output_path)
        return [output_path]

    except Exception:
        if os.path.exists(output_path):
            os.remove(output_path)
        raise