import sys

from extractor import extract_document


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python main.py <pdf-file>")
        raise SystemExit(1)

    document = extract_document(sys.argv[1])

    for page in document.pages:
        print(f"Page {page.number}")
        print(f"Width: {page.width:g}")
        print(f"Height: {page.height:g}")
        print(f"Text blocks: {len(page.text_blocks)}")
        print()


if __name__ == "__main__":
    main()
