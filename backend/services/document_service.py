
import os
import asyncio
import tempfile

from services.ai_service import generate_response
from services.text_extractor import (
    extract_text,
    extract_docx,
    extract_docx_images,
)
from services.text_chunker import split_text_into_chunks
from services.multimodal_pdf_service import process_pdf_multimodal
from services.vision_service import analyze_image


# Limit simultaneous Qwen Vision requests to reduce rate-limit errors.
DOCX_IMAGE_CONCURRENCY = 3


async def analyze_docx_image(
    image_path: str,
    semaphore: asyncio.Semaphore
) -> str:
    """
    Analyze one embedded DOCX image using Qwen Vision.
    """

    async with semaphore:
        image_name = os.path.basename(image_path)

        try:
            description = await analyze_image(
                image_path,
                (
                    "Describe this image accurately. Include visible objects, "
                    "diagrams, charts, people, readable text and important "
                    "details. Do not guess information that is not visible."
                )
            )

            if not description or not description.strip():
                raise ValueError(
                    "Vision model returned an empty description."
                )

            return (
                f"\n--- Embedded image: {image_name} ---\n"
                f"{description}"
            )

        except Exception as error:
            print(
                f"DOCX image analysis failed for "
                f"{image_name}: {type(error).__name__}: {error}"
            )

            return (
                f"\n--- Embedded image: {image_name} ---\n"
                "Image analysis could not be completed."
            )


async def process_docx_multimodal(file_path: str) -> str:
    """
    Extract text and embedded images from a DOCX file.

    Text is extracted using python-docx.
    Embedded images are analyzed using Qwen Vision.
    """

    if not os.path.isfile(file_path):
        raise FileNotFoundError("DOCX file not found.")

    extracted_sections = []

    # Step 1: Extract paragraphs and tables.
    try:
        document_text = await asyncio.to_thread(
            extract_docx,
            file_path
        )

        if document_text and document_text.strip():
            extracted_sections.append(
                "--- DOCX TEXT CONTENT ---\n"
                + document_text
            )

    except Exception as error:
        print(
            f"DOCX text extraction failed: "
            f"{type(error).__name__}: {error}"
        )

    # Step 2: Extract and analyze embedded images.
    with tempfile.TemporaryDirectory(
        prefix="fileflow_docx_"
    ) as temp_dir:

        image_paths = await asyncio.to_thread(
            extract_docx_images,
            file_path,
            temp_dir
        )

        if image_paths:
            semaphore = asyncio.Semaphore(
                DOCX_IMAGE_CONCURRENCY
            )

            image_results = await asyncio.gather(
                *[
                    analyze_docx_image(path, semaphore)
                    for path in image_paths
                ]
            )

            extracted_sections.extend(image_results)

    # Step 3: Combine text and image descriptions.
    if not extracted_sections:
        raise ValueError(
            "No readable text or supported embedded images "
            "were found in this DOCX file."
        )

    return "\n\n".join(extracted_sections).strip()



async def get_document_content(file_path: str) -> str:
    """
    Get document content using the appropriate extraction pipeline.
    Supports PDFs, DOCX files and multimodal ZIP archives.
    """

    if not os.path.isfile(file_path):
        raise FileNotFoundError("Uploaded file not found.")

    extension = os.path.splitext(file_path)[1].lower()

    if extension == ".pdf":
        return await process_pdf_multimodal(file_path)

    if extension == ".docx":
        return await process_docx_multimodal(file_path)

    if extension == ".zip":
        # Reuse the existing multimodal ZIP processor.
        from services.document_qa_service import process_zip_archive

        return await process_zip_archive(file_path)

    return await asyncio.to_thread(
        extract_text,
        file_path
    )


async def summarize_document(file_path: str) -> str:
    """
    Extract document content, summarize individual chunks,
    and combine them into a final summary.
    """

    # Step 1: Extract text and image descriptions.
    document_text = await get_document_content(file_path)

    # Step 2: Divide content into chunks.
    chunks = split_text_into_chunks(
        document_text,
        chunk_size=1000,
        overlap=150
    )

    if not chunks:
        raise ValueError("No content found in the document.")

    # Step 3: Summarize individual chunks.
    summaries = []

    for index, chunk in enumerate(chunks, start=1):

        prompt = f"""
You are summarizing a document section.

The content may contain:
- Extracted document text.
- Descriptions of embedded images.
- Information from diagrams, charts and screenshots.

Focus on:
- Main ideas.
- Important facts.
- Key information.
- Important figures and dates.
- Relevant details from embedded images.

Do not introduce information that is not present
in the provided content.

Document section {index}:

{chunk}

Summary:
"""

        summary = await generate_response(prompt)

        if summary and summary.strip():
            summaries.append(summary.strip())

    if not summaries:
        raise ValueError("Unable to generate a document summary.")

    # Step 4: Consolidate summaries.
    while len(summaries) > 1:

        combined_text = "\n\n".join(summaries)

        summary_chunks = split_text_into_chunks(
            combined_text,
            chunk_size=1000,
            overlap=100
        )

        if len(summary_chunks) >= len(summaries):
            # Prevent a consolidation loop if the summaries
            # are not becoming shorter.
            break

        new_summaries = []

        for chunk in summary_chunks:

            prompt = f"""
Create a concise and coherent final summary
from the following document summaries.

Preserve:
- Important facts.
- Figures and dates.
- Key conclusions.
- Relevant information from images.

Do not add unsupported information.

Content:

{chunk}

Final summary:
"""

            result = await generate_response(prompt)

            if result and result.strip():
                new_summaries.append(result.strip())

        if not new_summaries:
            raise ValueError(
                "Unable to consolidate document summaries."
            )

        summaries = new_summaries

    # If consolidation stopped because the chunk count
    # did not decrease, perform one final consolidation.
    if len(summaries) > 1:

        final_prompt = f"""
Create one concise, coherent summary from the
following summaries.

Preserve important facts, figures, dates and conclusions.
Do not introduce unsupported information.

Summaries:

{chr(10).join(summaries)}

Final summary:
"""

        return await generate_response(final_prompt)

    return summaries[0]


async def extract_key_points(file_path: str) -> str:
    """
    Extract meaningful key points from documents,
    spreadsheets, PDFs and DOCX files containing images.
    """

    # Step 1: Use the same multimodal extraction pipeline.
    document_text = await get_document_content(file_path)

    # Step 2: Divide content into chunks.
    chunks = split_text_into_chunks(
        document_text,
        chunk_size=1000,
        overlap=150
    )

    if not chunks:
        raise ValueError("No content found in the document.")

    extension = os.path.splitext(file_path)[1].lower()

    is_spreadsheet = extension in {
        ".xlsx", ".xls", ".xlsm", ".csv"
    }

    all_key_points = []

    # Step 3: Extract key points from each chunk.
    for index, chunk in enumerate(chunks, start=1):

        if is_spreadsheet:

            prompt = f"""
You are analyzing spreadsheet data.

Extract meaningful insights from the following
spreadsheet section.

Focus on:
- Worksheet names, if available.
- Column names and their purpose.
- Number of records, only if determinable.
- Important values and patterns.
- Missing or empty values, if visible.
- Repeated entries or unusual values, if identifiable.
- Important observations supported by the data.

Rules:
- Use clear headings and bullet points.
- Distinguish column headers from data records.
- Do not assume what a column means without evidence.
- Do not invent totals, statistics or conclusions.

Spreadsheet section {index}:

{chunk}

Key points:
"""

        else:

            prompt = f"""
Extract the most important points from this
document section.

The content may include extracted text and
descriptions of embedded images.

Focus on:
- Important facts and information.
- Key dates and figures.
- Important names and terms.
- Decisions, requirements and conclusions.
- Important information visible in diagrams,
  charts and screenshots.

Use clear bullet points.
Do not add information that is not present.

Document section {index}:

{chunk}

Key points:
"""

        key_points = await generate_response(prompt)

        if key_points and key_points.strip():
            all_key_points.append(key_points.strip())

    if not all_key_points:
        raise ValueError(
            "Unable to extract key points from the document."
        )

    # Step 4: Consolidate extracted key points.
    combined_points = "\n\n".join(all_key_points)

    final_prompt = f"""
Organize and consolidate the following extracted
document key points.

Requirements:
- Remove duplicate points.
- Group related information together.
- Preserve important facts, dates and figures.
- Include relevant information from embedded images.
- Use clear headings and bullet points.
- Do not introduce unsupported information.
- Distinguish observations from conclusions.

{"For spreadsheet data, retain worksheet names, column names and relevant data patterns." if is_spreadsheet else ""}

Extracted key points:

{combined_points}

Final key points:
"""

    return await generate_response(final_prompt)
