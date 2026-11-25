
from database import sessionLocal
from model import File
from services.text_extractor import extract_text

db = sessionLocal()

try:
    file_id = 1  # Change to the ID of your uploaded file

    file_record = db.query(File).filter(
        File.id == file_id
    ).first()

    if not file_record:
        print("File not found.")

    else:
        print("Original Filename:", file_record.original_filename)

        text = extract_text(file_record.file_path)

        print("\nDocument text extracted successfully!")
        print("\nExtracted content:\n")
        print(text[:3000])

finally:
    db.close()
