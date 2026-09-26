from pathlib import Path

import pymupdf

from models import Document, Page, TextBlock


def extract_document(pdf_path: str | Path) -> Document:
    pages: list[Page] = []

    with pymupdf.open(pdf_path) as pdf:
        for page_number, pdf_page in enumerate(pdf, start=1):
            # Each tuple starts with x0, y0, x1, y1, and the block's text.
            text_blocks = [
                TextBlock(
                    text=block[4],
                    bounding_box=(block[0], block[1], block[2], block[3]),
                )
                for block in pdf_page.get_text("blocks")
                if block[4].strip()
            ]

            pages.append(
                Page(
                    number=page_number,
                    width=pdf_page.rect.width,
                    height=pdf_page.rect.height,
                    text_blocks=text_blocks,
                )
            )

    return Document(pages=pages)
