"""번호 인용 방식(Vancouver, IEEE): 검색과 판별."""
import re
from pathlib import Path

from openpyxl import Workbook

from .config import RULES
from .readers import extract_document
from .report import write_sheet
from .reftypes import process_types
from .search import normalize_heading

ENTRY_START = re.compile(r"^\s*(?:\[(\d{1,3})\]|(\d{1,3})[.)])\s+")


# ----- 검색 -----
def expand(body_text):
    """'1,3-5' -> [1, 3, 4, 5]"""
    numbers = []
    for part in re.split(r"[,;]", body_text):
        ends = [int(x) for x in re.findall(r"\d+", part)]
        if len(ends) == 2 and 0 < ends[1] - ends[0] < 100:
            numbers.extend(range(ends[0], ends[1] + 1))
        else:
            numbers.extend(ends)
    return [n for n in numbers if n > 0]


def find_citations(body):
    rows = []
    for item in body:
        text = re.sub(r"\[(\d+)\]\s*[-–—]\s*\[(\d+)\]", r"[\1-\2]", item["text"])
        for m in re.finditer(RULES["numeric_citation_pattern"], text):
            for number in expand(m.group(1)):
                rows.append({"본문 문단": item["paragraph"], "본문 인용 원문": m.group(0),
                             "번호": number, "본문 문장": text[:500]})
    return rows


def split_sections(paragraphs):
    headings = {h.lower() for h in RULES["reference_headings"]}
    found = [i for i, p in enumerate(paragraphs) if normalize_heading(p["text"]).lower() in headings]
    if not found:
        raise ValueError("참고문헌 시작 제목을 찾지 못했습니다.")
    start, end = found[-1], len(paragraphs)
    for i in range(start + 1, len(paragraphs)):
        if normalize_heading(paragraphs[i]["text"]) in RULES["stop_headings"]:
            end = i
            break
    return paragraphs[:start] + paragraphs[end:], paragraphs[start + 1:end]


def find_references(paragraphs, is_pdf):
    """(참고문헌 목록, 안내문). 번호가 글자로 없으면 문단 순서를 번호로 봅니다."""
    if not any(ENTRY_START.match(p["text"]) for p in paragraphs):
        if is_pdf:
            raise ValueError("PDF 참고문헌에서 번호([1] 또는 1.)를 찾지 못했습니다.")
        rows = [{"번호": i, "참고문헌 원문": p["text"]} for i, p in enumerate(paragraphs, 1)]
        return rows, "참고문헌에 번호 글자가 없어(자동 번호 등) 문단 순서를 번호로 사용했습니다."
    rows = []
    for p in paragraphs:
        m = ENTRY_START.match(p["text"])
        if m:
            rows.append({"번호": int(m.group(1) or m.group(2)), "참고문헌 원문": p["text"][m.end():]})
        elif rows:
            rows[-1]["참고문헌 원문"] += " " + p["text"]
    return rows, ""


# ----- 판별 -----
def judge(citations, references):
    listed = [r["번호"] for r in references]
    cited, issues = [], []
    for c in citations:
        number = c["번호"]
        c["대조 결과"] = "일치" if number in listed else "참고문헌 누락 의심"
        if number not in cited:
            expected = max(cited, default=0) + 1
            if number != expected:
                issues.append({"구분": "인용 순서", "번호": number,
                               "내용": f"문단 {c['본문 문단']}: {number}번이 처음 나왔지만 {expected}번 차례입니다"})
            cited.append(number)
    for position, number in enumerate(listed, 1):
        if number != position:
            issues.append({"구분": "목록 번호", "번호": number, "내용": f"{position}번째 항목의 번호 확인"})
    for r in references:
        r["대조 결과"] = "본문 인용 확인" if r["번호"] in cited else "본문 미인용 의심"
        notes = [rule["message"] for rule in RULES["reference_checks"]
                 if rule.get("field") != "author"
                 and not (rule.get("unless") and re.search(rule["unless"], r["참고문헌 원문"], re.I))
                 and re.search(rule["pattern"], r["참고문헌 원문"], re.I)]
        r["서식 점검"] = "; ".join(notes) if RULES["check_reference_format"] else ""
    return issues


# ----- 실행 -----
def run_numeric_check(input_path, output_path, reference_path=None, types_path=None):
    input_path, output_path = Path(input_path), Path(output_path)
    paragraphs = extract_document(input_path)
    if reference_path:
        reference_path = Path(reference_path)
        ref_paragraphs = [p for p in extract_document(reference_path)
                          if normalize_heading(p["text"]) not in RULES["reference_headings"]]
        try:
            body, _ = split_sections(paragraphs)
        except ValueError:
            body = paragraphs
    else:
        body, ref_paragraphs = split_sections(paragraphs)
    citations = find_citations(body)
    references, note = find_references(ref_paragraphs, (reference_path or input_path).suffix.lower() == ".pdf")
    issues = judge(citations, references)
    missing = sorted({c["번호"] for c in citations if c["대조 결과"] != "일치"})
    uncited = [r["번호"] for r in references if r["대조 결과"] != "본문 인용 확인"]

    book = Workbook()
    book.active.title = "01_요약"
    write_sheet(book.active, ["항목", "내용"], [{"항목": k, "내용": v} for k, v in (
        ("분석 파일", str(input_path)), ("양식", RULES["style_name"]),
        ("본문 인용 번호 수", len(citations)), ("참고문헌 수", len(references)),
        ("누락 의심 번호", ", ".join(map(str, missing))), ("미인용 의심 번호", ", ".join(map(str, uncited))),
        ("순서·번호 확인", len(issues)), ("안내", note))])
    write_sheet(book.create_sheet("02_내주"), ["본문 문단", "본문 인용 원문", "번호", "대조 결과", "본문 문장"], citations)
    write_sheet(book.create_sheet("03_참고문헌"), ["번호", "대조 결과", "서식 점검", "참고문헌 원문"], references)
    write_sheet(book.create_sheet("04_순서"), ["구분", "번호", "내용"], issues)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    book.save(output_path)
    result = {"citations": len(citations), "references": len(references), "failed": 0,
              "body_paragraphs": len(body), "output": output_path}
    result.update(process_types(output_path, [(r["번호"], "", r["참고문헌 원문"]) for r in references], types_path))
    return result
