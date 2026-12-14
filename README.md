# Reticle

**The pixels can stay. The calibration can change.**

Reticle compares recorded microscopy TIFF calibration before and after export. It checks supported plane mappings, normalizes units and retains exact input identities in JSON receipts. It reads metadata, not specimen pixels or instrument accuracy.

<picture>
  <source media="(max-width: 600px)" srcset="docs/presentation/calibration-strip-mobile.png">
  <img src="docs/presentation/calibration-strip.png" alt="Actual synthetic TIFF comparison: the same three 8 by 12 sample planes retain every value while recorded Z spacing changes from 1.5 to 3 micrometres. Common relative-Z rulers use zero chosen for illustration; thumbnails do not depict slice thickness. Reticle compares metadata, while the fixture generator separately confirms identical arrays.">
</picture>

**Same samples, different recorded spacing.** In the [recorded installed-CLI run](docs/presentation/README.md), source and changed export share all 288 synthetic samples. Their declared Z steps differ, so Reticle exits **1**. The separate `0.25 µm → 250 nm` control agrees and exits **0**. An ordinary TIFF loses Z information and has unverified plane mapping; the mixed batch retains all three results and exits **2**.

[Review a report with labels omitted](docs/label-free-review.html) · [Reopen the complete worked example](docs/presentation/worked-example.zip) · [Earlier HTML report](docs/presentation/comparison.html) · [JSON receipt](docs/presentation/comparison.json) · [Figure source and limits](docs/presentation/calibration-strip-provenance.md) · [Recheck details](docs/presentation/README.md)

A fresh receipt recheck detects changed input bytes even when metadata still agrees. This binds an inspected snapshot; it does not prove physical calibration or pixel equality. GitHub displays HTML as source. For the **current label-free report**, open [label-free-review.html](docs/label-free-review.html), choose **Download raw file** and open the saved file locally. The **historical ZIP** contains the earlier `comparison.html`. Extract it before opening the report or [replaying that run](#replay-the-historical-example).

Use **`--list-series FILE`** to inspect the available series before selecting one. Recorded names can contain sensitive labels and cannot establish specimen identity. The [original 0.1.0 report](docs/synthetic-comparison.html) and [capture](docs/synthetic-comparison.png) remain historical and unchanged. Current source is `0.1.1.dev0`; the existing setup, series selection, batch and recheck routes follow.

## Run

Python 3.12 or later. This checkout is `0.1.1.dev0`; the [v0.1.0 release](https://github.com/nazeeh111/Reticle/releases/tag/v0.1.0) remains a historical snapshot without source-bound recheck receipts.

```sh
git clone https://github.com/nazeeh111/Reticle.git
cd Reticle
python -m venv .venv
. .venv/bin/activate
python -m pip install .
python examples/make_fixtures.py
reticle examples/source.ome.tif examples/changed.ome.tif
# Exit 1: recorded Z spacing changed.
reticle examples/source.ome.tif examples/unit-equivalent.ome.tif --format html --output unit-equivalent.html
# Exit 0: 0.25 µm and 250 nm describe the same X spacing.
```

To inspect the committed synthetic inputs without generating files, use `reticle --list-series docs/presentation/inputs/source.ome.tif`. The listing shows one checked series with 12 × 8 samples on each of three planes, spaced 1.5 µm apart in Z.

Run the commands separately if your shell stops on a nonzero exit. The synthetic fixture generator writes only to `examples/` and refuses to replace an existing generated fixture. The changed export has identical pixels and doubles the recorded Z spacing from 1.5 to 3 µm. The equivalent export records X spacing as 250 nm instead of 0.25 µm. Open `unit-equivalent.html` in a browser; it contains no image pixels, scripts or remote assets. The three-pair example below writes a separate `comparison.html` report.

Exit codes: `0` means required calibration values agree and the supported plane mapping was checked; `1` means a calibration or dimension difference, or missing required calibration; `2` means a file, mapping or input could not be checked. Agreement does not prove instrument accuracy or pixel equality.

## Select the image series

List the source and export separately. Indices start at zero in each file. Confirm which images represent the same specimen before comparing them.

```sh
reticle --list-series raw.ome.tif
reticle --list-series exported.ome.tif --format json --output series.json
reticle raw.ome.tif exported.ome.tif --source-series 1 --export-series 0
```

Each listing reports labels, known dimensions, spacing in micrometres and the mapping check. The JSON inventory includes a file digest and detailed calibration provenance. It is separate from a comparison receipt. An inventory exits 0 when every supported mapping checks out, even if a spacing is absent, and 2 if the file cannot be inspected or any mapping is unverified. Reticle never pairs images by name.

## Reproduce the shown report

After [installing Reticle](#run), run these commands separately from the checkout. The [committed manifest](docs/presentation/pairs.json) points to the same synthetic TIFFs used in the figure. The comparison exits **2** because the third pair has unverified plane mapping. Open `review.html` locally. A successful `cmp` prints nothing and confirms that the file matches the [shown report](docs/label-free-review.html) byte for byte.

```sh
reticle --manifest docs/presentation/pairs.json --format html --hide-labels --output review.html
cmp review.html docs/label-free-review.html
```

### Replay the historical example

From the extracted [worked example](docs/presentation/worked-example.zip), `python -I -B reopen.py` checks the recorded member hashes and outcomes with the standard library. The optional native recheck compares all six Reticle source files against [recorded hashes](docs/presentation/runtime.json). It requires [commit 7b2ef38b7506aabc01745b3eae68ff035960c1de](https://github.com/nazeeh111/Reticle/tree/7b2ef38b7506aabc01745b3eae68ff035960c1de). The development version number alone cannot select that snapshot.

Use a separate environment for this historical run. The commands below use POSIX paths and require Git for the pinned install.

```sh
python -m venv .reticle-history
.reticle-history/bin/python -m pip install "git+https://github.com/nazeeh111/Reticle.git@7b2ef38b7506aabc01745b3eae68ff035960c1de"
.reticle-history/bin/python -I -B reopen.py --native
```

Expect recorded statuses `[1, 0, 2]` and a true `nativeFreshComparisonAndFreshReceiptRecheck`. The script compares the bundled TIFFs and rechecks a fresh, local receipt. The stored absolute paths remain historical.

## Review a mixed batch

After generating the fixtures above, compare the three existing pairs in one report.

```sh
reticle --manifest examples/pairs.json --progress --format html --output comparison.html
```

Open `comparison.html` locally. The totals separate agreement, differences and unverified comparisons. Follow a flagged pair link to its actual spacing and open **Compared file identities** for digest details. Optional `--progress` prints pair counts and outcomes to stderr, keeping JSON or HTML output clean. It reports before and after each pair, not progress within a file snapshot. This demonstration exits **2** because the ordinary TIFF pair has unverified plane mapping; its other two results remain in the report. Reusing an existing report path is refused. Choose a new filename to generate another report. The saved example contains no image pixels, JavaScript or remote assets.

List each comparison in a JSON manifest. Paths resolve relative to its directory.

```json
[
  {"source": "raw/sample-a.ome.tif", "export": "export/sample-a.ome.tif"},
  {"source": "raw/series.ome.tif", "export": "export/series.ome.tif", "source_series": 1, "export_series": 0}
]
```

```sh
reticle --manifest pairs.json --format json --output calibration.json
```

## Make a presentation copy

Keep the complete receipt locally. The [reproduction commands](#reproduce-the-shown-report) make a copy without file names or series labels. The three synthetic pairs yield one agreement, one difference and one unverified comparison.

`--hide-labels` applies only to comparison text and HTML. It replaces file names and paths with pair numbers, omits series names, file sizes and digests, and substitutes issue codes for diagnostic details. Series indices, dimensions, calibration values and pair order can still reveal information about the study. Review the copy before sharing it. The terminal can still show local errors and output paths.

Reports never overwrite existing files or input paths. A failed pair is included in the report and does not suppress results from other pairs.
Each pair has a verdict: verified agreement, differences found, or agreement cannot be established. Display names keep manifest-relative paths so equally named files remain distinguishable. By default comparisons include recorded series names, which may be sensitive. JSON receipts also contain resolved absolute input paths. Names are descriptive metadata, not proof of specimen identity.

## What is checked

- Spatial calibration values, normalized to micrometres with their original value, unit and metadata source retained.
- Recorded X/Y/Z/C/T dimensions where available.
- The selected recorded series names and explicit indexes, without using names to infer identity or pair images.
- Supported single-file scalar OME-TIFF plane mappings, so metadata is not silently attached to the wrong image series.
- A supported OME scalar numeric pixel type matching each mapped TIFF plane's declared type.
- Ordinary scalar TIFF X/Y resolution declarations. These are labeled as TIFF resolution rather than independently measured microscope calibration.

Missing calibration is never assumed to be 1 µm/pixel. Z spacing is optional when both selected images are known to have one Z plane and neither declares Z calibration. A Z unit that cannot be normalized leaves Z unknown even for a single plane. The comparison combines axis diagnostics, so “Unknown or missing” can mean an unsupported declaration on either side. Inspect each file separately with `--list-series` to locate the issue. Unsupported layouts and metadata are reported as unverified, not quietly accepted.

Reticle is a metadata comparison, not a pixel comparison, image registration tool, calibration procedure, or full OME schema validator. It does not establish acquisition quality, instrument accuracy or scientific validity. See [design and scope](docs/design.md).

## Development

```sh
python -m unittest discover -s tests -v
```

The [Chrome check](tests/browser.cjs) renders a synthetic report on the Python 3.14 workflow job. The `reticle-reports` artifact keeps screenshots at 320, 390, 768 and 1440 pixels for seven days for manual review. Automated accessibility checks alone cannot establish compliance.

Synthetic fixtures test metadata changes independently of pixel content. No private microscopy data is included.
For a release check, build a wheel with `python -m pip wheel --no-deps --wheel-dir dist .`, install it in a fresh virtual environment, and run its `reticle` command from outside this checkout with `PYTHONPATH` unset. Run `python scripts/verify_workflow.py` against the generated examples and check both batch reports and output-file refusal. Local check results and remaining limits belong in the release evidence; a local pass does not stand in for a live CI run.

## Rechecking a saved JSON report

Comparison receipts include a versioned policy, each selected series index and recorded name, and SHA-256 and byte length for the exact source and export snapshots inspected. Current comparisons use `reticle-metadata-3`. Reticle also accepts earlier policies 1 and 2 from this package version and compares their original fields with a fresh evaluation. A formerly missed page conflict or a value just outside tolerance can invalidate an older finding. Keep the old receipt and create a separate new report for review.

The receipt records absolute input paths, so treat reports as potentially sensitive. Run `reticle --recheck calibration.json` from any directory to re-inspect those paths and require the same bytes, selections, policy and comparison. A mismatch, incomplete report, report from another Reticle version, or unreadable input exits 2. A matching report retains its original aggregate status. Only recheck reports you trust because Reticle opens the recorded paths. Text and HTML are presentation formats and are not replay receipts.

For byte identity, Reticle copies and hashes each entire input before inspecting its metadata; it does not decode pixels. Each input is limited to 1 GiB, and temporary storage must hold one full input during inspection. A file edited during copying can produce a mixed snapshot: the receipt binds the bytes actually inspected, not a claim that the snapshot existed as an atomic source generation. A later file change is detected on recheck; no protection is claimed against edits after a successful recheck. These checks do not establish pixel equality or physical calibration.

Image and recheck-receipt inputs must be regular files. Reticle opens and checks the actual file descriptor without waiting on pipes, checks the declared file size before reading, and enforces the size limit while reading as well. This admission depends on operating-system nonblocking file-open support; platforms without it refuse the operation. Recheck compares JSON value types as well as values, so changing a boolean to a number does not preserve a receipt.

Comparison JSON is limited to **4 MiB** of UTF-8, including the final newline. Reticle checks the same limit when creating and rechecking a receipt. If a batch exceeds it, exit 2 leaves the destination available. Split the manifest into smaller batches or use text or HTML for presentation.

Batch manifests use the same regular-file admission, with a separate 1 MiB
limit. Reports are completely written and flushed to an owned sibling stage,
then published without replacing an existing destination. A failed write leaves
the final path available for retry. This requires filesystem hard-link support.
If publication succeeds but stage cleanup fails, the complete report is retained
and stderr identifies the leftover stage. Abrupt termination can leave a stage;
keep parent directories stable. Directory durability after power loss and hostile
directory races are not established.

## License

Reticle is [MIT licensed](LICENSE). Its TIFF reader, [tifffile](https://github.com/cgohlke/tifffile), and XML parser, [defusedxml](https://github.com/tiran/defusedxml), retain their own licenses.
