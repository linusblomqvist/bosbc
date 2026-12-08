"""Extract species accounts from the Birds of Santa Barbara County PDF into a CSV.

Usage:
    python3 extract_accounts.py "data/BOSBC all files CURRENT Aug2026.pdf" data/bosbc_accounts_2026.csv

Requires poppler's pdftohtml (brew install poppler). Python standard library only.

How it works: pdftohtml -xml gives every text run with its position and font.
Within Chapter 6 (up to REFERENCES):
  - a species heading is a bold line "Name (Scientific name)" at the left margin;
  - the italic lines right after the heading are the status summary;
  - an indented line starts a new paragraph;
  - runs in the small table font are rebuilt as an HTML table;
  - page numbers and family headings (e.g. "DUCKS, GEESE, SWANS (ANATIDAE)") are dropped.
Output columns: species, scientific_name, account (simple HTML: <p>, <i>, <b>, <sup>, <table>).
"""

import csv
import html
import re
import subprocess
import sys
import tempfile
from pathlib import Path

LEFT_MARGIN = 108      # x of normal (non-indented) lines
INDENT_MIN = 120       # a line starting right of this begins a new paragraph
TABLE_FONT_SIZE = 15   # font size used for the small inline tables
SUP_FONT_SIZE = 12     # superscripts (e.g. the "nd" in "2nd")

TEXT_RE = re.compile(
    r'<text top="(\d+)" left="(\d+)" width="(\d+)" height="(\d+)" font="(\d+)">(.*?)</text>')
FONT_RE = re.compile(r'<fontspec id="(\d+)" size="(\d+)" family="([^"]*)"')
PAGE_RE = re.compile(r'<page number="(\d+)"')
HEADING_RE = re.compile(r'^\[?\s*(.+?)\s*\(\s*([A-Z][a-z]+(?: [a-z\-]+){1,2})\s*\)?\s*\]?$')
COLUMN_GAP = 25        # px of blank space between runs that marks a table column


def pdf_to_xml(pdf):
    tmp = Path(tempfile.mkdtemp())
    subprocess.run(["pdftohtml", "-xml", "-i", "-q", "-nodrm", str(pdf), str(tmp / "out")],
                   check=True)
    return (tmp / "out.xml").read_text(encoding="utf-8")


def strip_tags(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s))


def read_runs(xml):
    """Return text runs (page, top, left, size, markup) in document order."""
    sizes, runs, page = {}, [], 0
    for line in xml.splitlines():
        if m := FONT_RE.search(line):
            sizes[m.group(1)] = int(m.group(2))
        if m := PAGE_RE.search(line):
            page = int(m.group(1))
        if m := TEXT_RE.search(line):
            top, left, width, _h, font, inner = m.groups()
            inner = re.sub(r"</?a[^>]*>", "", inner)   # drop link wrappers
            runs.append(dict(page=page, top=int(top), left=int(left), right=int(left) + int(width),
                             size=sizes.get(font, 18), inner=inner))
    return runs


def group_lines(runs):
    """Group runs into visual lines (same page, tops within 3 px)."""
    lines = []
    for r in runs:
        if lines and lines[-1]["page"] == r["page"] and abs(lines[-1]["top"] - r["top"]) <= 3:
            lines[-1]["runs"].append(r)
        else:
            lines.append(dict(page=r["page"], top=r["top"], runs=[r]))
    for ln in lines:
        ln["runs"].sort(key=lambda r: r["left"])
        ln["left"] = ln["runs"][0]["left"]
        ln["text"] = "".join(strip_tags(r["inner"]) for r in ln["runs"]).strip()
        words = [r for r in ln["runs"] if strip_tags(r["inner"]).strip()]
        small_font = bool(words) and all(r["size"] == TABLE_FONT_SIZE for r in words)
        gaps = any(b["left"] - a["right"] > COLUMN_GAP for a, b in zip(words, words[1:]))
        ln["is_table"] = small_font or gaps
    return lines


def run_markup(r):
    s = r["inner"]
    if r["size"] == SUP_FONT_SIZE and strip_tags(s).strip():
        s = f"<sup>{s}</sup>"
    return s


def line_markup(ln):
    return "".join(run_markup(r) for r in ln["runs"])


def italic_fraction(ln):
    total = len(ln["text"].replace(" ", ""))
    ital = sum(len(strip_tags(r["inner"]).replace(" ", ""))
               for r in ln["runs"] if "<i>" in r["inner"])
    return ital / total if total else 0


def join_lines(markups):
    """Join wrapped lines into one paragraph string."""
    out = ""
    for m in markups:
        m = m.strip()
        if not out:
            out = m
        elif re.search(r"[-–/](</[ib]>)*$", out):   # real hyphen / en dash at line end: no space
            out += m
        else:
            out += " " + m
    return tidy(out)


def tidy(s):
    s = re.sub(r"<(i|b|sup)>(\s*)</\1>", r"\2", s)        # empty tags
    for _ in range(3):
        s = re.sub(r"</(i|b)>(\s*)<\1>", r"\2", s)        # merge adjacent same tags
    s = re.sub(r"<b>(\s*)</b>", r"\1", s)
    s = re.sub(r"[  ]{2,}", " ", s)
    s = s.replace("&#160;", " ")
    return s.strip()


def table_html(lines):
    """Rebuild a table: columns come from the fullest rows; each run goes to the nearest
    column by x-centre; consecutive partial rows (e.g. a header stacked over several
    lines) are merged into one row."""
    rows = [[r for r in ln["runs"] if strip_tags(r["inner"]).strip()] for ln in lines]
    rows = [r for r in rows if r]
    width = max(len(r) for r in rows)
    full = [r for r in rows if len(r) == width]
    centres = [sorted((r[k]["left"] + r[k]["right"]) / 2 for r in full)[len(full) // 2]
               for k in range(width)]

    def place(row):
        cells = [""] * width
        for r in row:
            c = (r["left"] + r["right"]) / 2
            k = min(range(width), key=lambda k: abs(centres[k] - c))
            cells[k] = (cells[k] + " " + html.escape(strip_tags(r["inner"]).strip())).strip()
        return cells

    # Header: the partial rows before the first full row. A header stacked over several
    # lines is merged into one row; if its runs fall into exactly `width` left-aligned
    # stacks, stack k is column k.
    n_head = next(i for i, r in enumerate(rows) if len(r) == width)
    merged = []
    if n_head:
        head = sorted((r for row in rows[:n_head] for r in row), key=lambda r: (r["left"], r["top"]))
        stacks = []
        for r in head:
            if stacks and abs(stacks[-1][0]["left"] - r["left"]) <= 3:
                stacks[-1].append(r)
            else:
                stacks.append([r])
        if len(stacks) == width:
            merged.append([" ".join(html.escape(strip_tags(r["inner"]).strip())
                                    for r in sorted(st, key=lambda r: r["top"])) for st in stacks])
        else:
            merged.append(place(head))
    merged += [place(row) for row in rows[n_head:]]

    out = ["<table style='margin:0.5em auto;border-collapse:collapse'>"]
    for i, cells in enumerate(merged):
        tag = "th" if i == 0 and n_head else "td"
        out.append("<tr>" + "".join(
            f"<{tag} style='padding:2px 10px;text-align:{'left' if k == 0 else 'center'}'>{c}</{tag}>"
            for k, c in enumerate(cells)) + "</tr>")
    out.append("</table>")
    return "".join(out)


def is_heading(ln):
    words = [r["inner"] for r in ln["runs"] if re.search(r"[A-Za-z]", strip_tags(r["inner"]))]
    if abs(ln["left"] - LEFT_MARGIN) > 3 or not all("<b>" in w for w in words):
        return None
    m = HEADING_RE.match(ln["text"])
    return (clean_name(m.group(1)), m.group(2).strip()) if m else None


def is_subheading(ln):
    """A bold line at the margin that is not a species heading (e.g. 'Dowitcher sp.')."""
    words = [r["inner"] for r in ln["runs"] if re.search(r"[A-Za-z]", strip_tags(r["inner"]))]
    return (abs(ln["left"] - LEFT_MARGIN) <= 3 and bool(words)
            and all("<b>" in w for w in words) and len(ln["text"]) < 90)


def clean_name(name):
    """Book headings carry old names in brackets: '(Northern) Yellow Warbler',
    'Short-billed (Mew) Gull', 'Thick-billed [McCown’s] Longspur'. Keep the current name."""
    name = name.strip().lstrip("[").strip()
    name = re.sub(r"^\((\w+)\)\s*", r"\1 ", name)        # leading optional word is part of name
    name = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", name)   # drop former names
    return re.sub(r"\s+", " ", name)


def is_family_heading(ln):
    return bool(re.fullmatch(r"[A-Z0-9 ,.'’&\-]+\([A-Z]+IDAE\)", ln["text"]))


def extract(xml):
    lines = group_lines(read_runs(xml))
    start = next(i for i, ln in enumerate(lines) if ln["text"].startswith("Chapter 6"))
    end = next(i for i, ln in enumerate(lines) if i > start and ln["text"] == "REFERENCES")
    lines = [ln for ln in lines[start + 1:end]
             if not (ln["top"] < 90 and ln["text"].isdigit())       # page numbers
             and not is_family_heading(ln) and ln["text"]]

    accounts, cur = [], None
    for ln in lines:
        if h := is_heading(ln):
            cur = dict(species=h[0], scientific_name=h[1], lines=[])
            accounts.append(cur)
        elif cur is not None:
            cur["lines"].append(ln)

    for acc in accounts:
        blocks, para, table, status_done = [], [], [], False

        def flush_para():
            nonlocal para
            if para:
                blocks.append(("p", join_lines(para)))
                para = []

        def flush_table():
            nonlocal table
            if table:
                blocks.append(("table", table_html(table)))
                table = []

        lns = acc["lines"]
        # Status summary: leading italic lines before the first indented line.
        n_status = 0
        while (n_status < len(lns) and lns[n_status]["left"] < INDENT_MIN
               and not lns[n_status]["is_table"] and italic_fraction(lns[n_status]) > 0.6):
            n_status += 1
        if n_status:
            status = join_lines(line_markup(l) for l in lns[:n_status])
            status = re.sub(r"</?i>", "", status)
            blocks.append(("p", f"<i>{tidy(status)}</i>"))
        bullet_left = None   # x of the text in the current bullet item, if in one
        for ln in lns[n_status:]:
            if ln["is_table"]:
                flush_para()
                table.append(ln)
                continue
            flush_table()
            if is_subheading(ln):
                # e.g. "Rufous/Allen’s Hummingbirds", "Dowitcher sp." inside an account
                flush_para()
                blocks.append(("p", f"<b>{html.escape(ln['text'])}</b>"))
                bullet_left = None
                continue
            if ln["text"][:1] in "·•":
                # Bullet item: "· text", wrapped lines hang at the text's x.
                flush_para()
                bullet_left = ln["runs"][1]["left"] if len(ln["runs"]) > 1 else None
                para.append("• " + "".join(run_markup(r) for r in ln["runs"][1:]))
                continue
            if bullet_left is not None and abs(ln["left"] - bullet_left) <= 4:
                para.append(line_markup(ln))
                continue
            bullet_left = None
            if ln["left"] >= INDENT_MIN:
                flush_para()
            para.append(line_markup(ln))
        flush_para()
        flush_table()
        # Hypothetical species are wrapped in [ ... ]: drop the closing bracket.
        if blocks and blocks[-1][0] == "p":
            blocks[-1] = ("p", re.sub(r"\]\s*$", "", blocks[-1][1]))
        acc["account"] = "\n\n".join(b if t == "table" else f"<p>{b}</p>" for t, b in blocks)
    return accounts


def main():
    pdf, out = sys.argv[1], sys.argv[2]
    accounts = extract(pdf_to_xml(pdf))
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["species", "scientific_name", "account"])
        for a in accounts:
            w.writerow([a["species"], a["scientific_name"], a["account"]])
    print(f"Wrote {len(accounts)} accounts to {out}")


if __name__ == "__main__":
    main()
