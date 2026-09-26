import sys

from extractor import extract_document
from rules_reader import load_rules
from verifier import verify_document


def main() -> None:
    if len(sys.argv) != 3:
        print("Usage: python main.py <rules.yaml> <pdf-file>")
        raise SystemExit(1)

    rules = load_rules(sys.argv[1])
    document = extract_document(sys.argv[2])
    result = verify_document(document, rules)

    if result.passed:
        print("Verification passed")
        return

    for violation in result.violations:
        location = (
            f"Page {violation.page_number}"
            if violation.page_number is not None
            else "Document"
        )
        print(
            f"- {location} [{violation.rule}]: {violation.message}"
        )


if __name__ == "__main__":
    main()
