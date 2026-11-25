
from database import sessionLocal
from model import File
from services.text_extractor import extract_text
from services.text_chunker import split_text_into_chunks

db = sessionLocal()

try:
    file_id = 1  # Use your uploaded file ID

    file_record = db.query(File).filter(
        File.id == file_id
    ).first()

    if not file_record:
        print("File not found.")

    else:
        print("Original Filename:", file_record.original_filename)

        # Step 1: Extract document text
        text = extract_text(file_record.file_path)

        # Step 2: Split extracted text into chunks
        chunks = split_text_into_chunks(
            text,
            chunk_size=5,
            overlap=2
        )

        print("\nTotal words:", len(text.split()))
        print("Total chunks:", len(chunks))

        # Step 3: Display each chunk
        for index, chunk in enumerate(chunks, start=1):
            print(f"\n--- Chunk {index} ---")
            print(chunk)

finally:
    db.close()
