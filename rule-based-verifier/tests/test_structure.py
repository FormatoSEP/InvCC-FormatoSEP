"""Thesis structure, conditional lists, cover recognition and appendix boundaries."""

from copy import deepcopy
import unittest

from document_structure_verifier import (caption_details, detect_conditional_content,
    document_without_appendices, find_section_pages, find_title_pages, verify_body_order,
    verify_chapter_starts, verify_ordered_sections, verify_structure_properties, verify_thesis_structure)
from models import Document, OutlineEntry, Page
from fixtures import block, line, numbered_page, rules, thesis_document


class StructureTests(unittest.TestCase):
    """Expected sections and optional content follow the selected rule properties."""

    def test_ordered_cover_without_identifiable_page_is_inconclusive(self):
        """An empty document cannot fail a text-order comparison that cannot be performed."""
        result = verify_structure_properties(Document([]), rules("sep-guide")["document_structure"])
        self.assertTrue(any("orden de su texto" in item.message for item in result.uncertainties))

    def test_cover_text_order_can_be_checked_after_optional_blank_page(self):
        """An allowed blank sheet shifts the ordered-cover check rather than failing it."""
        document = Document([Page(1, 612, 792, [], is_blank=True),
                             Page(2, 612, 792, deepcopy(thesis_document().pages[0].text_blocks))])
        rule = rules("sep-guide")["document_structure"]
        rule["title_page"]["allow_preceding_blank_page"] = True
        result = verify_structure_properties(document, rule)
        self.assertFalse(any("fuera de orden" in item.message for item in result.violations))
        self.assertFalse(any("orden de su texto" in item.message for item in result.uncertainties))

    def test_configured_heading_order_rejects_only_reversed_sequence(self):
        """Heading-order constraints are enforced only when the rule requests them."""
        document = thesis_document()
        document.pages[1].text_blocks.append(block(line("Primer apartado", y=200)))
        document.pages[2].text_blocks.append(block(line("Segundo apartado", y=200)))
        rule = rules()["document_structure"]
        section = rule["presentation_sections"][0]
        section["heading_order"] = ["^Primer apartado$", "^Segundo apartado$"]
        self.assertTrue(verify_structure_properties(document, rule).passed)
        section["heading_order"].reverse()
        result = verify_structure_properties(document, rule)
        self.assertEqual(len(result.violations), 1)
        self.assertIn("fuera de orden", result.violations[0].message)

    def test_complete_regulation_structure_passes(self) -> None:
        """A hand-written title, presentation, body and final part satisfy regulation."""

        self.assertTrue(verify_thesis_structure(thesis_document(), rules()["document_structure"], 6).passed)

    def test_final_blank_sheet_and_appendices_are_optional(self) -> None:
        """A thesis with or without appendices or a trailing blank sheet remains valid."""

        for appendix in (False, True):
            for blank in (False, True):
                with self.subTest(appendix=appendix, blank=blank):
                    document = thesis_document(appendix=appendix)
                    if blank:
                        document.pages.append(Page(len(document.pages) + 1, 612, 792, [], is_blank=True))
                    self.assertTrue(verify_thesis_structure(document, rules()["document_structure"], 6).passed)

    def test_initial_blank_sheet_shifts_title_without_making_it_missing(self) -> None:
        """The optional physical blank sheet is not mistaken for a title page."""

        document = thesis_document()
        for page in document.pages:
            page.number += 1
        for entry in document.outline:
            entry.page_number += 1
        document.pages.insert(0, Page(1, 612, 792, [], is_blank=True))
        self.assertTrue(verify_thesis_structure(document, rules()["document_structure"], 7).passed)

    def test_required_sections_missing_from_text_and_outline_fail(self) -> None:
        """Each missing required section retains its own noncompliance ID."""

        cases = [(2, "structure.presentation.dedication_acknowledgments.missing"),
                 (3, "structure.presentation.approval_page.missing"),
                 (4, "structure.presentation.table_of_contents.missing"),
                 (5, "structure.presentation.spanish_abstract.missing"),
                 (6, "structure.body.introduction.missing"),
                 (7, "structure.body.development.missing"),
                 (8, "structure.body.conclusions.missing"),
                 (9, "structure.final.bibliography.missing")]
        for number, identifier in cases:
            with self.subTest(identifier=identifier):
                document = thesis_document()
                document.pages[number - 1].text_blocks = []
                document.outline = [entry for entry in document.outline if entry.page_number != number]
                result = verify_thesis_structure(document, rules()["document_structure"], 6)
                self.assertIn(identifier, [v.violation_id for v in result.violations])

    def test_incomplete_but_identifiable_cover_is_not_missing(self) -> None:
        """A missing guide legend is a content failure, not an unknown cover location."""

        document = thesis_document(complete_cover=False)
        rule = rules("sep-guide")["document_structure"]
        self.assertEqual(find_title_pages(document, rule["title_page"]), [1])
        result = verify_thesis_structure(document, rule, 6)
        self.assertNotIn("structure.presentation.title_page.missing", [v.violation_id for v in result.violations])
        self.assertTrue(any(v.page_number == 1 and "optar al grado y título" in v.message for v in result.violations))

    def test_cover_year_is_required_without_a_nineteen_hundreds_restriction(self) -> None:
        """A modern year passes; removing the year fails a cover requirement."""

        document = thesis_document()
        self.assertTrue(verify_thesis_structure(document, rules()["document_structure"], 6).passed)
        document.pages[0].text_blocks = [block(*[item for item in document.pages[0].text_blocks[0].lines if item.text != "2026"])]
        result = verify_thesis_structure(document, rules()["document_structure"], 6)
        self.assertTrue(any(v.page_number == 1 and "texto requerido" in v.message for v in result.violations))

    def test_duplicate_cover_candidates_are_inconclusive(self) -> None:
        """Multiple identifiable covers are not resolved by picking the first."""

        document = thesis_document()
        document.pages[1].text_blocks = deepcopy(document.pages[0].text_blocks)
        result = verify_thesis_structure(document, rules()["document_structure"], 6)
        self.assertTrue(any("varias posibles portadas" in v.message for v in result.uncertainties))

    def test_missing_cover_is_a_confirmed_structure_violation(self) -> None:
        """Known preliminary content at the first page must not be treated as the cover."""

        document = thesis_document()
        document.pages[0].text_blocks = [block(line("Agradecimientos"))]
        result = verify_thesis_structure(document, rules()["document_structure"], 6)
        self.assertIn("structure.presentation.title_page.missing", [v.violation_id for v in result.violations])

    def test_misplaced_cover_is_order_error_not_missing(self) -> None:
        """Recognizing a cover elsewhere distinguishes displacement from absence."""

        document = thesis_document()
        document.pages[0].text_blocks, document.pages[1].text_blocks = document.pages[1].text_blocks, document.pages[0].text_blocks
        result = verify_thesis_structure(document, rules()["document_structure"], 6)
        ids = [v.violation_id for v in result.violations]
        self.assertIn("structure.order.wrong", ids)
        self.assertNotIn("structure.presentation.title_page.missing", ids)

    def test_no_tables_or_figures_does_not_require_empty_lists(self) -> None:
        """Conditional lists are not unconditional requirements."""

        result = verify_thesis_structure(thesis_document(), rules()["document_structure"], 6)
        self.assertFalse(any("list_of_" in (v.violation_id or "") for v in result.violations))

    def test_table_or_figure_caption_requires_corresponding_list(self) -> None:
        """Recognizable body captions activate only their matching conditional list."""

        for caption, identifier in (("Tabla 1.1: Resultados", "structure.presentation.list_of_tables.missing"),
                                    ("Figura 1.1: Resultados", "structure.presentation.list_of_figures.missing")):
            with self.subTest(caption=caption):
                document = thesis_document()
                document.pages[5].text_blocks.append(block(line(caption, y=500)))
                result = verify_thesis_structure(document, rules()["document_structure"], 6)
                self.assertIn(identifier, [v.violation_id for v in result.violations])

    def test_prose_reference_is_not_a_figure_caption(self) -> None:
        """Mentioning a figure in a sentence does not prove an illustration exists."""

        self.assertIsNone(caption_details("Figura 1 muestra cómo funciona el sistema."))
        self.assertEqual(caption_details("Figura 1.2: Diagrama del sistema"), ("Figura", "1.2", "Diagrama del sistema"))

    def test_content_in_appendices_does_not_require_preliminary_lists(self) -> None:
        """Appendix-only tables and figures remain outside formatting-list checks."""

        document = thesis_document(appendix=True)
        document.pages[-1].text_blocks.append(block(line("Figura A.1: Material complementario", y=150)))
        result = verify_thesis_structure(document, rules()["document_structure"], 6)
        self.assertNotIn("structure.presentation.list_of_figures.missing", [v.violation_id for v in result.violations])

    def test_abbreviation_list_does_not_require_body_usage(self) -> None:
        """A populated abbreviation list is justified without repetitions in the body."""

        document = thesis_document()
        document.pages[1].text_blocks = [block(line("Lista de Abreviaturas"), line("PDF: Portable Document Format", y=130))]
        section = next(item for item in rules()["document_structure"]["presentation_sections"] if item["id"] == "list_of_abbreviations")
        evidence = detect_conditional_content(document, [section], 6)
        self.assertTrue(evidence["list_of_abbreviations"])
        violations = []
        verify_ordered_sections(document, [section], 1, 5, violations, evidence)
        self.assertEqual(violations, [])

    def test_conditional_list_without_content_is_a_violation(self) -> None:
        """An empty or unnecessary list is not accepted merely because its heading exists."""

        document = Document([Page(1, 612, 792, [block(line("Lista de Figuras"))])])
        section = next(item for item in rules()["document_structure"]["presentation_sections"] if item["id"] == "list_of_figures")
        violations = []
        verify_ordered_sections(document, [section], 1, 1, violations, {"list_of_figures": False})
        self.assertEqual(len(violations), 1)
        self.assertIn("no se encontró contenido", violations[0].message)

    def test_misordered_body_is_not_misreported_as_missing_development(self) -> None:
        """Existing development remains present even if the introduction is misplaced."""

        document = thesis_document()
        document.pages[5].text_blocks[0], document.pages[6].text_blocks[0] = document.pages[6].text_blocks[0], document.pages[5].text_blocks[0]
        for entry in document.outline:
            if entry.title == "Introducción": entry.page_number = 7
            elif entry.title == "Desarrollo": entry.page_number = 6
        self.assertEqual(verify_body_order(document, rules()["document_structure"])[0].violation_id, "structure.body.order.wrong")
        result = verify_thesis_structure(document, rules()["document_structure"], 7)
        self.assertNotIn("structure.body.development.missing", [v.violation_id for v in result.violations])

    def test_appendix_filter_retains_later_bibliography(self) -> None:
        """Regression: only appendix spans are removed, not every page after them."""

        document = thesis_document(appendix=True)
        document.pages[8].text_blocks, document.pages[9].text_blocks = document.pages[9].text_blocks, document.pages[8].text_blocks
        for entry in document.outline:
            if entry.title == "Anexos": entry.page_number = 9
            elif entry.title == "Bibliografía": entry.page_number = 10
        filtered = document_without_appendices(document, rules()["document_structure"])
        self.assertEqual([page.number for page in filtered.pages], list(range(1, 9)) + [10])
        self.assertEqual(len(document.pages), 10)

    def test_multiple_appendices_and_subheadings_stay_excluded(self) -> None:
        """Neither the next appendix nor its nested headings resume normal checks."""

        document = thesis_document(appendix=True)
        document.pages.extend([Page(11, 612, 792, []), Page(12, 612, 792, [])])
        document.outline.extend([OutlineEntry(2, "Detalle", 11), OutlineEntry(1, "Anexo B", 12)])
        self.assertEqual([page.number for page in document_without_appendices(document, rules()["document_structure"]).pages], list(range(1, 10)))

    def test_section_can_be_found_from_visible_heading_without_bookmark(self) -> None:
        """Missing outline metadata does not erase a visible preliminary section."""

        document = thesis_document()
        document.outline = []
        self.assertEqual(find_section_pages(document, ["^resumen$"], 1, 9), [5])

    def test_regulation_accepts_both_summary_titles_but_guide_requires_exact_one(self) -> None:
        """A matching section pattern and its prescribed visible title are separate checks."""

        document = thesis_document()
        document.pages[4].text_blocks[0] = block(line("Resumen en español", size=18))
        document.outline = [entry for entry in document.outline if entry.page_number != 5]
        self.assertTrue(verify_thesis_structure(document, rules()["document_structure"], 6).passed)
        result = verify_structure_properties(document, rules("sep-guide")["document_structure"])
        self.assertTrue(any(v.page_number == 5 and "título prescrito" in v.message for v in result.violations))

    def test_chapter_with_preceding_body_text_on_same_page_fails(self) -> None:
        """A chapter must begin on a new page when the configured guide requires it."""

        document = thesis_document()
        document.pages[5].text_blocks[0] = block(line("Introducción", y=300, size=24))
        document.pages[5].text_blocks.append(block(line("Este texto largo pertenece al cuerpo anterior al inicio del capítulo.", y=150)))
        rule = rules("sep-guide")["document_structure"]
        result = verify_chapter_starts(document, rule, rule["body"]["chapter_start"])
        self.assertTrue(any(v.page_number == 6 for v in result.violations))

    def test_guide_dedication_is_optional_but_regulation_requires_it(self) -> None:
        """Requirement overrides, not profile names, determine whether absence fails."""

        document = thesis_document()
        document.pages[1].text_blocks = []
        document.outline = [entry for entry in document.outline if entry.page_number != 2]
        identifier = "structure.presentation.dedication_acknowledgments.missing"
        self.assertIn(identifier, [v.violation_id for v in verify_thesis_structure(document, rules()["document_structure"], 6).violations])
        self.assertNotIn(identifier, [v.violation_id for v in verify_thesis_structure(document, rules("sep-guide")["document_structure"], 6).violations])

    def test_guide_cover_text_order_is_checked_only_when_configured(self) -> None:
        """The right legends in the wrong order fail the guide's ordered-text check."""

        document = thesis_document()
        cover = document.pages[0].text_blocks[0].lines
        cover[0].text, cover[1].text = cover[1].text, cover[0].text
        document.pages[0].text_blocks[0] = block(*cover)
        self.assertTrue(verify_structure_properties(document, rules()["document_structure"]).passed)
        result = verify_structure_properties(document, rules("sep-guide")["document_structure"])
        self.assertTrue(any(v.page_number == 1 and "fuera de orden" in v.message for v in result.violations))

    def test_guide_forbids_approval_heading_but_regulation_does_not(self) -> None:
        """A guide-only visible-title restriction does not leak into the base profile."""

        document = thesis_document()
        self.assertTrue(verify_structure_properties(document, rules()["document_structure"]).passed)
        result = verify_structure_properties(document, rules("sep-guide")["document_structure"])
        self.assertTrue(any(v.page_number == 3 and "no debe tener el encabezado" in v.message for v in result.violations))

    def test_required_tribunal_roles_are_checked_from_page_text(self) -> None:
        """A heading or approval legend alone does not satisfy the required roles."""

        document = thesis_document()
        rule = rules("sep-guide")["document_structure"]
        result = verify_structure_properties(document, rule)
        self.assertTrue(any("cargo requerido" in v.message for v in result.violations))
        document.pages[2].text_blocks.append(block(line(
            "Decana del Sistema de Estudios de Posgrado; Directora de tesis; Asesora; "
            "Directora del programa; Candidato", y=240)))
        result = verify_structure_properties(document, rule)
        self.assertFalse(any("cargo requerido" in v.message for v in result.violations))

    def test_guide_abstract_maximum_counts_content_not_number_only_pages(self) -> None:
        """Two content pages exceed the maximum, while a number-only continuation does not."""

        for content in (False, True):
            with self.subTest(content=content):
                document = thesis_document()
                for page in document.pages[5:]: page.number += 1
                for entry in document.outline:
                    if entry.page_number >= 6: entry.page_number += 1
                continuation = numbered_page(6, "vi")
                if content:
                    continuation.text_blocks.append(block(line("Continuación del resumen", y=100)))
                document.pages.insert(5, continuation)
                result = verify_structure_properties(document, rules("sep-guide")["document_structure"])
                maximum_findings = [v for v in result.violations if v.page_number == 5 and "máximo" in v.message]
                self.assertEqual(bool(maximum_findings), content)

    def test_additional_preliminary_sections_must_follow_prescribed_ones(self) -> None:
        """An unknown preliminary heading before the prescribed sequence finishes fails."""

        document = thesis_document()
        document.pages[1].text_blocks[0] = block(line("Epígrafe", size=18))
        document.outline[0].title = "Epígrafe"
        result = verify_structure_properties(document, rules("sep-guide")["document_structure"])
        self.assertTrue(any(v.page_number == 2 and "sección preliminar adicional" in v.message for v in result.violations))

    def test_chapter_without_visible_heading_is_uncertain(self) -> None:
        """An outline entry alone cannot establish where its heading occurs on the page."""

        document = thesis_document()
        document.pages[5].text_blocks.pop(0)
        rule = rules("sep-guide")["document_structure"]
        result = verify_chapter_starts(document, rule, rule["body"]["chapter_start"])
        self.assertTrue(any(v.page_number == 6 for v in result.uncertainties))
