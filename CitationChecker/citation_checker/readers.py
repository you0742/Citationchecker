"""문서 읽기: HWPX/DOCX/PDF → 문단."""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def paragraph_text(p) -> str:
    """한 문단 안의 텍스트 노드를 문서 순서대로 결합."""
    parts = []
    for node in p.iter():
        if local_name(node.tag) in {"t", "text"} and node.text:
            parts.append(node.text)
    return "".join(parts).strip()


def extract_hwpx(path: Path) -> list[dict]:
    """HWPX ZIP 내부 section XML에서 문단 텍스트 추출."""
    paragraphs = []
    try:
        with zipfile.ZipFile(path, "r") as zf:
            section_files = [n for n in zf.namelist() if re.search(r"(?:^|/)section\d+\.xml$", n, re.I)]
            if not section_files:
                section_files = [n for n in zf.namelist() if n.lower().endswith(".xml") and "section" in n.lower()]
            if not section_files:
                raise ValueError("HWPX 내부에서 section XML을 찾지 못했습니다.")

            def section_sort_key(name):
                m = re.search(r"section(\d+)", name, re.I)
                return int(m.group(1)) if m else 1000000000

            for section in sorted(section_files, key=section_sort_key):
                root = ET.fromstring(zf.read(section))
                for node in root.iter():
                    if local_name(node.tag) == "p":
                        txt = paragraph_text(node)
                        if txt:
                            paragraphs.append({"section": section, "paragraph": len(paragraphs) + 1, "text": txt})
    except zipfile.BadZipFile:
        raise ValueError("올바른 HWPX 파일이 아닙니다. 파일 형식을 확인하세요.")
    return paragraphs


def extract_docx(path: Path) -> list[dict]:
    """DOCX 본문 문단과 표를 문서 순서대로 추출합니다(표준 라이브러리만 사용)."""
    paragraphs = []
    try:
        with zipfile.ZipFile(path, "r") as zf:
            root = ET.fromstring(zf.read("word/document.xml"))
    except KeyError as exc:
        raise ValueError("DOCX 내부에서 word/document.xml을 찾지 못했습니다.") from exc
    except zipfile.BadZipFile as exc:
        raise ValueError("올바른 DOCX 파일이 아닙니다.") from exc

    body = next((node for node in root.iter() if local_name(node.tag) == "body"), root)
    table_number = 0
    for block in list(body):
        kind = local_name(block.tag)
        if kind == "p":
            text = paragraph_text(block)
            if text:
                paragraphs.append({"section": "DOCX", "paragraph": len(paragraphs) + 1, "text": text})
        elif kind == "tbl":
            table_number += 1
            for row in block.iter():
                if local_name(row.tag) != "tr":
                    continue
                cells = []
                for cell in list(row):
                    if local_name(cell.tag) != "tc":
                        continue
                    cell_text = " ".join(
                        paragraph_text(p) for p in cell.iter() if local_name(p.tag) == "p"
                    ).strip()
                    cells.append(cell_text.replace("|", "\\|").replace("\n", " "))
                if cells:
                    paragraphs.append({"section": f"DOCX/table{table_number}",
                                       "paragraph": len(paragraphs) + 1,
                                       "text": "| " + " | ".join(cells) + " |"})
    return paragraphs


def extract_pdf_lines(path: Path) -> list[dict]:
    """PDF text layer extraction. Each non-empty text line remains a paragraph."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ValueError(
            "PDF 읽기에는 pypdf 패키지가 필요합니다. PowerShell에서 'python -m pip install pypdf'를 실행하세요."
        ) from exc
    try:
        reader = PdfReader(str(path))
        paragraphs = []
        for page_number, page in enumerate(reader.pages, 1):
            page_text = page.extract_text() or ""
            for line in page_text.splitlines():
                text = re.sub(r"\s+", " ", line).strip()
                if not text or re.fullmatch(r"[-–—]?\s*\d+\s*[-–—]?", text):
                    continue
                paragraphs.append({"section": f"PDF/page{page_number}",
                                   "paragraph": len(paragraphs) + 1,
                                   "text": text})
    except Exception as exc:
        raise ValueError(f"PDF 텍스트를 읽지 못했습니다: {exc}") from exc
    if not paragraphs:
        raise ValueError("PDF에서 텍스트를 추출하지 못했습니다. 스캔 이미지 PDF라면 OCR 처리가 필요합니다.")
    return paragraphs


def join_split_parentheses(items):
    """PDF 줄바꿈으로 끊긴 괄호형·서술형 내주를 이어 붙인다."""
    paren = lambda t: t.count("(") - t.count(")")
    suffix = re.compile(
        r"(?:[A-ZÀ-ÖØ-Þ][\w'’\-]+\s+et\s+al\.?|"
        r"[A-ZÀ-ÖØ-Þ][\w'’\-]+\s*(?:&|and)\s*[A-ZÀ-ÖØ-Þ][\w'’\-]+)\.?\s*$", re.I)
    year_first = re.compile(r"^\s*\((?:(?:18|19|20)\d{2}[a-z]?|n\.d\.)\)", re.I)
    result, i = [], 0
    while i < len(items):
        current = dict(items[i])
        text = current.get("text", "")
        j = i + 1
        while j < len(items) and j <= i + 12 and items[j].get("section") == current.get("section"):
            nxt = items[j].get("text", "")
            if paren(text) > 0 or (suffix.search(text) and year_first.match(nxt)):
                text = text.rstrip() + " " + nxt.lstrip()
                j += 1
            else:
                break
        current["text"] = text
        result.append(current)
        i = j
    return result


def extract_pdf(path: Path) -> list[dict]:
    return join_split_parentheses(extract_pdf_lines(path))


def extract_document(path: Path) -> list[dict]:
    extractors = {".hwpx": extract_hwpx, ".docx": extract_docx, ".pdf": extract_pdf}
    extension = Path(path).suffix.lower()
    if extension not in extractors:
        raise ValueError("지원 형식은 .hwpx, .docx, .pdf입니다.")
    return extractors[extension](Path(path))


def paragraphs_to_markdown(paragraphs: list[dict], source_type: str = "HWPX") -> str:
    """추출 문단의 순서와 원본 문단 번호를 보존하는 Markdown 생성."""
    lines = [f"<!-- {source_type} Citation Checker extraction -->", ""]
    for item in paragraphs:
        lines.append(f"<!-- paragraph:{item['paragraph']} section:{item['section']} -->")
        text = item["text"].replace("\r", " ").replace("\n", " ").strip()
        lines.extend([text, ""])
    return "\n".join(lines).rstrip() + "\n"


def read_markdown(path: Path) -> list[dict]:
    """자체 생성 Markdown을 원래 문단 단위로 복원. 수동 Markdown도 빈 줄 단위로 읽음."""
    content = path.read_text(encoding="utf-8-sig")
    paragraphs = []
    current_id = None
    current_section = "Markdown"
    for line in content.splitlines():
        marker = re.match(r"\s*<!--\s*paragraph:(\d+)\s+section:(.*?)\s*-->\s*$", line)
        if marker:
            current_id = int(marker.group(1))
            current_section = marker.group(2)
            continue
        if not line.strip() or line.lstrip().startswith("<!--"):
            continue
        text = line.strip()
        if text.startswith("|") and re.fullmatch(r"\|?\s*:?-{2,}.*", text):
            continue
        paragraphs.append({"section": current_section, "paragraph": current_id or len(paragraphs) + 1,
                           "text": text})
    return paragraphs
