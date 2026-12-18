
import os
import tempfile
import logging

import pymupdf

from services.vision_service import analyze_image

logger = logging.getLogger(__name__)

MAX_IMAGE_SIZE = 10 * 1024 * 1024


def page_has_visual_content(page) -> bool:
    """
    Detect possible visual content on a PDF page.

    Embedded images and PDF drawings are used as signals.
    """

    has_images = bool(page.get_images(full=True))
    has_drawings = bool(page.get_drawings())

    return has_images or has_drawings


def render_page_as_jpeg(
    page,
    output_path: str
) -> None:
    """
    Render a PDF page to JPEG.

    Reduce resolution when necessary to respect
    the vision service's 10 MB image limit.
    """

    for dpi in (150, 120, 96, 72):

        pixmap = page.get_pixmap(
            dpi=dpi,
            colorspace=pymupdf.csRGB,
            alpha=False
        )

        try:

            image_bytes = pixmap.tobytes(
                "jpeg",
                jpg_quality=80
            )

        except (TypeError, RuntimeError):

            # Fallback for PyMuPDF versions where
            # JPEG output through tobytes is unavailable.
            from PIL import Image
            from io import BytesIO

            image = Image.frombytes(
                "RGB",
                [pixmap.width, pixmap.height],
                pixmap.samples
            )

            buffer = BytesIO()

            image.save(
                buffer,
                format="JPEG",
                quality=80
            )

            image_bytes = buffer.getvalue()

        if len(image_bytes) <= MAX_IMAGE_SIZE:

            with open(output_path, "wb") as image_file:
                image_file.write(image_bytes)

            logger.info(
                "[PDF] Page rendered successfully at %s DPI.",
                dpi
            )

            return

    raise ValueError(
        "PDF page could not be rendered within "
        "the 10 MB image limit."
    )


async def process_pdf_multimodal(
    file_path: str
) -> str:
    """
    Process every PDF page using:

    1. Text extraction.
    2. Vision analysis.
    3. Both methods when a page contains text and visuals.

    Returns combined page-level content.
    """

    if not os.path.isfile(file_path):
        raise FileNotFoundError(
            "PDF file not found."
        )

    processed_pages = []

    successful_vision_pages = 0
    failed_vision_pages = 0
    pages_with_text = 0

    logger.info(
        "[PDF] Starting multimodal processing: %s",
        os.path.basename(file_path)
    )

    with pymupdf.open(file_path) as pdf:

        if pdf.is_encrypted:
            raise ValueError(
                "Password-protected PDFs are not supported."
            )

        if len(pdf) == 0:
            raise ValueError(
                "The PDF contains no pages."
            )

        logger.info(
            "[PDF] Total pages: %s",
            len(pdf)
        )

        with tempfile.TemporaryDirectory(
            prefix="fileflow_pdf_"
        ) as temp_dir:

            for page_number, page in enumerate(
                pdf,
                start=1
            ):

                logger.info(
                    "[PDF] Processing page %s",
                    page_number
                )

                page_sections = [
                    f"===== PAGE {page_number} ====="
                ]

                # ---------------------------------
                # Step 1: Extract selectable text
                # ---------------------------------

                page_text = page.get_text("text").strip()

                if page_text:

                    pages_with_text += 1

                    page_sections.append(
                        "TEXT CONTENT:\n" + page_text
                    )

                    logger.info(
                        "[PDF] Text extracted from page %s",
                        page_number
                    )

                else:

                    logger.info(
                        "[PDF] No selectable text on page %s",
                        page_number
                    )

                # ---------------------------------
                # Step 2: Detect visual content
                # ---------------------------------

                has_visual_content = page_has_visual_content(
                    page
                )

                needs_vision = (
                    not page_text
                    or has_visual_content
                )

                # ---------------------------------
                # Step 3: Analyze visual content
                # ---------------------------------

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

                        logger.info(
                            "[PDF VISION] Analyzing page %s",
                            page_number
                        )

                        visual_description = await analyze_image(
                            image_path,
                            (
                                f"Analyze PDF page {page_number}. "
                                "Describe its visible content carefully. "
                                "Include objects, people, scenes, "
                                "diagrams, charts, tables, screenshots, "
                                "scanned text, labels and important values. "
                                "Preserve visible names, dates and numbers. "
                                "Do not guess unclear information."
                            )
                        )

                        if not visual_description.strip():

                            raise ValueError(
                                "Vision model returned an empty description."
                            )

                        successful_vision_pages += 1

                        logger.info(
                            "[PDF VISION] Successfully analyzed page %s",
                            page_number
                        )

                        page_sections.append(
                            "VISUAL CONTENT:\n"
                            + visual_description
                        )

                    except Exception as error:

                        failed_vision_pages += 1

                        logger.exception(
                            "[PDF VISION ERROR] "
                            "Page %s failed: %s",
                            page_number,
                            error
                        )

                        page_sections.append(
                            "VISUAL ANALYSIS FAILED:\n"
                            f"{type(error).__name__}: {str(error)}"
                        )

                # ---------------------------------
                # Step 4: Save page result
                # ---------------------------------

                if not page_text and not needs_vision:

                    page_sections.append(
                        "No readable content was found."
                    )

                processed_pages.append(
                    "\n\n".join(page_sections)
                )

    # ---------------------------------
    # Step 5: Combine all page results
    # ---------------------------------

    result = "\n\n".join(
        processed_pages
    ).strip()

    logger.info(
        "[PDF] Processing completed. "
        "Pages with text: %s, "
        "Vision successful: %s, "
        "Vision failed: %s",
        pages_with_text,
        successful_vision_pages,
        failed_vision_pages
    )

    # Do not silently return failure markers as if
    # they were actual extracted document content.
    if (
        pages_with_text == 0
        and successful_vision_pages == 0
    ):

        raise RuntimeError(
            "No readable text or successful visual descriptions "
            "could be extracted from the PDF. "
            "Check the PDF VISION ERROR logs for details."
        )

    if not result:

        raise ValueError(
            "No readable text or visual content was found."
        )

    return result
