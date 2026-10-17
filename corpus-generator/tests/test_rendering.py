"""Check LaTeX and PNG generation without external compilation."""

from pathlib import Path
import random
import struct
import tempfile
import unittest
import zlib

from assets import write_synthetic_png
from fixtures import ROOT, rules
import latex_renderer as renderer
from specification import generate_spec


class RenderingTests(unittest.TestCase):
    """Assert rendered sources preserve configured content and layout."""

    def setUp(self):
        """Load the real template with a small reproducible specification."""
        self.spec = generate_spec(1, rules())
        self.template = (ROOT / "synthetic_template/thesis_template.tex").read_text()

    def test_full_template_has_no_unresolved_markers(self):
        text = renderer.render_thesis(self.template, self.spec)
        self.assertNotIn("@@", text)
        self.assertIn("Universidad de Costa Rica", text)
        self.assertIn(str(self.spec["year"]), text)
        self.assertIn(r"\chapter{Introducción}", text)

    def test_rendering_is_reproducible_and_preserves_global_rng(self):
        state = random.getstate()
        self.assertEqual(renderer.render_thesis(self.template, self.spec),
                         renderer.render_thesis(self.template, self.spec))
        self.assertEqual(random.getstate(), state)

    def test_missing_duplicate_and_unknown_markers_are_rejected(self):
        for template in (self.template.replace("@@DOCUMENT@@", ""),
                         self.template + "@@DOCUMENT@@", self.template + "@@UNKNOWN@@"):
            with self.assertRaises(ValueError):
                renderer.render_thesis(template, self.spec)

    def test_metadata_special_characters_are_escaped(self):
        self.assertEqual(renderer.latex_escape("A&B_50%"), r"A\&B\_50\%")
        self.spec["title"] = "A&B_50%"
        self.assertIn(r"A\&B\_50\%", renderer.render_title_page(self.spec))

    def test_unknown_numbering_spacing_and_blocks_are_rejected(self):
        for function, value in ((renderer.latex_numbering_style, "unknown"),
                                (renderer.render_line_spacing, 1.25),
                                (renderer.render_final_block, "unknown")):
            with self.assertRaises(ValueError):
                function(value)

    def test_line_spacing_commands(self):
        for factor, command in ((1, r"\singlespacing"), (1.5, r"\onehalfspacing"),
                                (2, r"\doublespacing"), (2.25, r"\setstretch{1.86}")):
            self.assertEqual(renderer.render_line_spacing(factor), command)

    def test_body_omits_removed_roles(self):
        self.spec["structure"]["body"].remove("introduction")
        self.assertNotIn(r"\chapter{Introducción}", renderer.render_body(self.spec))

    def test_unknown_content_item_is_rejected(self):
        chapter = {"title": "Test", "sections": [{"title": "Test", "items": [{"type": "unknown"}]}]}
        with self.assertRaises(ValueError):
            renderer.render_chapter(chapter, {}, {})

    def test_paragraph_citation_is_explicit(self):
        item = {"seed": 3}
        self.assertNotIn(r"\cite", renderer.make_paragraph(item))
        self.assertIn(r"\cite{referencia-sintetica}", renderer.make_paragraph({**item, "citation": True}))

    def test_png_reproducibility_dimensions_and_checksums(self):
        with tempfile.TemporaryDirectory() as temporary:
            paths = [Path(temporary) / f"{index}.png" for index in range(3)]
            state = random.getstate()
            for path, seed in zip(paths, (1, 1, 2)):
                write_synthetic_png(path, seed)
            self.assertEqual(random.getstate(), state)
            data = paths[0].read_bytes()
            self.assertEqual(data, paths[1].read_bytes())
            self.assertNotEqual(data, paths[2].read_bytes())
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            offset, kinds = 8, []
            while offset < len(data):
                size = struct.unpack(">I", data[offset:offset + 4])[0]
                kind = data[offset + 4:offset + 8]
                payload = data[offset + 8:offset + 8 + size]
                checksum = struct.unpack(">I", data[offset + 8 + size:offset + 12 + size])[0]
                self.assertEqual(checksum, zlib.crc32(kind + payload) & 0xffffffff)
                if kind == b"IHDR":
                    self.assertEqual(struct.unpack(">II", payload[:8]), (640, 360))
                kinds.append(kind)
                offset += size + 12
            self.assertEqual(kinds, [b"IHDR", b"IDAT", b"IEND"])
