"""Extract the PDF information needed by the verifiers with PyMuPDF."""

from pathlib import Path

import pymupdf

from models import Document, OutlineEntry, Page, PageLabel, TextBlock, TextLine


def decode_label_prefix(prefix: str) -> str:
    """Decode PDF hexadecimal UTF-16 page labels returned by PyMuPDF."""

    if prefix.startswith("<") and prefix.endswith(">"):
        try:
            data = bytes.fromhex(prefix[1:-1])
            if data.startswith((b"\xfe\xff", b"\xff\xfe")):
                return data.decode("utf-16")
        except (ValueError, UnicodeDecodeError):
            pass
    return prefix


def extract_text_blocks(pdf_page: pymupdf.Page) -> list[TextBlock]:
    """Convert one PyMuPDF page into text blocks and text lines."""

    text_blocks: list[TextBlock] = []

    for raw_block in pdf_page.get_text("dict")["blocks"]:
        if raw_block["type"] != 0:
            continue

        lines: list[TextLine] = []
        for raw_line in raw_block["lines"]:
            spans = [
                span
                for span in raw_line["spans"]
                if span["text"].strip()
            ]
            if not spans:
                continue

            weights = [len(span["text"].strip()) for span in spans]
            total_weight = sum(weights)
            font_size = sum(
                span["size"] * weight
                for span, weight in zip(spans, weights)
            ) / total_weight
            baseline_y = sum(
                span["origin"][1] * weight
                for span, weight in zip(spans, weights)
            ) / total_weight

            lines.append(
                TextLine(
                    text="".join(span["text"] for span in spans),
                    bounding_box=tuple(raw_line["bbox"]),
                    font_size=font_size,
                    baseline_y=baseline_y,
                    font_names=tuple(sorted({span["font"] for span in spans})),
                )
            )

        if lines:
            text_blocks.append(
                TextBlock(
                    text="\n".join(line.text for line in lines),
                    bounding_box=tuple(raw_block["bbox"]),
                    lines=lines,
                )
            )

    return text_blocks


def extract_document(pdf_path: str | Path) -> Document:
    """Open a PDF and return its pages, outline, and page labels."""

    pages: list[Page] = []

    with pymupdf.open(pdf_path) as pdf:
        outline = [
            OutlineEntry(
                level=item[0],
                title=item[1],
                page_number=item[2],
            )
            for item in pdf.get_toc()
            if item[2] > 0
        ]
        page_labels = [
            PageLabel(
                start_page=item["startpage"] + 1,
                style=item.get("style", ""),
                first_page_number=item.get("firstpagenum", 1),
                prefix=decode_label_prefix(item.get("prefix", "")),
            )
            for item in pdf.get_page_labels()
        ]

        for page_number, pdf_page in enumerate(pdf, start=1):
            text_blocks = extract_text_blocks(pdf_page)
            images = pdf_page.get_images(full=True)
            drawings = pdf_page.get_drawings()
            pages.append(
                Page(
                    number=page_number,
                    width=pdf_page.rect.width,
                    height=pdf_page.rect.height,
                    text_blocks=text_blocks,
                    is_blank=(
                        not text_blocks
                        and not images
                        and not drawings
                    ),
                    logical_label=decode_label_prefix(pdf_page.get_label()) or None,
                )
            )

    return Document(
        pages=pages,
        outline=outline,
        page_labels=page_labels,
    )
