#!/usr/bin/env python3
"""Build the competition files in dist/ (names follow the competition guide).

    python3 scripts/paketle.py

Only files committed to git go into the code archives, so .env, .secrets/,
data/ and esp32/**/secrets.h can never end up in them. Commit first.

Output:
    dist/t2chcore_app_lab.zip            App Lab app (app.yaml, python/, sketch/)
    dist/t2chcore_kod.zip                whole repository
    dist/t2chcore_devre_semasi_*.png     circuit diagrams A-I
    dist/t2chcore_bom.xlsx               bill of materials
    dist/t2chcore_proje_dosyalari.zip    all of the above + dist/medya/*
"""

import re
import shutil
import subprocess
import sys
import unicodedata
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
MEDIA = DIST / "medya"
TEAM = "t2chcore"

APP_LAB_PATHS = ["app.yaml", "README.md", "python", "sketch"]


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True).stdout


def ascii_name(text: str) -> str:
    text = text.lower().replace("ı", "i")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def archive(path: Path, *pathspec: str) -> None:
    data = git("archive", "--format=zip", "--prefix=t2chcore-smart-home/", "HEAD", *pathspec)
    path.write_bytes(data)


# ---------------------------------------------------------------- BOM (.xlsx)

def bom_rows() -> list[list[str]]:
    """Every markdown table in docs/malzeme-listesi.md, with its section heading."""
    rows: list[list[str]] = []
    section = ""
    for line in (ROOT / "docs/malzeme-listesi.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
            continue
        if line.startswith("|") and set(line.replace("|", "").strip()) <= {"-", " ", ":"}:
            continue  # the |---| separator under a table header
        if not line.startswith("|"):
            if rows and rows[-1]:
                rows.append([])
            continue
        cells = [cell.strip().replace("**", "") for cell in line.strip("|").split("|")]
        if cells and cells[0] == "#":
            rows.append([section])
        rows.append(cells)
    while rows and not rows[-1]:
        rows.pop()
    return rows


def column(index: int) -> str:
    name = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        name = chr(65 + rest) + name
    return name


def write_xlsx(path: Path, rows: list[list[str]]) -> None:
    """A minimal one-sheet workbook with inline strings (no extra libraries)."""
    sheet_rows = []
    for r, row in enumerate(rows, start=1):
        cells = "".join(
            f'<c r="{column(c)}{r}" t="inlineStr"><is><t xml:space="preserve">{escape(value)}</t></is></c>'
            for c, value in enumerate(row)
            if value
        )
        sheet_rows.append(f'<row r="{r}">{cells}</row>')

    files = {
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            "</Types>"
        ),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>"
        ),
        "xl/workbook.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Malzeme listesi" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            "</Relationships>"
        ),
        "xl/worksheets/sheet1.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<cols><col min="1" max="1" width="6" customWidth="1"/><col min="2" max="2" width="52" customWidth="1"/>'
            '<col min="3" max="8" width="16" customWidth="1"/></cols>'
            f'<sheetData>{"".join(sheet_rows)}</sheetData></worksheet>'
        ),
    }
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as book:
        for name, content in files.items():
            book.writestr(name, content)


# ---------------------------------------------------------------- main

def main() -> int:
    if git("status", "--porcelain", "--untracked-files=no").strip():
        print("Uyarı: commit edilmemiş değişiklikler var; arşivlere yalnızca son commit girer.", file=sys.stderr)

    DIST.mkdir(exist_ok=True)
    MEDIA.mkdir(exist_ok=True)
    for old in DIST.iterdir():
        if old.is_file():
            old.unlink()

    produced = []

    target = DIST / f"{TEAM}_app_lab.zip"
    archive(target, *APP_LAB_PATHS)
    produced.append(target)

    target = DIST / f"{TEAM}_kod.zip"
    archive(target)
    produced.append(target)

    for png in sorted((ROOT / "docs/semalar").glob("*.png")):
        target = DIST / f"{TEAM}_devre_semasi_{ascii_name(png.stem)}.png"
        shutil.copyfile(png, target)
        produced.append(target)

    target = DIST / f"{TEAM}_bom.xlsx"
    write_xlsx(target, bom_rows())
    produced.append(target)

    media = sorted(path for path in MEDIA.iterdir() if path.is_file())
    for path in media:
        if not re.fullmatch(rf"{TEAM}_[a-z0-9_]+\.[a-z0-9]+", path.name):
            print(f"Uyarı: {path.name} kılavuzdaki adlandırmaya uymuyor ({TEAM}_..., küçük harf, alt tire).", file=sys.stderr)

    bundle = DIST / f"{TEAM}_proje_dosyalari.zip"
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as out:
        for path in produced + media:
            out.write(path, f"{TEAM}_proje_dosyalari/{path.name}")

    for path in produced + [bundle]:
        print(f"{path.relative_to(ROOT)}  ({path.stat().st_size // 1024} KB)")
    if not media:
        print("Not: dist/medya/ boş. Fotoğraf ve videoları ekleyip komutu tekrar çalıştır.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
