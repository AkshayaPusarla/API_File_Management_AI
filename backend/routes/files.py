import os
import uuid

import mimetypes
from pathlib import Path
from pydantic import BaseModel

from services.conversion_service import convert_file

from fastapi import (
    APIRouter,
    UploadFile,
    File,
    Form,
    Depends,
    HTTPException,
    Body
)

from fastapi.responses import FileResponse as FastAPIFileResponse

from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from database import get_db
from model import FileModel
from schemas import FileResponse, FileUpdate

from utils.file_validator import (
    validate_uploaded_file,
    MAX_FILE_SIZE
)

from services.merge_service import merge_pdf_files


router = APIRouter()

UPLOAD_DIR = "uploads"
CHUNK_SIZE = 1024 * 1024

os.makedirs(UPLOAD_DIR, exist_ok=True)


class ConvertFileRequest(BaseModel):
    target_format: str

# =====================================================
# UPLOAD FILE
# =====================================================

@router.post("/upload", response_model=FileResponse)
def upload_file(
    file: UploadFile = File(...),
    description: str = Form(None),
    db: Session = Depends(get_db)
):
    original_filename = os.path.basename(file.filename or "")

    if not original_filename:
        raise HTTPException(
            status_code=400,
            detail="File not selected"
        )

    extension = os.path.splitext(original_filename)[1].lower()

    filename = f"{uuid.uuid4().hex}{extension}"
    file_path = os.path.join(UPLOAD_DIR, filename)

    total_size = 0

    try:
        with open(file_path, "wb") as buffer:

            while True:
                chunk = file.file.read(CHUNK_SIZE)

                if not chunk:
                    break

                total_size += len(chunk)

                if total_size > MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="File size exceeds the 10 MB limit"
                    )

                buffer.write(chunk)

        validate_uploaded_file(
            file_path,
            original_filename
        )

        file_size = os.path.getsize(file_path)

        new_file = FileModel(
            filename=filename,
            original_filename=original_filename,
            file_path=file_path,
            content_type=(
                file.content_type or "application/octet-stream"
            ),
            file_size=file_size,
            description=description
        )

        db.add(new_file)
        db.commit()
        db.refresh(new_file)

        return new_file

    except HTTPException:
        db.rollback()

        if os.path.exists(file_path):
            os.remove(file_path)

        raise

    except SQLAlchemyError as error:
        db.rollback()

        if os.path.exists(file_path):
            os.remove(file_path)

        raise HTTPException(
            status_code=500,
            detail="Database error while saving the uploaded file"
        ) from error

    except OSError as error:
        db.rollback()

        if os.path.exists(file_path):
            os.remove(file_path)

        raise HTTPException(
            status_code=500,
            detail=f"File system error: {str(error)}"
        ) from error

    except Exception as error:
        db.rollback()

        if os.path.exists(file_path):
            os.remove(file_path)

        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred during file upload"
        ) from error

    finally:
        file.file.close()



# =====================================================
# MULTIPLE FILE UPLOAD
# =====================================================


@router.post("/upload-multiple")
def upload_multiple_files(
    files: list[UploadFile] = File(...),
    descriptions: list[str] = Form(default=[]),
    db: Session = Depends(get_db)
):
    """Upload multiple files with individual descriptions."""

    if not files:
        raise HTTPException(
            status_code=400,
            detail="Select at least one file."
        )

    uploaded_files = []
    failed_files = []

    for index, upload in enumerate(files):

        original_filename = os.path.basename(
            upload.filename or ""
        )

        file_path = None

        try:
            if not original_filename:
                raise ValueError("File name is missing.")

            # Match description with its corresponding file.
            description = (
                descriptions[index]
                if index < len(descriptions)
                else ""
            )

            extension = os.path.splitext(
                original_filename
            )[1].lower()

            unique_filename = (
                f"{uuid.uuid4().hex}{extension}"
            )

            file_path = os.path.join(
                UPLOAD_DIR,
                unique_filename
            )

            total_size = 0

            with open(file_path, "wb") as buffer:

                while True:
                    chunk = upload.file.read(CHUNK_SIZE)

                    if not chunk:
                        break

                    total_size += len(chunk)

                    if total_size > MAX_FILE_SIZE:
                        raise ValueError(
                            "File size exceeds the 10 MB limit."
                        )

                    buffer.write(chunk)

            validate_uploaded_file(
                file_path,
                original_filename
            )

            saved = FileModel(
                filename=unique_filename,
                original_filename=original_filename,
                file_path=file_path,
                content_type=(
                    upload.content_type
                    or "application/octet-stream"
                ),
                file_size=os.path.getsize(file_path),
                description=description.strip() or None
            )

            db.add(saved)
            db.commit()
            db.refresh(saved)

            uploaded_files.append(saved)

        except Exception as error:

            db.rollback()

            if file_path and os.path.exists(file_path):
                os.remove(file_path)

            detail = (
                error.detail
                if isinstance(error, HTTPException)
                else str(error)
            )

            failed_files.append({
                "filename": original_filename or "(unnamed file)",
                "error": detail
            })

        finally:
            try:
                upload.file.close()
            except Exception:
                pass

    return {
        "success": len(uploaded_files) > 0,
        "message": (
            f"Uploaded {len(uploaded_files)} "
            f"of {len(files)} file(s)."
        ),
        "uploaded_files": uploaded_files,
        "failed_files": failed_files,
        "uploaded_count": len(uploaded_files),
        "failed_count": len(failed_files)
    }


# =====================================================
# MERGE PDF, WORD AND EXCEL FILES
# =====================================================

from copy import copy, deepcopy
from docx import Document
from docx.oxml.text.paragraph import CT_P
from docx.oxml.table import CT_Tbl
from docx.text.paragraph import Paragraph
from docx.table import Table
from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter


def merge_word_files(file_paths: list[str], output_path: str) -> None:
    """Append paragraphs and tables from DOCX files into one DOCX.

    Text, tables and most paragraph/run formatting are retained.
    Embedded images, charts and external relationships are not copied.
    """
    merged_document = Document(file_paths[0])

    for source_path in file_paths[1:]:
        source_document = Document(source_path)

        # Add a page break between source documents.
        merged_document.add_page_break()

        for element in source_document.element.body:
            if element.tag.endswith("}sectPr"):
                continue

            copied_element = deepcopy(element)
            merged_document.element.body.insert(
                len(merged_document.element.body) - 1,
                copied_element
            )

    merged_document.save(output_path)


def merge_excel_files(file_paths: list[str], output_path: str) -> None:
    """Combine worksheets from XLSX files into one workbook.

    Copies cell values, formulas, styles, dimensions, merged cells,
    freeze panes and basic worksheet settings. Charts, images, macros,
    external links and pivot tables are not copied.
    """
    output_workbook = Workbook()
    # Remove the default empty worksheet after the first source sheet is added.
    default_sheet = output_workbook.active
    output_workbook.remove(default_sheet)

    used_names = set()

    for file_index, source_path in enumerate(file_paths, start=1):
        source_workbook = load_workbook(
            source_path,
            data_only=False,
            read_only=False
        )

        for source_sheet in source_workbook.worksheets:
            base_name = source_sheet.title[:31]
            new_name = base_name
            suffix = 2

            while new_name.lower() in used_names:
                suffix_text = f"_{suffix}"
                new_name = f"{base_name[:31-len(suffix_text)]}{suffix_text}"
                suffix += 1

            used_names.add(new_name.lower())
            target_sheet = output_workbook.create_sheet(title=new_name)

            for row in source_sheet.iter_rows():
                for source_cell in row:
                    target_cell = target_sheet.cell(
                        row=source_cell.row,
                        column=source_cell.column,
                        value=source_cell.value
                    )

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
            target_sheet.sheet_view.showGridLines = (
                source_sheet.sheet_view.showGridLines
            )
            target_sheet.sheet_properties = copy(source_sheet.sheet_properties)
            target_sheet.sheet_format = copy(source_sheet.sheet_format)

        source_workbook.close()

    if not output_workbook.worksheets:
        raise ValueError("The selected Excel files do not contain worksheets.")

    output_workbook.save(output_path)
    output_workbook.close()


@router.post("/merge", response_model=FileResponse)
def merge_files(
    file_ids: list[int] = Body(...),
    db: Session = Depends(get_db)
):
    output_path = None

    try:
        if len(file_ids) < 2:
            raise HTTPException(
                status_code=400,
                detail="Select at least two files to merge."
            )

        if len(file_ids) != len(set(file_ids)):
            raise HTTPException(
                status_code=400,
                detail="Duplicate file IDs are not allowed."
            )

        files = (
            db.query(FileModel)
            .filter(FileModel.id.in_(file_ids))
            .all()
        )

        if len(files) != len(file_ids):
            raise HTTPException(
                status_code=404,
                detail="One or more selected files were not found."
            )

        files_by_id = {file.id: file for file in files}
        selected_files = [files_by_id[file_id] for file_id in file_ids]

        supported_extensions = {".pdf", ".docx", ".xlsx"}
        extensions = [
            Path(file.original_filename or file.filename).suffix.lower()
            for file in selected_files
        ]

        if any(extension not in supported_extensions for extension in extensions):
            raise HTTPException(
                status_code=400,
                detail="Only PDF, DOCX and XLSX files can be merged."
            )

        if len(set(extensions)) != 1:
            raise HTTPException(
                status_code=400,
                detail="Please select files of the same format."
            )

        for file in selected_files:
            if not os.path.isfile(file.file_path):
                raise HTTPException(
                    status_code=404,
                    detail=f"Physical file not found: {file.original_filename}"
                )

        extension = extensions[0]
        output_names = {
            ".pdf": ("pdf", "application/pdf", "Merged PDF document"),
            ".docx": (
                "docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "Merged Word document"
            ),
            ".xlsx": (
                "xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "Merged Excel workbook"
            )
        }
        extension_name, content_type, description = output_names[extension]

        unique_filename = f"merged_{uuid.uuid4().hex}.{extension_name}"
        original_filename = (
            f"merged_document_{uuid.uuid4().hex[:8]}.{extension_name}"
        )

        os.makedirs(UPLOAD_DIR, exist_ok=True)
        output_path = os.path.join(UPLOAD_DIR, unique_filename)
        input_paths = [file.file_path for file in selected_files]

        if extension == ".pdf":
            merge_pdf_files(
                file_paths=input_paths,
                output_path=output_path
            )
        elif extension == ".docx":
            merge_word_files(input_paths, output_path)
        elif extension == ".xlsx":
            merge_excel_files(input_paths, output_path)

        if not os.path.isfile(output_path):
            raise RuntimeError("The merged output file was not created.")

        merged_file = FileModel(
            filename=unique_filename,
            original_filename=original_filename,
            file_path=output_path,
            content_type=content_type,
            file_size=os.path.getsize(output_path),
            description=description
        )

        db.add(merged_file)
        db.commit()
        db.refresh(merged_file)
        return merged_file

    except HTTPException:
        db.rollback()
        if output_path and os.path.exists(output_path):
            os.remove(output_path)
        raise

    except (ValueError, OSError) as error:
        db.rollback()
        if output_path and os.path.exists(output_path):
            os.remove(output_path)
        raise HTTPException(
            status_code=400,
            detail=f"Unable to merge files: {str(error)}"
        ) from error

    except Exception as error:
        db.rollback()
        if output_path and os.path.exists(output_path):
            os.remove(output_path)
        print(f"File merge error: {error}")
        raise HTTPException(
            status_code=500,
            detail="An error occurred while merging the selected files."
        ) from error

# =====================================================
# CONVERT FILE
# =====================================================

@router.post("/{file_id}/convert")
def convert_existing_file(
    file_id: int,
    request: ConvertFileRequest,
    db: Session = Depends(get_db)
):
    generated_paths = []

    try:
        # 1. Find the source file
        source_file = (
            db.query(FileModel)
            .filter(FileModel.id == file_id)
            .first()
        )

        if source_file is None:
            raise HTTPException(
                status_code=404,
                detail="Source file not found."
            )

        if not os.path.isfile(source_file.file_path):
            raise HTTPException(
                status_code=404,
                detail="Physical source file not found."
            )

        # 2. Normalize target format
        target_format = request.target_format.strip().lower()

        if not target_format:
            raise HTTPException(
                status_code=400,
                detail="Target format is required."
            )

        if not target_format.startswith("."):
            target_format = f".{target_format}"

        # Use .jpg as the canonical JPEG output extension
        if target_format == ".jpeg":
            target_format = ".jpg"

        # 3. Generate converted file(s)
        os.makedirs(UPLOAD_DIR, exist_ok=True)

        generated_paths = convert_file(
            source_path=source_file.file_path,
            target_extension=target_format,
            output_dir=UPLOAD_DIR
        )

        if not generated_paths:
            raise RuntimeError("No converted files were generated.")

        # 4. Save each converted file in the database
        source_stem = Path(
            source_file.original_filename
        ).stem

        converted_records = []

        for index, output_path in enumerate(generated_paths, start=1):

            if not os.path.isfile(output_path):
                raise RuntimeError(
                    "A generated conversion file could not be found."
                )

            output_extension = Path(output_path).suffix.lower()

            if len(generated_paths) > 1:
                display_filename = (
                    f"{source_stem}_page_{index:03d}"
                    f"{output_extension}"
                )
            else:
                display_filename = (
                    f"{source_stem}_converted{output_extension}"
                )

            content_type = (
                mimetypes.guess_type(display_filename)[0]
                or "application/octet-stream"
            )

            converted_file = FileModel(
                filename=os.path.basename(output_path),
                original_filename=display_filename,
                file_path=output_path,
                content_type=content_type,
                file_size=os.path.getsize(output_path),
                description=(
                    f"Converted from {source_file.original_filename} "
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
            "message": "File conversion completed successfully.",
            "source_file_id": source_file.id,
            "converted_files": converted_records
        }

    except HTTPException:
        db.rollback()

        for path in generated_paths:
            if os.path.isfile(path):
                os.remove(path)

        raise

    except ValueError as error:
        db.rollback()

        for path in generated_paths:
            if os.path.isfile(path):
                os.remove(path)

        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error

    except Exception as error:
        db.rollback()

        for path in generated_paths:
            if os.path.isfile(path):
                os.remove(path)

        print(f"File conversion error: {error}")

        raise HTTPException(
            status_code=500,
            detail="An error occurred while converting the file."
        ) from error


# =====================================================
# GET ALL FILES
# =====================================================

@router.get("/", response_model=list[FileResponse])
def get_all_files(
    db: Session = Depends(get_db)
):
    try:
        files = (
            db.query(FileModel)
            .order_by(FileModel.id.desc())
            .all()
        )

        return files

    except SQLAlchemyError as error:
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve files from the database"
        ) from error


# =====================================================
# GET FILE BY ID
# =====================================================

@router.get("/{file_id}", response_model=FileResponse)
def get_file(
    file_id: int,
    db: Session = Depends(get_db)
):
    file = (
        db.query(FileModel)
        .filter(FileModel.id == file_id)
        .first()
    )

    if file is None:
        raise HTTPException(
            status_code=404,
            detail="File not found"
        )

    return file


# =====================================================
# DOWNLOAD FILE
# =====================================================

@router.get("/{file_id}/download")
def download_file(
    file_id: int,
    db: Session = Depends(get_db)
):
    file = (
        db.query(FileModel)
        .filter(FileModel.id == file_id)
        .first()
    )

    if file is None:
        raise HTTPException(
            status_code=404,
            detail="File not found in database"
        )

    if not os.path.isfile(file.file_path):
        raise HTTPException(
            status_code=404,
            detail="Physical file not found"
        )

    return FastAPIFileResponse(
        path=file.file_path,
        filename=file.original_filename,
        media_type=file.content_type
    )


# =====================================================
# UPDATE FILE DESCRIPTION
# =====================================================

@router.put("/{file_id}", response_model=FileResponse)
def update_file(
    file_id: int,
    file_data: FileUpdate,
    db: Session = Depends(get_db)
):
    file = (
        db.query(FileModel)
        .filter(FileModel.id == file_id)
        .first()
    )

    if file is None:
        raise HTTPException(
            status_code=404,
            detail="File not found"
        )

    try:
        file.description = file_data.description

        db.commit()
        db.refresh(file)

        return file

    except SQLAlchemyError as error:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to update file details"
        ) from error


# =====================================================
# RENAME FILE
# =====================================================

@router.patch("/{file_id}/rename", response_model=FileResponse)
def rename_file(
    file_id: int,
    new_filename: str = Body(..., embed=True),
    db: Session = Depends(get_db)
):
    file = (
        db.query(FileModel)
        .filter(FileModel.id == file_id)
        .first()
    )

    if file is None:
        raise HTTPException(
            status_code=404,
            detail="File not found"
        )

    new_filename = new_filename.strip()

    if not new_filename:
        raise HTTPException(
            status_code=400,
            detail="New filename cannot be empty"
        )

    if (
        os.path.basename(new_filename) != new_filename
        or "/" in new_filename
        or "\\" in new_filename
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid filename"
        )

    duplicate = (
        db.query(FileModel)
        .filter(
            FileModel.original_filename == new_filename,
            FileModel.id != file_id
        )
        .first()
    )

    if duplicate:
        raise HTTPException(
            status_code=409,
            detail="A file with that name already exists"
        )

    try:
        file.original_filename = new_filename

        db.commit()
        db.refresh(file)

        return file

    except SQLAlchemyError as error:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to rename file"
        ) from error


# =====================================================
# DELETE FILE
# =====================================================

@router.delete("/{file_id}")
def delete_file(
    file_id: int,
    db: Session = Depends(get_db)
):
    file = (
        db.query(FileModel)
        .filter(FileModel.id == file_id)
        .first()
    )

    if file is None:
        raise HTTPException(
            status_code=404,
            detail="File not found"
        )

    file_path = file.file_path

    try:
        # Delete database record first.
        db.delete(file)
        db.commit()

        # Remove physical file after successful database commit.
        if os.path.isfile(file_path):
            try:
                os.remove(file_path)

            except OSError as error:
                print(f"Physical file cleanup error: {error}")

                raise HTTPException(
                    status_code=500,
                    detail=(
                        "File record deleted, but physical file "
                        "could not be removed"
                    )
                )

        return {
            "message": "File deleted successfully",
            "file_id": file_id
        }

    except HTTPException:
        raise

    except SQLAlchemyError as error:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to delete file from the database"
        ) from error