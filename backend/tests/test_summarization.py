
import asyncio

from database import sessionLocal
from model import File
from services.document_service import summarize_document


async def main():

    db = sessionLocal()

    try:
        file_id = 1  # Change to your uploaded document ID

        file_record = db.query(File).filter(
            File.id == file_id
        ).first()

        if not file_record:
            print("File not found.")
            return

        print("Document:", file_record.original_filename)
        print("\nGenerating summary...")

        summary = await summarize_document(
            file_record.file_path
        )

        print("\n========== DOCUMENT SUMMARY ==========")
        print(summary)

    except Exception as e:
        print("Summarization failed:", str(e))

    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
