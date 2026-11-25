
from database import sessionLocal
from model import FileModel

from services.retrieval_service import retrieve_relevant_chunks


db = sessionLocal()

try:
    file_id = 1

    file_record = (
        db.query(FileModel)
        .filter(FileModel.id == file_id)
        .first()
    )

    if not file_record:
        print("File not found.")
    else:
        question = "What are the valid passwords in this file?"

        chunks = retrieve_relevant_chunks(
            file_record.file_path,
            question
        )

        print("Question:", question)
        print("\nRetrieved chunks:")

        for index, chunk in enumerate(chunks, start=1):
            print(f"\nChunk {index}:")
            print(chunk)

finally:
    db.close()
