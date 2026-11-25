
from services.ai_service import generate_response
from services.text_extractor import extract_text
from services.text_chunker import split_text_into_chunks

import os

from services.multimodal_pdf_service import process_pdf_multimodal


async def summarize_document(file_path: str) -> str:
    """
    Extracts document text, summarizes individual chunks,
    and combines them into a final summary.
    """

    # Step 1: Extract document text
    document_text = await get_document_content(file_path)

    # Step 2: Divide document into chunks
    chunks = split_text_into_chunks(
        document_text,
        chunk_size=1000,
        overlap=150
    )

    if not chunks:
        raise ValueError("No content found in the document.")

    # Step 3: Summarize each chunk
    summaries = []

    for index, chunk in enumerate(chunks, start=1):

        prompt = f"""
        Summarize the following section of a document.

        Focus on:
        - Main ideas
        - Important facts
        - Key information
        - Important figures or dates

        Do not introduce information that is not present
        in the provided text.

        Document section {index}:

        {chunk}
        """

        summary = await generate_response(prompt)

        summaries.append(summary)

    # Step 4: Combine summaries until one final summary remains
    while len(summaries) > 1:

        combined_text = "\n\n".join(summaries)

        summary_chunks = split_text_into_chunks(
            combined_text,
            chunk_size=1000,
            overlap=100
        )

        new_summaries = []

        for chunk in summary_chunks:

            prompt = f"""
            Create a concise, coherent summary of the following
            document summaries.

            Preserve the important facts, figures, dates,
            and key conclusions.

            Do not add information that is not provided.

            Content:

            {chunk}
            """

            result = await generate_response(prompt)
            new_summaries.append(result)

        summaries = new_summaries

    return summaries[0]


async def get_document_content(file_path: str) -> str:
    extension = os.path.splitext(file_path)[1].lower()

    if extension == ".pdf":
        return await process_pdf_multimodal(file_path)

    return extract_text(file_path)




async def extract_key_points(file_path: str) -> str:
    """
    Extract meaningful key points from documents and spreadsheets.
    """

    # Step 1: Extract document text
    document_text = extract_text(file_path)

    # Step 2: Divide document into chunks
    chunks = split_text_into_chunks(
        document_text,
        chunk_size=1000,
        overlap=150
    )

    if not chunks:
        raise ValueError("No content found in the document.")

    extension = file_path.lower().rsplit(".", 1)[-1]

    is_spreadsheet = extension in {"xlsx", "xls", "xlsm", "csv"}

    all_key_points = []

    # Step 3: Extract key points from each chunk
    for index, chunk in enumerate(chunks, start=1):

        if is_spreadsheet:
            prompt = f"""
            You are analyzing spreadsheet data.

            Extract meaningful insights from the following
            spreadsheet section.

            Focus on:
            - Worksheet names, if available.
            - Column names and their purpose.
            - Number of records, only if it can be determined.
            - Important values and patterns.
            - Missing or empty values, if visible.
            - Repeated entries or unusual values, if identifiable.
            - Important observations supported by the data.

            Rules:
            - Use clear headings and bullet points.
            - Distinguish column headers from data records.
            - Do not assume what a column means without evidence.
            - Do not invent totals, statistics, or conclusions.
            - If information is insufficient, mention that.

            Spreadsheet section {index}:

            {chunk}
            """
        else:
            prompt = f"""
            Extract the most important points from the following
            document section.

            Focus on:
            - Important facts and information
            - Key dates and figures
            - Important names and terms
            - Decisions, requirements, and conclusions

            Use clear bullet points.
            Do not add information that is not present.

            Document section {index}:

            {chunk}
            """

        key_points = await generate_response(prompt)
        all_key_points.append(key_points)

    # Step 4: Consolidate extracted points
    combined_points = "\n\n".join(all_key_points)

    final_prompt = f"""
    Organize and consolidate the following extracted key points.

    Requirements:
    - Remove duplicate points.
    - Group related information together.
    - Preserve important facts, dates, and figures.
    - Use clear headings and bullet points.
    - Do not introduce unsupported information.
    - Clearly distinguish observations from conclusions.

    {"For spreadsheet data, retain worksheet names, column names, and relevant data patterns." if is_spreadsheet else ""}

    Extracted key points:

    {combined_points}
    """

    return await generate_response(final_prompt)
