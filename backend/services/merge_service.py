from pathlib import Path
from copy import copy, deepcopy

import pymupdf
from docx import Document
from openpyxl import Workbook, load_workbook

SUPPORTED_MERGE_TYPES = {".pdf", ".docx", ".xlsx"}
MERGE_METADATA = {
    ".pdf": ("pdf", "application/pdf", "Merged PDF document"),
    ".docx": ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "Merged Word document"),
    ".xlsx": ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "Merged Excel workbook"),
}


def merge_pdf_files(file_paths: list[str], output_path: str) -> None:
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
                raise ValueError(f"Unable to open {path.name}. It may be corrupted.") from exc
            try:
                if source_pdf.page_count == 0:
                    raise ValueError(f"{path.name} contains no pages.")
                merged_pdf.insert_pdf(source_pdf)
            finally:
                source_pdf.close()
        merged_pdf.save(output_path)
    finally:
        merged_pdf.close()


def merge_word_files(file_paths: list[str], output_path: str) -> None:
    """Append DOCX paragraphs and tables. Embedded images/charts and external relationships are not copied."""
    if len(file_paths) < 2:
        raise ValueError("Select at least two Word files to merge.")
    merged_document = Document(file_paths[0])
    for source_path in file_paths[1:]:
        source_document = Document(source_path)
        merged_document.add_page_break()
        for element in source_document.element.body:
            if element.tag.endswith("}sectPr"):
                continue
            merged_document.element.body.insert(
                len(merged_document.element.body) - 1, deepcopy(element)
            )
    merged_document.save(output_path)


def merge_excel_files(file_paths: list[str], output_path: str) -> None:
    """Combine XLSX worksheets; charts, images, macros, pivot tables and external links are not copied."""
    if len(file_paths) < 2:
        raise ValueError("Select at least two Excel files to merge.")
    output_workbook = Workbook()
    output_workbook.remove(output_workbook.active)
    used_names = set()
    try:
        for source_path in file_paths:
            source_workbook = load_workbook(source_path, data_only=False, read_only=False)
            try:
                for source_sheet in source_workbook.worksheets:
                    base_name = source_sheet.title[:31]
                    new_name, suffix = base_name, 2
                    while new_name.lower() in used_names:
                        suffix_text = f"_{suffix}"
                        new_name = f"{base_name[:31-len(suffix_text)]}{suffix_text}"
                        suffix += 1
                    used_names.add(new_name.lower())
                    target_sheet = output_workbook.create_sheet(title=new_name)
                    for row in source_sheet.iter_rows():
                        for source_cell in row:
                            target_cell = target_sheet.cell(row=source_cell.row, column=source_cell.column, value=source_cell.value)
                            if source_cell.has_style:
                                target_cell.font = copy(source_cell.font)
                                target_cell.fill = copy(source_cell.fill)
                                target_cell.border = copy(source_cell.border)
                                target_cell.alignment = copy(source_cell.alignment)
                                target_cell.number_format = source_cell.number_format
                                target_cell.protection = copy(source_cell.protection)
                            if source_cell.hyperlink:
                                target_cell.hyperlink = copy(source_cell.hyperlink)
                            if source_cell.comment:
                                target_cell.comment = copy(source_cell.comment)
                    for merged_range in source_sheet.merged_cells.ranges:
                        target_sheet.merge_cells(str(merged_range))
                    for key, dimension in source_sheet.column_dimensions.items():
                        target_dimension = target_sheet.column_dimensions[key]
                        target_dimension.width = dimension.width
                        target_dimension.hidden = dimension.hidden
                        target_dimension.bestFit = dimension.bestFit
                    for key, dimension in source_sheet.row_dimensions.items():
                        target_dimension = target_sheet.row_dimensions[key]
                        target_dimension.height = dimension.height
                        target_dimension.hidden = dimension.hidden
                    target_sheet.freeze_panes = source_sheet.freeze_panes
                    target_sheet.sheet_view.showGridLines = source_sheet.sheet_view.showGridLines
                    target_sheet.sheet_properties = copy(source_sheet.sheet_properties)
                    target_sheet.sheet_format = copy(source_sheet.sheet_format)
            finally:
                source_workbook.close()
        if not output_workbook.worksheets:
            raise ValueError("The selected Excel files do not contain worksheets.")
        output_workbook.save(output_path)
    finally:
        output_workbook.close()


def merge_files(file_paths: list[str], output_path: str, extension: str) -> None:
    extension = extension.lower()
    if extension == ".pdf":
        merge_pdf_files(file_paths, output_path)
    elif extension == ".docx":
        merge_word_files(file_paths, output_path)
    elif extension == ".xlsx":
        merge_excel_files(file_paths, output_path)
    else:
        raise ValueError("Only PDF, DOCX and XLSX files can be merged.")