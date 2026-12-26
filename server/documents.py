"""Create searchable page records and local preview images from course documents."""

import os
import re
import shutil
import subprocess
import tempfile
import threading
import unicodedata
import zipfile
from pathlib import Path

import pymupdf as pdf
from docx import Document
from docx.table import Table
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

ROOT = Path(__file__).resolve().parents[1]
FORMATS = {".pdf", ".ppt", ".pptx", ".doc", ".docx", ".md", ".txt"}
MAX_PAGES = 2000
MAX_TEXT = 6_000_000
MAX_BYTES = 80 * 1024**2
pdf_lock = threading.Lock()


class DocumentError(Exception):
    pass


def office_bin():
    candidates = [
        os.getenv("SOFFICE"),
        ROOT / ".runtime/libreoffice/program/soffice.exe",
        shutil.which("soffice"),
        shutil.which("libreoffice"),
        Path(os.getenv("PROGRAMFILES", r"C:\Program Files"))
        / "LibreOffice/program/soffice.exe",
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    ]
    return next((str(p) for p in candidates if p and Path(p).is_file()), None)


def office_pdf(path, binary):
    # Isolate conversions from an open desktop application and its user profile.
    # LibreOffice creates deep extension trees. Avoid nesting these under course IDs
    # in Windows projects where a single path may otherwise exceed MAX_PATH.
    with tempfile.TemporaryDirectory(prefix="kn-") as tmp:
        profile = Path(tmp).resolve()
        user = profile / "user"
        user.mkdir()
        (user / "registrymodifications.xcu").write_text(
            '<oor:items xmlns:oor="http://openoffice.org/2001/registry">'
            '<item oor:path="/org.openoffice.Office.Common/Security/Scripting">'
            '<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>'
            "</item></oor:items>",
            encoding="utf8",
        )
        export = (
            "impress_pdf_Export"
            if path.suffix.startswith(".ppt")
            else "writer_pdf_Export"
        )
        options = '{"ExportHiddenSlides":{"type":"boolean","value":"true"}}'
        try:
            subprocess.run(
                [
                    binary,
                    "-env:UserInstallation=" + profile.as_uri(),
                    "--headless",
                    "--nologo",
                    "--nodefault",
                    "--norestore",
                    "--convert-to",
                    "pdf:" + export + ":" + options,
                    "--outdir",
                    str(path.parent),
                    str(path),
                ],
                capture_output=True,
                check=True,
                timeout=90,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise DocumentError(
                "Office 文件转换失败，请检查文件或另存为 PDF。"
            ) from exc
    dest = path.with_suffix(".pdf")
    if not dest.exists():
        raise DocumentError("无法预览此 Office 文件，请检查是否加密或另存为 PDF。")
    return dest


def split_text(text):
    for block in text.split("\f"):
        while len(block) > 1200:
            pos = max(block.rfind("\n", 500, 1200), block.rfind("。", 500, 1200))
            pos = pos + 1 if pos >= 0 else 1200
            yield block[:pos].strip()
            block = block[pos:]
        if block.strip():
            yield block.strip()


def shape_lines(shapes):
    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from shape_lines(shape.shapes)
        elif shape.has_text_frame:
            yield shape.text
        elif shape.has_table:
            for row in shape.table.rows:
                yield "  ".join(cell.text for cell in row.cells)


def plain_sections(path):
    if path.suffix == ".pptx":
        for slide in Presentation(path).slides:
            yield "\n".join(shape_lines(slide.shapes))
    elif path.suffix == ".docx":
        lines = []
        for part in Document(path).iter_inner_content():
            if isinstance(part, Table):
                for row in part.rows:
                    lines.append("  ".join(cell.text for cell in row.cells))
            else:
                lines.append(part.text)
        yield from split_text("\n".join(lines))
    else:
        raw = path.read_bytes()
        try:
            content = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            content = raw.decode("gb18030")
        yield from split_text(content)


def visual_lines(page):
    # Office can emit different font runs on one baseline in arbitrary stream order.
    by_line = {}
    raw = page.get_text(
        "rawdict", flags=pdf.TEXTFLAGS_RAWDICT & ~pdf.TEXT_PRESERVE_IMAGES
    )
    for block in raw["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                key = round(span["origin"][1])
                by_line.setdefault(key, []).extend(span["chars"])
    for key in sorted(by_line):
        yield sorted(by_line[key], key=lambda c: c["origin"][0])


def extract(source):
    path = Path(source)
    suffix = path.suffix
    kind = "slide" if suffix.startswith(".ppt") else "page"
    if suffix in (".docx", ".pptx"):
        with zipfile.ZipFile(path) as archive:
            if sum(x.file_size for x in archive.infolist()) > 400 * 1024**2:
                raise DocumentError("解压后文件过大，请拆分后上传。")
    if suffix in {".ppt", ".doc", ".pptx", ".docx"}:
        if binary := office_bin():
            path = office_pdf(path, binary)
        elif suffix in {".ppt", ".doc"}:
            raise DocumentError(
                "旧版 Office 格式需要 LibreOffice，请安装后重试或另存为 PDF。"
            )
    pages = []
    if path.suffix == ".pdf":
        # Opening the uploaded bytes avoids leaving a locked file on a parse error.
        with pdf_lock, pdf.open(stream=path.read_bytes(), filetype="pdf") as doc:
            if doc.needs_pass or not doc.is_pdf:
                raise DocumentError("PDF 已加密或格式不正确，请使用可直接阅读的 PDF。")
            if len(doc) > MAX_PAGES:
                raise DocumentError(f"文件超过 {MAX_PAGES} 页，请拆分后再添加。")
            for page in doc:
                if suffix != ".pdf" or "LibreOffice" in (
                    doc.metadata.get("producer") or ""
                ):
                    text = "\n".join(
                        "".join(c["c"] for c in line) for line in visual_lines(page)
                    )
                elif page.rect.width > page.rect.height:
                    # Slides often place bullets in separate boxes. The authored order
                    # keeps them in front of their paragraphs.
                    text = page.get_text("text", sort=False)
                else:
                    text = page.get_text("text", sort=True)
                text = re.sub(r"[ \t]+", " ", text).strip().replace("\x00", "")
                if not 0.02 < page.rect.width / max(1, page.rect.height) < 50:
                    raise DocumentError("页面尺寸异常，请重新导出 PDF。")
                pages.append((text, page.rect.width, page.rect.height))
        mode = "pdf"
    else:
        mode = "text"
        if kind != "slide":
            kind = "section"
        pages = [(t, 0, 0) for t in plain_sections(path)]
    if not pages or len(pages) > MAX_PAGES or sum(len(p[0]) for p in pages) > MAX_TEXT:
        raise DocumentError("文档为空或内容过长，请检查文件并拆分后重试。")
    return kind, mode, pages


def match_rects(page, query):
    """Map a whitespace-normalized match back to one or more original lines."""

    def norm(s):
        return "".join(unicodedata.normalize("NFKC", s).casefold().split())

    needle = norm(query)
    if not needle:
        return
    chars, coords = [], []
    for i, line in enumerate(visual_lines(page)):
        for char in line:
            for letter in norm(char["c"]):
                chars.append(letter)
                coords.append((i, char["bbox"]))
    text = "".join(chars)
    start = 0
    for _ in range(100):
        start = text.find(needle, start)
        if start == -1:
            break
        grouped = {}
        for row, bbox in coords[start : start + len(needle)]:
            grouped.setdefault(row, pdf.Rect()).include_rect(bbox)
        yield from grouped.values()
        start += len(needle)


def render(path, number, query, width):
    with pdf_lock, pdf.open(path) as doc:
        page = doc[number - 1]
        if query:
            for rect in match_rects(page, query):
                page.draw_rect(rect, color=None, fill=(1, 0.83, 0.1), fill_opacity=0.39)
        scale = min(width / page.rect.width, 3200 / page.rect.height, 6)
        return page.get_pixmap(matrix=pdf.Matrix(scale, scale), alpha=False).tobytes(
            "png"
        )
