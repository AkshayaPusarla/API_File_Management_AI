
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
# MERGE PDF FILES
# =====================================================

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
                detail="Select at least two PDF files to merge."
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
        selected_files = [
            files_by_id[file_id] for file_id in file_ids
        ]

        for file in selected_files:
            if not file.original_filename.lower().endswith(".pdf"):
                raise HTTPException(
                    status_code=400,
                    detail=f"{file.original_filename} is not a PDF."
                )

            if not os.path.isfile(file.file_path):
                raise HTTPException(
                    status_code=404,
                    detail=f"Physical file not found: {file.original_filename}"
                )

        unique_filename = f"merged_{uuid.uuid4().hex}.pdf"
        original_filename = (
            f"merged_document_{uuid.uuid4().hex[:8]}.pdf"
        )

        os.makedirs(UPLOAD_DIR, exist_ok=True)

        output_path = os.path.join(
            UPLOAD_DIR,
            unique_filename
        )

        merge_pdf_files(
            file_paths=[
                file.file_path for file in selected_files
            ],
            output_path=output_path
        )

        merged_file = FileModel(
            filename=unique_filename,
            original_filename=original_filename,
            file_path=output_path,
            content_type="application/pdf",
            file_size=os.path.getsize(output_path),
            description="Merged PDF document"
        )

        db.add(merged_file)
        db.commit()
        db.refresh(merged_file)

        return merged_file

    except HTTPException:
        raise

    except ValueError as error:
        db.rollback()

        if output_path and os.path.exists(output_path):
            os.remove(output_path)

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:
        db.rollback()

        if output_path and os.path.exists(output_path):
            os.remove(output_path)

        print(f"PDF merge error: {error}")

        raise HTTPException(
            status_code=500,
            detail="An error occurred while merging the PDF files."
        )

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
