"""Self-contained reports: no scripts, external assets, or embedded images."""

import json
from html import escape

VERDICTS = {
    0: "Verified agreement",
    1: "Differences found",
    2: "Cannot establish agreement",
}


def pair_status(pair):
    if "error" in pair:
        return 2
    comparison = pair["comparison"]
    if not comparison["verified"] or any(i["severity"] == "error" for i in pair["issues"]):
        return 2
    if comparison["shape_changes"] or any(
        axis.get("required", True) and axis["status"] != "same" for axis in comparison["axes"]
    ):
        return 1
    return 0


def _axis_rows(comparison):
    # Combined diagnostics identify an axis, not the file that supplied an
    # invalid declaration. Never turn a conversion failure into definite absence.
    unresolved = {issue.get("axis") for issue in comparison.get("issues", [])}
    for axis in comparison["axes"]:
        missing = "Unknown or missing" if axis["axis"] in unresolved else "Not recorded"
        status = axis["status"] if axis.get("required", True) else "not applicable"
        yield axis, status, scale(axis["source"], missing), scale(axis["export"], missing)


def scale(value, missing="Not recorded"):
    if value is None:
        return missing
    original = f"{value['value']} {value['unit']}"
    normalized = "" if value["unit"] in ("µm", "μm", "um") else f" ({value['micrometres']} µm)"
    return f"{original}{normalized} · {value['source']}"


def inventory_text(document):
    lines = [
        f"Reticle · {document['format']} · {json.dumps(document['basename'], ensure_ascii=False)}",
        "Recorded labels may be sensitive. Choose by zero-based index after checking identity.",
    ]
    for item in document["series"]:
        name = json.dumps(item["name"], ensure_ascii=False)
        mapping = "mapping checked" if item["verified_mapping"] else "mapping unverified"
        dimensions = "  ".join(f"{axis}={item['shape'].get(axis, '?')}" for axis in "XYZCT")
        lines.extend(["", f"Series {item['index']} · {name} · {mapping}", f"  {dimensions}"])
        for axis in "XYZ":
            value = item["calibration"][axis]
            spacing = f"{value['micrometres']} µm" if value else "Unknown"
            lines.append(f"  {axis} spacing  {spacing}")
        lines.extend(f"  {issue['code']} · {issue['message']}" for issue in item["issues"])
    lines.extend(["", "Compare with --source-series N and --export-series M."])
    return "\n".join(lines) + "\n"


def hide_labels(report):
    """Build a presentation copy without free-form input identities or diagnostics."""
    pairs = []
    for index, original in enumerate(report["pairs"], 1):
        item = {"source": f"Source {index}", "export": f"Export {index}"}
        if "error" in original:
            item["error"] = "Input error. Check the full local report for details."
        else:
            issues = [
                {"code": i["code"], "severity": i["severity"], "message": i["code"],
                 "axis": i.get("axis")}
                for i in original["issues"]
            ]
            item.update(source_series=original["source_series"], export_series=original["export_series"],
                        comparison={**original["comparison"], "issues": issues}, issues=issues)
        pairs.append(item)
    return {"version": report["version"], "pairs": pairs, "labels_hidden": True}


def _scope(report):
    return ("Labels omitted. Series indices, dimensions and sampling values can still identify a study."
            if report.get("labels_hidden")
            else "Series names are recorded labels and may be sensitive.")


def _counts(report):
    counts = [0, 0, 0]
    for pair in report["pairs"]:
        counts[pair_status(pair)] += 1
    return counts


def text_report(report):
    lines = [
        "Reticle · calibration comparison",
        _scope(report) + " Check the metadata here and confirm specimen identity separately.",
        "",
    ]
    if len(report["pairs"]) > 1:
        same, changed, unchecked = _counts(report)
        lines.extend([f"Agreement {same} · Differences {changed} · Unverified {unchecked}", ""])
    for pair in report["pairs"]:
        lines.append(f"{pair['source']} → {pair['export']}")
        lines.append(f"  Verdict: {VERDICTS[pair_status(pair)]}")
        if "error" in pair:
            lines.append(f"  Cannot compare: {pair['error']}")
            continue
        names = ""
        if "source_series_name" in pair and "export_series_name" in pair:
            left = json.dumps(pair["source_series_name"], ensure_ascii=False)
            right = json.dumps(pair["export_series_name"], ensure_ascii=False)
            names = f" · names {left} → {right}"
        lines.append(f"  Series {pair['source_series']} → {pair['export_series']}{names}")
        comparison = pair["comparison"]
        for axis, status, source, exported in _axis_rows(comparison):
            lines.append(f"  {axis['axis']}: {status} | {source} → {exported}")
        for change in comparison["shape_changes"]:
            lines.append(f"  Dimensions: {json.dumps(change, ensure_ascii=False)}")
        if not comparison["verified"]:
            lines.append("  Mapping is unverified; agreement is not established.")
        for issue in pair["issues"]:
            lines.append(f"  {issue['severity']}: {issue['code']} · {issue['message']}")
        lines.append("")
    lines.append("Metadata only. Pixel equality and instrument accuracy are not checked.")
    return "\n".join(lines) + "\n"


_STYLE = """
:root{color-scheme:light;font:16px/1.5 system-ui,sans-serif;color:#182e35;
  background:#f6f8f8;--ink:#182e35;--accent:#135e60;--muted:#465d65;--rule:#ccd9dc}
*{box-sizing:border-box}
body{max-width:1064px;margin:auto;padding:32px;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
header{border-top:4px solid var(--accent);padding-block:20px}
h1,h2,p{margin:0}
h1{font-size:32px;line-height:1.15;letter-spacing:-.02em}
h1 small{font-size:16px;margin-left:12px;font-weight:500;color:var(--muted);letter-spacing:0}
header p{max-width:76ch;margin-top:12px}
p,li,dd,dt{font-size:14px}
a,summary{color:var(--accent);text-underline-offset:3px}
:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
.summary{display:grid;grid-template-columns:repeat(3,1fr);margin:20px 0 0;
  padding-block:12px;border-block:1px solid var(--rule)}
.summary div{display:flex;align-items:baseline;gap:12px}
.summary dt{color:var(--muted)}
.summary dd{margin:0;font-size:24px;font-weight:600}
nav{font-size:14px;margin-top:16px;display:flex;flex-wrap:wrap;gap:8px 16px}
nav a{padding:4px 0}
section{background:#fff;border:1px solid var(--rule);border-radius:6px;padding:20px;margin-bottom:16px}
h2{font-size:18px;margin-bottom:12px;line-height:1.35}
h2 span,h2 b{color:var(--muted);font-weight:500}
h2 span{margin-right:12px}
.verdict{display:inline-block;font-weight:650;margin-bottom:8px}
.verified,.same{color:var(--accent)}
.different,.changed,.lost,.error{color:#922f21}
.unverified,.gained,.unknown{color:#70510b}
.scroll{overflow:auto;margin-top:12px}
table{width:100%;border-collapse:collapse;text-align:left;font-size:14px;table-layout:fixed}
th,td{padding:12px 8px;border-bottom:1px solid var(--rule);vertical-align:top}
th:first-child{width:21%}
thead th{font-size:13px;font-weight:550;color:var(--muted);border-top:1px solid var(--rule)}
tbody th span{display:block;font-size:13px;font-weight:550}
details{margin-top:16px}
summary{cursor:pointer;font-weight:550;font-size:14px;width:fit-content;padding-block:4px}
dt{font-weight:550}
dd{margin:0 0 12px}
li{margin-bottom:4px}
ul{padding-left:18px}
footer{padding:8px 0;color:var(--muted);font-size:13px}
@media(max-width:620px){
  body,section{padding:12px}h1{font-size:26px}h1 small{display:block;margin:4px 0 0}
  .summary{gap:8px}.summary div{display:block}.summary dt{font-size:12px}
  .summary dd{font-size:22px}h2{font-size:16px}
  th,td{padding:10px 4px;font-size:13px}th:first-child{width:25%}
  summary,nav a{min-height:44px;padding-block:12px}
}
@media print{
  body{background:white;padding:0}nav{display:none}.scroll{overflow:visible}
  section,tr{break-inside:avoid}summary{display:none}details:not([open]){display:none}
}
"""


def html_report(report):
    def e(value):
        return escape(str(value), quote=True)

    sections, links = [], []
    for index, pair in enumerate(report["pairs"], 1):
        title = f"<h2><span>{index:02}</span> {e(pair['source'])} <b>→</b> {e(pair['export'])}</h2>"
        status = pair_status(pair)
        color = ("verified", "different", "unverified")[status]
        verdict = f'<p class="verdict {color}">{VERDICTS[status]}</p>'
        section = f'<section id="pair-{index}" tabindex="-1">{title}{verdict}'
        if status:
            label = "Differences" if status == 1 else "Unverified"
            links.append(f'<a href="#pair-{index}">Pair {index} · {label}</a>')
        if "error" in pair:
            sections.append(f'{section}<p class="error">Cannot compare: {e(pair["error"])}</p></section>')
            continue
        c = pair["comparison"]
        identity = ""
        receipt = pair.get("receipt")
        if receipt:
            identities = "".join(
                f'<dt>{label}</dt><dd>{e(receipt[key]["bytes"])} bytes · '
                f'SHA-256 <code>{e(receipt[key]["sha256"])}</code></dd>'
                for key, label in (("source", "Source snapshot"), ("export", "Export snapshot"))
            )
            identity = f'<details><summary>Compared file identities</summary><dl>{identities}</dl></details>'
        rows = "".join(
            f'<tr><th scope="row">{e(a["axis"])}<span class="{e(a["status"])}">'
            f'{e(status)}</span></th>'
            f'<td>{e(source)}</td><td>{e(exported)}</td></tr>'
            for a, status, source, exported in _axis_rows(c)
        )
        notes = "".join(f"<li>{e(i['message'])}</li>" for i in pair["issues"])
        shape = "".join(
            f"<li>Dimension {e(change['axis'])} · {e(change['source'])} → {e(change['export'])}</li>"
            for change in c["shape_changes"]
        )
        findings = f"<ul>{shape}{notes}</ul>" if shape or notes else ""
        mapping = "Plane mapping checked" if c["verified"] else "Plane mapping unverified"
        names = ""
        if "source_series_name" in pair and "export_series_name" in pair:
            names = f'<p>Recorded series names: {e(pair["source_series_name"])} → {e(pair["export_series_name"])}</p>'
        sections.append(f"""{section}<p>Series {e(pair["source_series"])} → {e(pair["export_series"])} · {mapping}</p>{names}
<div class="scroll" tabindex="0" role="region" aria-label="Calibration comparison {index}">
<table><thead><tr><th scope="col">Axis</th><th scope="col">Source spacing</th>
<th scope="col">Export spacing</th></tr></thead><tbody>{rows}</tbody></table></div>
{findings}{identity}</section>""")
    summary = ""
    if len(sections) > 1:
        items = "".join(f"<div><dt>{label}</dt><dd>{count}</dd></div>"
                        for label, count in zip(("Agreement", "Differences", "Unverified"), _counts(report)))
        summary = f'<dl class="summary">{items}</dl>'
        if links:
            nav = '<nav aria-label="Pairs needing review">' + "".join(links) + "</nav>"
            if len(links) > 8:
                nav = f"<details><summary>Jump to one of {len(links)} flagged pairs</summary>{nav}</details>"
            summary += nav
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Reticle · calibration comparison</title><style>{_STYLE}</style></head>
<body><header><h1>Reticle <small>Calibration comparison</small></h1>
<p>“Same” means the recorded values agree after unit conversion. {_scope(report)}
Review the selected indices and confirm specimen identity separately.</p>{summary}</header>
<main>{"".join(sections)}</main>
<footer>Reticle {e(report['version'])} · Metadata only. Pixel equality and instrument accuracy are not checked.</footer>
</body></html>
"""
