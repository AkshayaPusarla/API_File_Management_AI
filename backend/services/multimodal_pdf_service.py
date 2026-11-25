
import os
import tempfile

import pymupdf

from services.vision_service import analyze_image


def page_has_visual_content(page) -> bool:
    """
    Detect possible visual content on a PDF page.

    Embedded images and PDF drawings are used as signals.
    """
    has_images = bool(page.get_images(full=True))
    has_drawings = bool(page.get_drawings())

    return has_images or has_drawings


def render_page_as_jpeg(page, output_path: str) -> None:
    """
    Render a PDF page to a JPEG image.

    Reduce resolution if necessary to respect the
    10 MB limit in vision_service.py.
    """
    for dpi in (150, 120, 96, 72):
        pixmap = page.get_pixmap(
            dpi=dpi,
            colorspace=pymupdf.csRGB,
            alpha=False
        )

        image_bytes = pixmap.tobytes(
            "jpeg",
            jpg_quality=80
        )

        if len(image_bytes) <= 10 * 1024 * 1024:
            with open(output_path, "wb") as image_file:
                image_file.write(image_bytes)
            return

    raise ValueError(
        "PDF page could not be rendered within the 10 MB image limit."
    )


async def process_pdf_multimodal(file_path: str) -> str:
    """
    Process every PDF page using text extraction,
    vision analysis, or both.

    Returns unified page-level content.
    """

    if not os.path.isfile(file_path):
        raise FileNotFoundError("PDF file not found.")

    processed_pages = []

    with pymupdf.open(file_path) as pdf:

        if pdf.is_encrypted:
            raise ValueError(
                "Password-protected PDFs are not supported."
            )

        if len(pdf) == 0:
            raise ValueError("The PDF contains no pages.")

        with tempfile.TemporaryDirectory() as temp_dir:

            for page_number, page in enumerate(pdf, start=1):

                page_sections = [
                    f"\n===== PAGE {page_number} ====="
                ]

                # Extract selectable text from the page.
                page_text = page.get_text("text").strip()

                if page_text:
                    page_sections.append(
                        "TEXT CONTENT:\n" + page_text
                    )

                # Decide whether visual analysis is needed.
                needs_vision = (
                    not page_text
                    or page_has_visual_content(page)
                )

                if needs_vision:

                    image_path = os.path.join(
                        temp_dir,
                        f"page_{page_number}.jpg"
                    )

                    try:
                        render_page_as_jpeg(
                            page,
                            image_path
                        )

                        visual_description = await analyze_image(
                            image_path,
                            (
                                f"Analyze PDF page {page_number}. "
                                "Describe its visible content, including "
                                "diagrams, charts, tables, screenshots, "
                                "scanned text, labels and important values. "
                                "Preserve names, dates and numbers. "
                                "Do not guess information that is unclear."
                            )
                        )

                        if visual_description.strip():
                            page_sections.append(
                                "VISUAL CONTENT:\n"
                                + visual_description
                            )

                    except Exception as error:
                        page_sections.append(
                            "VISUAL ANALYSIS STATUS: "
                            f"Could not analyze this page: {error}"
                        )

                if not page_text and not needs_vision:
                    page_sections.append(
                        "No readable content was found."
                    )

                if not page_text and needs_vision:
                    if len(page_sections) == 1:
                        page_sections.append(
                            "No readable text was extracted."
                        )

                processed_pages.append(
                    "\n\n".join(page_sections)
                )

    result = "\n\n".join(processed_pages).strip()

    if not result:
        raise ValueError(
            "No readable text or visual content was found in the PDF."
        )

    return result
