import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import Workbook, load_workbook

from literature_eval.catalog_analysis import (
    OUTPUT_KEYS,
    analyze_catalog,
    default_output_paths,
    load_catalog,
    match_catalog_to_inventory,
    normalize_identifier,
    normalize_title,
    reconcile,
    run_analysis,
)


class CatalogAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.source = self.root / "source_papers"
        self.source.mkdir()

    def tearDown(self):
        self.temporary_directory.cleanup()

    def _write_workbook(self, rows, *, header=("Num", "Title", "URL", "Category")):
        path = self.root / "catalog.xlsx"
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "Catalog"
        worksheet.append([None, "Introductory title", None, None])
        worksheet.append([None, None, None, None])
        worksheet.append(list(header))
        for values in rows:
            worksheet.append(list(values))
        workbook.save(path)
        workbook.close()
        return path

    def _write_inventory(self, records):
        path = self.root / "inventory.jsonl"
        path.write_text("".join(json.dumps(record) + "\n" for record in records))
        return path

    def _outputs(self, directory=None):
        directory = directory or self.root / "outputs"
        defaults = default_output_paths()
        return {name: directory / defaults[name].name for name in OUTPUT_KEYS}

    @staticmethod
    def _inventory_record(number, title, digest, *, embedded_title=None):
        filename = f"{number:03d} - {title}.pdf"
        return {
            "relative_path": filename,
            "filename": filename,
            "sha256": digest,
            "pdf_metadata": {"title": embedded_title} if embedded_title else {},
        }

    @staticmethod
    def _catalog_record(index, identifier, title, category="Category"):
        return {
            "record_index": index,
            "record_reference": f"Catalog!{index + 3}",
            "original": {
                "identifier": identifier,
                "title": title,
                "url_cell_value": f"https://example.test/{index}",
                "url_hyperlink": None,
                "category": category,
            },
            "normalized": {
                "identifier": str(identifier) if identifier is not None else None,
                "title": normalize_title(title),
                "url": f"https://example.test/{index}",
                "category": category,
                "categories": [category] if category else [],
            },
            "validation": {
                "identifier_status": "valid" if identifier is not None else "missing",
                "url_status": "valid",
                "errors": [],
            },
        }

    def test_loads_catalog_after_intro_and_preserves_malformed_rows(self):
        path = self._write_workbook(
            [
                (1.0, "Paper One", "Visible URL", "Foundations"),
                (None, None, None, None),
                ("bad-id", None, "not a URL", None),
            ]
        )
        editable = load_workbook(path)
        cell = editable["Catalog"]["C4"]
        cell.hyperlink = "https://example.test/paper-one"
        editable.save(path)
        editable.close()

        records, workbook_info = load_catalog(path)

        self.assertEqual(len(records), 2)
        self.assertEqual(workbook_info["worksheets"][0]["header_row"], 3)
        self.assertEqual(records[0]["provenance"]["excel_row"], 4)
        self.assertEqual(records[0]["original"]["identifier"], 1)
        self.assertEqual(records[0]["original"]["url_hyperlink"], "https://example.test/paper-one")
        self.assertEqual(records[0]["normalized"]["url"], "https://example.test/paper-one")
        self.assertEqual(records[1]["validation"]["identifier_status"], "invalid")
        self.assertIn("title_missing", records[1]["validation"]["errors"])
        self.assertEqual(records[1]["validation"]["url_status"], "invalid")

    def test_rejects_workbook_without_required_columns(self):
        path = self._write_workbook([], header=("Num", "Title", "URL", "Topic"))

        with self.assertRaisesRegex(ValueError, "Required catalog columns"):
            load_catalog(path)

    def test_identifier_normalization(self):
        cases = [
            (1, ("1", "valid")),
            (1.0, ("1", "valid")),
            ("001", ("1", "valid")),
            ("2.0", ("2", "valid")),
            (None, (None, "missing")),
            ("", (None, "missing")),
            ("1.5", (None, "invalid")),
            (True, (None, "invalid")),
            (-1, (None, "invalid")),
        ]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(normalize_identifier(value), expected)

    def test_formula_identifier_uses_cached_value_and_preserves_formula(self):
        path = self._write_workbook(
            [
                (1, "Paper One", "https://example.test/one", "Category"),
                ("=A4+1", "Paper Two", "https://example.test/two", "Category"),
            ]
        )
        namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        with ZipFile(path) as source:
            entries = {name: source.read(name) for name in source.namelist()}
        root = ET.fromstring(entries["xl/worksheets/sheet1.xml"])
        cell = root.find(f".//{{{namespace}}}c[@r='A5']")
        self.assertIsNotNone(cell)
        value = cell.find(f"{{{namespace}}}v")
        self.assertIsNotNone(value)
        value.text = "2"
        entries["xl/worksheets/sheet1.xml"] = ET.tostring(
            root, encoding="utf-8", xml_declaration=True
        )
        rewritten = path.with_suffix(".rewritten.xlsx")
        with ZipFile(rewritten, "w", ZIP_DEFLATED) as destination:
            for name, contents in entries.items():
                destination.writestr(name, contents)
        rewritten.replace(path)

        records, _ = load_catalog(path)

        self.assertEqual(records[1]["original"]["identifier"], "=A4+1")
        self.assertEqual(records[1]["original"]["identifier_display_value"], 2)
        self.assertEqual(records[1]["normalized"]["identifier"], "2")
        self.assertEqual(records[1]["validation"]["identifier_status"], "valid")

    def test_quality_and_category_analysis(self):
        path = self._write_workbook(
            [
                (1, "Paper A", "https://example.test/a", "Cat"),
                (1, "Paper A", "https://example.test/a", "Cat"),
                ("bad", None, "not-a-url", " cat "),
                (3, "Paper C", None, None),
            ]
        )
        records, workbook_info = load_catalog(path)

        summary, distribution = analyze_catalog(records, workbook_info)

        self.assertEqual(summary["total_populated_entries"], 4)
        self.assertEqual(summary["unique_catalog_identifiers"], 2)
        self.assertEqual(len(summary["duplicate_identifiers"]), 1)
        self.assertEqual(len(summary["duplicate_normalized_titles"]), 1)
        self.assertEqual(len(summary["duplicate_normalized_urls"]), 1)
        self.assertEqual(len(summary["completely_duplicated_entries"]), 1)
        self.assertEqual(summary["invalid_identifiers"]["count"], 1)
        self.assertEqual(summary["missing_titles"]["count"], 1)
        self.assertEqual(summary["invalid_urls"]["count"], 1)
        self.assertEqual(summary["missing_urls"]["count"], 1)
        self.assertEqual(summary["category_analysis"]["uncategorized_entries"], 1)
        self.assertEqual(summary["category_analysis"]["distinct_categories"], 2)
        self.assertEqual(sum(row["count"] for row in distribution), 3)
        self.assertEqual(len(summary["category_label_quality"]["inconsistent_labels"]), 1)

    def test_matching_conflicts_ambiguity_unmatched_and_duplicate_hashes(self):
        inventory = [
            self._inventory_record(1, "Alpha", "hash-alpha", embedded_title="Alpha"),
            self._inventory_record(2, "Beta", "hash-beta"),
            self._inventory_record(3, "Same", "hash-duplicate"),
            self._inventory_record(4, "Same", "hash-duplicate"),
            self._inventory_record(5, "Other", "hash-other"),
        ]
        catalog = [
            self._catalog_record(1, 1, "Alpha"),
            self._catalog_record(2, 2, "Other"),
            self._catalog_record(3, None, "Beta"),
            self._catalog_record(4, 3, "Same"),
            self._catalog_record(5, 99, "Same"),
            self._catalog_record(6, 6, "Unknown"),
        ]

        mappings = match_catalog_to_inventory(catalog, inventory)
        summary = reconcile(catalog, inventory, mappings)

        self.assertEqual(mappings[0]["matching_status"], "confirmed")
        self.assertEqual(mappings[0]["matching_method"], "identifier_and_filename_title")
        self.assertEqual(mappings[1]["matching_status"], "matched_with_inconsistency")
        self.assertEqual(mappings[1]["associated_pdf_relative_path"], "005 - Other.pdf")
        self.assertEqual(len(mappings[1]["potential_alternative_matches"]), 1)
        self.assertEqual(mappings[2]["matching_status"], "potential_match")
        self.assertEqual(mappings[2]["matching_method"], "filename_title_only")
        self.assertEqual(mappings[3]["matching_status"], "confirmed")
        self.assertEqual(len(mappings[3]["potential_alternative_matches"]), 1)
        self.assertEqual(mappings[4]["matching_status"], "ambiguous")
        self.assertEqual(mappings[5]["matching_status"], "unmatched")
        self.assertEqual(len(summary["exact_duplicate_pdf_groups"]), 1)
        self.assertEqual(
            summary["exact_duplicate_pdf_groups"][0]["pdf_files"],
            ["003 - Same.pdf", "004 - Same.pdf"],
        )
        self.assertEqual(summary["distinct_pdf_contents"], 4)
        self.assertIn("004 - Same.pdf", summary["pdf_files_without_corresponding_catalog_entries"])

    def test_shortened_filename_prefix_supports_identifier_match(self):
        inventory = [self._inventory_record(1, "WOLF", "hash-wolf")]
        catalog = [
            self._catalog_record(
                1,
                1,
                "WOLF: Werewolf-based Observations for LLM Deception and Falsehoods",
            )
        ]

        mapping = match_catalog_to_inventory(catalog, inventory)[0]

        self.assertEqual(mapping["matching_status"], "confirmed")
        self.assertEqual(mapping["matching_method"], "identifier_and_filename_title_prefix")

    def test_long_filename_truncated_mid_word_matches_transparently(self):
        full_title = (
            "A Very Long Scientific Paper Title With Enough Words to Represent a Filename That "
            "Ends in Awaren"
        )
        catalog_title = f"{full_title}ess"
        inventory = [self._inventory_record(2, full_title, "hash-long")]
        catalog = [self._catalog_record(1, 1, catalog_title)]

        mapping = match_catalog_to_inventory(catalog, inventory)[0]

        self.assertEqual(mapping["matching_status"], "potential_match")
        self.assertEqual(mapping["matching_method"], "filename_title_prefix_only")
        self.assertEqual(mapping["associated_pdf_relative_path"], f"002 - {full_title}.pdf")

    def test_run_is_deterministic_and_writes_all_artifacts(self):
        catalog_path = self._write_workbook(
            [(1, "Paper One", "https://example.test/one", "Foundations")]
        )
        inventory_path = self._write_inventory([self._inventory_record(1, "Paper One", "hash-one")])
        outputs = self._outputs()

        run_analysis(catalog_path, inventory_path, outputs, source_dir=self.source)
        first = {name: path.read_bytes() for name, path in outputs.items()}
        run_analysis(catalog_path, inventory_path, outputs, source_dir=self.source)

        self.assertEqual(set(first), set(OUTPUT_KEYS))
        self.assertTrue(all(path.is_file() for path in outputs.values()))
        self.assertEqual(first, {name: path.read_bytes() for name, path in outputs.items()})

    def test_safe_paths_reject_input_overwrite_and_output_collision(self):
        catalog_path = self._write_workbook(
            [(1, "Paper One", "https://example.test/one", "Foundations")]
        )
        inventory_path = self._write_inventory([self._inventory_record(1, "Paper One", "hash-one")])
        outputs = self._outputs()
        outputs["normalized_catalog"] = catalog_path

        with self.assertRaisesRegex(ValueError, "Path collision"):
            run_analysis(catalog_path, inventory_path, outputs, source_dir=self.source)

        outputs = self._outputs()
        outputs["catalog_summary"] = outputs["normalized_catalog"]
        with self.assertRaisesRegex(ValueError, "Path collision"):
            run_analysis(catalog_path, inventory_path, outputs, source_dir=self.source)

    def test_safe_paths_resolve_symbolic_links(self):
        catalog_path = self._write_workbook(
            [(1, "Paper One", "https://example.test/one", "Foundations")]
        )
        inventory_path = self._write_inventory([self._inventory_record(1, "Paper One", "hash-one")])
        outputs = self._outputs()
        alias = self.root / "catalog-alias.jsonl"
        alias.symlink_to(catalog_path)
        outputs["normalized_catalog"] = alias

        with self.assertRaisesRegex(ValueError, "Path collision"):
            run_analysis(catalog_path, inventory_path, outputs, source_dir=self.source)

    def test_safe_paths_reject_output_inside_source_directory(self):
        catalog_path = self._write_workbook(
            [(1, "Paper One", "https://example.test/one", "Foundations")]
        )
        inventory_path = self._write_inventory([self._inventory_record(1, "Paper One", "hash-one")])
        outputs = self._outputs()
        outputs["normalized_catalog"] = self.source / "paper.pdf"

        with self.assertRaisesRegex(ValueError, "outside the source PDF directory"):
            run_analysis(catalog_path, inventory_path, outputs, source_dir=self.source)

        self.assertFalse((self.source / "paper.pdf").exists())

    def test_safe_paths_reject_symlink_alias_into_source_directory(self):
        catalog_path = self._write_workbook(
            [(1, "Paper One", "https://example.test/one", "Foundations")]
        )
        inventory_path = self._write_inventory([self._inventory_record(1, "Paper One", "hash-one")])
        source_alias = self.root / "source-alias"
        source_alias.symlink_to(self.source, target_is_directory=True)
        outputs = self._outputs()
        outputs["catalog_summary"] = source_alias / "summary.json"

        with self.assertRaisesRegex(ValueError, "outside the source PDF directory"):
            run_analysis(catalog_path, inventory_path, outputs, source_dir=self.source)

        self.assertFalse((self.source / "summary.json").exists())

    def test_safe_paths_reject_temporary_symlink_into_source_directory(self):
        catalog_path = self._write_workbook(
            [(1, "Paper One", "https://example.test/one", "Foundations")]
        )
        inventory_path = self._write_inventory([self._inventory_record(1, "Paper One", "hash-one")])
        protected_pdf = self.source / "paper.pdf"
        protected_pdf.write_text("unchanged")
        outputs = self._outputs()
        outputs["normalized_catalog"].parent.mkdir(parents=True)
        temporary = outputs["normalized_catalog"].with_name(
            f".{outputs['normalized_catalog'].name}.tmp"
        )
        temporary.symlink_to(protected_pdf)

        with self.assertRaisesRegex(ValueError, "temporary output must not be a symbolic link"):
            run_analysis(catalog_path, inventory_path, outputs, source_dir=self.source)

        self.assertEqual(protected_pdf.read_text(), "unchanged")


if __name__ == "__main__":
    unittest.main()
