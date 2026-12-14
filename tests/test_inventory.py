"""Independent disk fixtures for explicit series selection and exact tolerance."""

import contextlib
import io
import itertools
import json
import tempfile
import unittest
from decimal import localcontext
from pathlib import Path
from unittest.mock import patch

import tifffile
from test_core import image_xml, ome_xml, write_ome

from reticle.batch import compare_batch, exit_status, recheck_report
from reticle.cli import main
from reticle.core import compare_series, inspect_file

SIZE = 'PhysicalSizeX="1" PhysicalSizeY=".25"'


def plane(index, first, count=1):
    return image_xml(
        index=index,
        shape=(4, 3, count, 1, 1),
        calibration=SIZE,
        mapping=f'<TiffData IFD="{first}" PlaneCount="{count}"/>',
    )


class InventoryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "private.ome.tif"
        write_ome(self.path, ome_xml([plane(0, 0), plane(1, 1)]))

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = main(list(map(str, args)))
        return status, out.getvalue(), err.getvalue()

    def test_all_owners_of_overlapping_ranges_are_marked_in_every_order(self):
        # Two competing single pages and a two-plane image, plus a disjoint control.
        for order in itertools.permutations([plane(0, 0), plane(1, 1), plane(2, 0, 2)]):
            write_ome(self.path, ome_xml([*order, plane(3, 2)]), count=3)
            images = inspect_file(self.path)["series"]
            self.assertEqual([s["verified_mapping"] for s in images], [False] * 3 + [True])
            for image in images[:3]:
                self.assertIn("duplicate_mapping", [issue["code"] for issue in image["issues"]])
            pair = dict(source=self.path, export=self.path, source_series=1, export_series=1)
            self.assertEqual(exit_status(compare_batch([pair])), 2)
        self.assertEqual(self.cli("--list-series", self.path)[0], 2)

    def test_complete_inventory_then_choose_by_index_without_decoding(self):
        before = self.path.read_bytes()
        with patch.object(tifffile.TiffPage, "asarray", side_effect=AssertionError("pixel decode")):
            code, text, _ = self.cli("--list-series", self.path)
            self.assertEqual(code, 0)
            for term in ("Series 0", "Series 1", "X=4", "0.25", "--source-series"):
                self.assertIn(term, text)
            code, raw, _ = self.cli("--list-series", self.path, "--format", "json")
            self.assertEqual(code, 0)
            document = json.loads(raw)
            self.assertEqual(document["basename"], self.path.name)
            self.assertEqual([s["index"] for s in document["series"]], [0, 1])
            self.assertNotIn(str(self.path.parent), raw)
            self.assertEqual(self.cli(self.path, self.path)[0], 2)
            self.assertIn("--list-series", self.cli(self.path, self.path)[1])
            self.assertEqual(
                self.cli(self.path, self.path, "--source-series", 1, "--export-series", 0)[0], 0
            )
        self.assertEqual(self.path.read_bytes(), before)

    def test_label_free_reports_cover_errors_and_leave_receipts_intact(self):
        batch = self.path.with_name("pairs.json")
        batch.write_text(
            json.dumps(
                [
                    {
                        "source": self.path.name,
                        "export": self.path.name,
                        "source_series": 1,
                        "export_series": 1,
                    },
                    {"source": self.path.name, "export": "missing-private.tif"},
                ]
            )
        )
        for fmt in ["text", "html"]:
            code, out, _ = self.cli("--manifest", batch, "--format", fmt, "--hide-labels")
            self.assertEqual(code, 2)
            self.assertNotIn("private", out)
            self.assertNotIn("Series 1 → Series 1", out)
            self.assertNotIn("SHA-256", out)
            self.assertIn("Cannot establish agreement", out)
            self.assertIn("Verified agreement", out)
            self.assertIn("Labels omitted", out)
        with self.assertRaises(SystemExit):
            self.cli(self.path, self.path, "--format", "json", "--hide-labels")
        with self.assertRaises(SystemExit):
            self.cli("--list-series", self.path, "--source-series", 0)
        code, _, err = self.cli("--list-series", self.path, "--output", self.path)
        self.assertEqual(code, 2)
        self.assertIn("cannot be an input path", err)

    def test_duplicate_json_keys_are_refused_before_comparison_or_recheck(self):
        file = self.path.with_name("manifest.json")
        file.write_text('[{"source":"a","export":"b","source":"c"}]')
        with patch("reticle.batch.inspect_snapshot") as read:
            code, _, err = self.cli("--manifest", file)
            self.assertEqual(code, 2)
            self.assertIn("Duplicate", err)
            read.assert_not_called()
        file.write_text('{"pairs":[],"pairs":[]}')
        self.assertIn("Duplicate", self.cli("--recheck", file)[2])

    def test_exact_boundary_ignores_ambient_rounding_and_rechecks_historical_receipts(self):
        export = self.path.with_name("after.ome.tif")
        write_ome(self.path, ome_xml([plane(0, 0)]), count=1)
        for size, expected in [
            ("0.999999999", "same"),
            ("0.99999999899999999999999999999999999999999999", "changed"),
        ]:
            write_ome(
                export,
                ome_xml([plane(0, 0).replace('PhysicalSizeX="1"', f'PhysicalSizeX="{size}"')]),
                count=1,
            )
            for precision in (4, 28, 90):
                with localcontext() as ctx:
                    ctx.prec = precision
                    a = inspect_file(self.path)["series"][0]
                    b = inspect_file(export)["series"][0]
                    self.assertEqual(compare_series(a, b)["axes"][0]["status"], expected)
                    self.assertEqual(compare_series(b, a)["axes"][0]["status"], expected)
        receipt = compare_batch([dict(source=self.path, export=self.path)])
        self.assertEqual(receipt["receipt_policy"], "reticle-metadata-3")
        receipt["receipt_policy"] = "reticle-metadata-2"
        recheck_report(receipt)

    def test_seeded_ranges_match_a_page_by_page_ownership_oracle(self):
        import random

        rng = random.Random(612)
        for case in range(64):
            starts = [rng.randrange(0, 9) for _ in range(rng.randrange(2, 8))]
            claims = [set(range(start, start + rng.randrange(1, 4))) for start in starts]
            expected = [
                not any(mine & other for j, other in enumerate(claims) if i != j)
                for i, mine in enumerate(claims)
            ]
            images = [plane(i, min(c), len(c)) for i, c in enumerate(claims)]
            write_ome(self.path, ome_xml(images), count=11)
            self.assertEqual(
                [s["verified_mapping"] for s in inspect_file(self.path)["series"]], expected, case
            )

    def test_refused_ownership_scan_cannot_leave_an_earlier_series_verified(self):
        with patch("reticle.core.MAX_MAPPING_STEPS", 1):
            series = inspect_file(self.path)["series"]
        for item in series:
            self.assertFalse(item["verified_mapping"])
            self.assertIn("incomplete_ownership", [i["code"] for i in item["issues"]])

    def test_hidden_copy_omits_raw_diagnostics_but_keeps_unresolved_status(self):
        private = 'PhysicalSizeXUnit="sensitive-test-label"'
        image = plane(0, 0).replace(SIZE, f"{SIZE} {private}")
        write_ome(self.path, ome_xml([image]), count=1)
        for fmt in ["text", "html"]:
            code, output, _ = self.cli(self.path, self.path, "--format", fmt, "--hide-labels")
            self.assertEqual(code, 2)
            self.assertNotIn("sensitive-test-label", output)
            self.assertIn("unsupported_unit", output)
            self.assertIn("Cannot establish agreement", output)

    def test_changed_second_input_names_the_pair_on_recheck(self):
        path = self.path.with_name("other.ome.tif")
        write_ome(path, ome_xml([plane(0, 0)]), count=1)
        original = dict(source=self.path, export=self.path, source_series=0, export_series=0)
        report = compare_batch([original, {**original, "export": path}])
        recheck_report(report)
        with path.open("ab") as stream:
            stream.write(b"new")
        with self.assertRaisesRegex(ValueError, "pair 2.*snapshot changed"):
            recheck_report(report)

    def test_tiff_rational_at_relative_boundary_uses_original_resolution(self):
        import numpy as np

        # 30,000 pixels / cm is exactly 1/3 µm per pixel. The normalized
        # decimal in a display field is an approximation to this ratio.
        plain = self.path.with_name("third.tif")
        tifffile.imwrite(
            plain,
            np.zeros((3, 4), dtype=np.uint16),
            metadata=None,
            resolution=(30000, 40000),
            resolutionunit="CENTIMETER",
        )
        for size, expected in [("0.333333333", 0), ("0.333333332" + "9" * 64, 1)]:
            image = plane(0, 0).replace('PhysicalSizeX="1"', f'PhysicalSizeX="{size}"')
            write_ome(self.path, ome_xml([image]), count=1)
            self.assertEqual(self.cli(plain, self.path)[0], expected)

    def test_label_free_example_is_reproduced_by_the_current_cli(self):
        docs = Path(__file__).parents[1] / "docs"
        manifest = docs / "presentation" / "pairs.json"
        status, html, _ = self.cli("--manifest", manifest, "--format", "html", "--hide-labels")
        self.assertEqual(status, 2)
        self.assertEqual(html, (docs / "label-free-review.html").read_text(encoding="utf-8"))
        self.assertIn('href="#pair-1"', html)
        self.assertNotIn('href="#pair-2"', html)
        self.assertIn('href="#pair-3"', html)
        self.assertNotIn("inputs/", html)
        self.assertNotIn("Image0", html)
        self.assertNotIn("<script", html)

    def test_unsupported_single_plane_z_is_unknown_even_without_labels(self):
        normal = self.path.with_name("no-z.ome.tif")
        write_ome(normal, ome_xml([plane(0, 0)]), count=1)
        self.assertEqual(self.cli(normal, normal)[0], 0)
        self.assertIn("Z: not applicable", self.cli(normal, normal)[1])
        for declaration in (
            'PhysicalSizeZ="12" PhysicalSizeZUnit="pixel"',
            'PhysicalSizeZ="12" PhysicalSizeZUnit="reference frame"',
            'PhysicalSizeZUnit="private-unit"',
        ):
            image = plane(0, 0).replace(SIZE, f"{SIZE} {declaration}")
            write_ome(self.path, ome_xml([image]), count=1)
            for pair in ((self.path, normal), (normal, self.path)):
                code, raw, _ = self.cli(*pair, "--format", "json")
                self.assertEqual(code, 2)
                z = json.loads(raw)["pairs"][0]["comparison"]["axes"][2]
                self.assertEqual((z["status"], z["required"]), ("unknown", True))
                for fmt in ("text", "html"):
                    for flags in ((), ("--hide-labels",)):
                        code, out, _ = self.cli(*pair, "--format", fmt, *flags)
                        self.assertEqual(code, 2)
                        self.assertNotIn("not applicable", out)
                        self.assertNotIn("Not recorded", out)
                        self.assertIn("Z: unknown" if fmt == "text" else ">unknown</span>", out)
                        if flags:
                            self.assertNotIn("private-unit", out)

    def test_oversized_receipt_is_refused_without_writing_then_can_retry(self):
        label = "example " * 2700
        image = plane(0, 0).replace('Name="Series 0"', f'Name="{label}"')
        write_ome(self.path, ome_xml([image]), count=1)
        manifest = self.path.with_name("pairs.json")
        target = self.path.with_name("receipt.json")
        pair = dict(source=self.path.name, export=self.path.name)
        manifest.write_text(json.dumps([pair] * 100))
        args = ("--manifest", manifest, "--format", "json", "--output", target)
        code, out, err = self.cli(*args)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("4 MiB", err)
        self.assertFalse(target.exists())
        self.assertFalse(list(target.parent.glob(".reticle-*.tmp")))
        manifest.write_text(json.dumps([pair]))
        self.assertEqual(self.cli(*args)[0], 0)
        self.assertEqual(self.cli("--recheck", target)[0], 0)
        before = target.read_bytes()
        self.assertEqual(self.cli(*args)[0], 2)
        self.assertEqual(target.read_bytes(), before)
        # Even stdout must refuse a receipt that cannot be read back. Count
        # UTF-8 bytes, including the final newline and non-ASCII units.
        self.assertLess(len(before.decode()), len(before))
        with patch("reticle.cli.MAX_RECEIPT_BYTES", len(before) - 1):
            self.assertEqual(self.cli(*args[:-2])[:2], (2, ""))
            self.assertEqual(self.cli("--recheck", target)[0], 2)
        with patch("reticle.cli.MAX_RECEIPT_BYTES", len(before)):
            self.assertEqual(self.cli(*args[:-2])[:2], (0, before.decode()))
            self.assertEqual(self.cli("--recheck", target)[0], 0)

    def test_legacy_reused_ifd_diagnostic_replays_only_for_the_real_owner(self):
        write_ome(self.path, ome_xml([plane(0, 0), plane(1, 0)]), count=1)
        pair = dict(source=self.path, export=self.path, source_series=0, export_series=0)
        old = compare_batch([pair])
        old["receipt_policy"] = "reticle-metadata-2"
        record = old["pairs"][0]
        self.assertFalse(record["comparison"]["verified"])
        expected = "IFD 0 is reused by Image 1"
        for group in (record["issues"], record["comparison"]["issues"]):
            collisions = [issue for issue in group if issue["code"] == "duplicate_mapping"]
            self.assertTrue(collisions)
            self.assertTrue(all(issue["message"] == expected for issue in collisions))
        recheck_report(old)
        for replacement in ("IFD 0 is reused by Image 0", "IFD 8 is reused by Image 1", "other"):
            altered = json.loads(json.dumps(old).replace(expected, replacement))
            with self.assertRaisesRegex(ValueError, "pair 1"):
                recheck_report(altered)
        record["receipt"]["source"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "snapshot changed"):
            recheck_report(old)
