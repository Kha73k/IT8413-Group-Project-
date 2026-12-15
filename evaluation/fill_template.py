"""Fills the tutor's workbook (test set, results, runs) from the run files and the scores.

    python evaluation/fill_template.py

Reads   evaluation/test_set.csv, evaluation/results/final/<run>.jsonl and evaluation/results/final/scores.csv
Writes  evaluation/IT8413_G1_Test_Set_and_Results.xlsx in place, cell by cell, so the drop-down lists, the protection
        and the formulas stay as the tutor made them (openpyxl would drop the lists).

A score that is already in the workbook is kept: members correct scores in Excel and a rebuild does not undo them.
After a change in scores.csv itself, --scores-from-csv writes all scores from scores.csv instead.
benchmark.jsonl was typed out from the screenshots in benchmark_screenshots/: Claude Projects shows no tokens, and the
seconds were stopped by hand. Close the file in Excel before running this.
"""
import argparse
import csv
import html
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evaluation"))
import pipeline  # noqa: E402
import run_eval  # noqa: E402

BOOK = ROOT / "evaluation" / "IT8413_G1_Test_Set_and_Results.xlsx"
TYPES = {"document": "Answerable only from the documents", "combined": "Requiring information to be combined",
         "unanswerable": "Not answerable from any of the sources",
         "counter-intuitive": "Questions where the correct answer contradicts a common expectation",
         "lookup": "Direct lookups"}
SETS = {"dev": "Development", "held-out": "Held-out"}
CONFIGURATION = {
    "control": "The language model on its own: the question exactly as asked, no system prompt, no sources, no tools.",
    "baseline": "Plain prompting: every source pasted into the prompt as text (all data rows, the block areas and every document "
                "passage), with the tool's answering rules. No retrieval, no tools.",
    "v1": "The tool as first built: functions compute every figure, BM25 retrieval over article-sized passages, citations, "
          "refusal rule, follow-ups.",
    "benchmark": "Claude Projects (claude.ai), used by hand with Sonnet 5.5 at the default effort (Medium). All of us have a paid Claude plan and the questions "
                 "were asked in one of these accounts, but Projects, this model and this effort are in the free plan too. The same data rows, area names and "
                 "document passages as project files, the tool's answering rules as project instructions, a new chat for every question "
                 "(Q08 in the chat of Q07), first answer kept. No switch for web search or memory was found, no answer shows either. "
                 "Answers typed out from screenshots, seconds stopped by hand. The app shows no tokens. Four questions also asked in a "
                 "free account show the same kind of steps (results/final/benchmark_free_check.jsonl).",
}
# Columns of the Results sheet that people judge; everything else comes from the run.
SCORES = {"G": "accuracy", "H": "groundedness", "I": "refusal", "J": "completeness", "N": "failure_category", "O": "reasoning"}
CELL = re.compile(r'<c r="([A-Z]+)(\d+)"([^>]*?)(?:/>|>(.*?)</c>)', re.S)


def evidence(record):
    """What the answer showed as its source: cited passages, and the logged function calls (benchmark: the steps on the screen)."""
    out = [f"[{c['id']}] {c['document']}, {c['title']}" + (f", page {c['page']}" if c["page"] else "") for c in record["citations"]]
    for c in record["tool_calls"]:
        if c["name"] != "search_documents":
            result = {k: v for k, v in c["result"].items() if k not in ("dataset", "blocks_in_area", "filters_applied", "note")}
            if not 0 < len(result.get("rows", [])) <= 3:
                result.pop("rows", None)  # a long list of businesses proves nothing the count does not
            out.append(f"{c['name']}({', '.join(f'{k}={v}' for k, v in c['args'].items())}) = "
                       + json.dumps(result, ensure_ascii=False)[:700])
    return "\n".join(out + record.get("steps", [])) or "None"


def settings_text(record):
    return ", ".join(f"{k} {v}" for k, v in record["settings"].items())


def workbook_cells(questions, label, scores):
    """{sheet name: {cell: value}} for everything the run files and the scores decide."""
    cells = {"Test Set": {}, "Results": {}, "Runs": {}, "Summary": {}}
    for n, q in enumerate(questions, 2):
        for column, value in zip("ABCDEF", (q["id"], q["question"], q["ground_truth"], q["source_location"],
                                            SETS[q["split"]], TYPES[q["type"]])):
            cells["Test Set"][f"{column}{n}"] = value
    row = 2
    for run in (*pipeline.MODES, "benchmark"):
        name = run if run in pipeline.VERSIONS else run.capitalize()
        records = run_eval.read_results(run_eval.RESULTS / label / f"{run}.jsonl")
        for q in questions:
            r, out = records.get(q["id"]), {"A": name, "B": q["id"]}
            if r:
                t = r["tokens"]
                out |= {"E": r["answer"] or f"(no answer: {r['error']})", "F": evidence(r), "M": r["latency_s"]}
                if t:
                    out |= {"K": t["prompt"], "L": t["output"] + t["thoughts"]}
                out |= {c: scores.get((run, q["id"]), {}).get(field) for c, field in SCORES.items()}
            cells["Results"].update({f"{c}{row}": v for c, v in out.items() if v is not None and (v != "" or c in SCORES)})  # "" clears a score
            row += 1
        line = 2 + ["control", "baseline", "v1", "v2", "v3", "v4", "benchmark"].index(run)
        if records:
            change = next((v for v in pipeline.interventions() if v["version"] == run), None)
            text = CONFIGURATION.get(run) or f"{change['base']} with one change: {', '.join(change['changed'])}. {change['reason']}"
            days = sorted({r["time"][:10] for r in records.values()})
            any_record = next(iter(records.values()))
            cells["Runs"].update({f"B{line}": text, f"C{line}": any_record["model"], f"D{line}": settings_text(any_record),
                                  f"E{line}": " to ".join(dict.fromkeys((days[0], days[-1])))})
    price = pipeline.config()["pricing"]
    cells["Summary"] = {"C5": price["input_usd_per_million_tokens"], "C6": price["output_usd_per_million_tokens"]}
    return cells


def fill(xml, values, keep_filled):
    """Put values into the sheet's existing cells. A filled cell in a keep_filled column is left as it is."""
    left = dict(values)

    def put(m):
        column, number, attributes, body = m.groups()
        value = left.pop(column + number, None)
        if value is None or (column in keep_filled and re.search(r"<(?:v|t)[ >]", body or "")):
            return m[0]
        style = re.search(r' s="\d+"', attributes)
        head = f'<c r="{column}{number}"{style[0] if style else ""}'
        if value == "":
            return f"{head}/>"
        if isinstance(value, (int, float)):
            return f"{head}><v>{value}</v></c>"
        text = html.escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(value)), quote=False)
        return f'{head} t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'

    xml = CELL.sub(put, xml)
    assert not left, f"cells not in the template: {list(left)[:5]}"
    return xml


def write(path, cells, keep_scores=True):
    with zipfile.ZipFile(path) as z:
        files = {i.filename: z.read(i.filename) for i in z.infolist()}
    book = files["xl/workbook.xml"].decode("utf-8")
    targets = dict(re.findall(r'Id="(rId\d+)"[^>]*Target="([^"]+)"', files["xl/_rels/workbook.xml.rels"].decode()))
    targets |= {i: t for t, i in re.findall(r'Target="([^"]+)"[^>]*Id="(rId\d+)"', files["xl/_rels/workbook.xml.rels"].decode())}
    for name, rid in re.findall(r'<sheet name="([^"]+)"[^>]*r:id="(rId\d+)"', book):
        if name in cells:
            part = "xl/" + targets[rid].removeprefix("/xl/")
            files[part] = fill(files[part].decode("utf-8"), cells[name], SCORES if name == "Results" and keep_scores else ()).encode("utf-8")
    book = re.sub(r"<calcPr[^>]*/>", '<calcPr calcId="191029" fullCalcOnLoad="1"/>', book)
    files["xl/workbook.xml"] = book.encode("utf-8")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)


def finish_in_excel(path):
    """Let Excel fit the row heights and store the Summary's figures. Without Excel the file still recalculates when opened."""
    try:
        import win32com.client
    except ImportError:
        return print("pywin32 is not installed: open and save the file once in Excel to store the Summary figures.")
    excel = win32com.client.DispatchEx("Excel.Application")  # its own Excel window, so open workbooks are not touched
    try:
        excel.DisplayAlerts = False
        book = excel.Workbooks.Open(str(path))
        excel.CalculateFull()
        for name, last in (("Test Set", 61), ("Results", 211), ("Runs", 8)):
            book.Worksheets(name).Rows(f"2:{last}").AutoFit()
        book.RemovePersonalInformation = True  # public repository: Excel then leaves names out of the file at every save
        book.Save()
        book.Close()
    finally:
        excel.Quit()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label", default="final", help="results folder name, default: final")
    ap.add_argument("--book", type=Path, default=BOOK)
    ap.add_argument("--scores-from-csv", action="store_true", help="overwrite the scores in the workbook with scores.csv")
    args = ap.parse_args()
    path = run_eval.RESULTS / args.label / "scores.csv"
    scores = {}
    if path.exists():
        with open(path, encoding="utf-8-sig", newline="") as f:
            scores = {(r["run"], r["question_id"]): r for r in csv.DictReader(f)}
    cells = workbook_cells(run_eval.load_test_set(), args.label, scores)
    write(args.book, cells, keep_scores=not args.scores_from_csv)
    finish_in_excel(args.book.resolve())
    print(f"{args.book.name}: {len(cells['Test Set']) // 6} questions, "
          f"{sum(k.startswith('E') for k in cells['Results'])} answers, {len(scores)} scored answers.")


if __name__ == "__main__":
    main()
