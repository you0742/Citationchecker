"""참고문헌 문헌 유형: 추정, Excel 내보내기·불러오기, 유형별 점검."""
from __future__ import annotations

import re
import time
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from .config import RULES
from .report import write_sheet
from .search import YEAR_TOKEN_RE

TYPES = ("학술지 논문", "단행본", "책 속 장", "학위논문", "보고서", "웹자료", "학회발표", "기타")
CONFIDENT = 0.7  # 이 값 이상이면 선택 칸을 미리 채운다

CITIES = (r"서울|부산|대구|대전|광주|인천|울산|세종|수원|성남|창원|청주|전주|제주|"
          r"New York|London|Boston|Oxford|Cambridge|Berlin|Chicago|Tokyo|Paris")
VOL_PAGES = re.compile(r",\s*\d+\s*(?:\(\s*[\w\-]+\s*\))?\s*,\s*(?:[A-Za-z]?\d+\s*[-–—]\s*[A-Za-z]?\d+|[A-Za-z]?\d{4,})")
VOL_COLON = re.compile(r"\b\d+\s*(?:\(\s*[\w\-]+\s*\))?\s*[:：]\s*[A-Za-z]?\d+\s*[-–—]\s*[A-Za-z]?\d+")
VOL_ISSUE = re.compile(r",\s*\d+\s*\(\s*[\w\-]+\s*\)")


def classify(text: str):
    """(추정 유형, 확신도 0~1, 판단 근거). 문장 속 단서로 추정합니다."""
    m = YEAR_TOKEN_RE.search(text)
    rest = text[m.end():] if m else text
    has_url = bool(re.search(r"https?://", rest))
    doi_only = has_url and not re.search(r"https?://(?!(?:dx\.)?doi\.org)", rest)
    cues = []  # (유형, 점수, 근거, 우선순위)
    if re.search(r"\bIn\s+.{3,200}?\(\s*(?:Eds?|eds?|편)\.?\s*\)|\(\s*(?:[가-힣 ]{2,8})?편\s*\)", rest):
        cues.append(("책 속 장", 0.9, "In … (Ed.) 편집자 표기", 0))
    elif re.search(r"\(\s*pp?\.\s*\d+\s*[-–—]\s*\d+\s*\)", rest):
        cues.append(("책 속 장", 0.75, "(pp. 쪽 범위) 표기", 5))
    if re.search(r"(?i)(doctoral|ph\.?d\.?|master'?s?)\s+(dissertation|thesis)|학위\s*논문|박사\s*학위|석사\s*학위", rest):
        cues.append(("학위논문", 0.95, "학위논문 표기", 1))
    if VOL_PAGES.search(rest):
        cues.append(("학술지 논문", 0.9, "권(호)·쪽 형식", 2))
    elif VOL_COLON.search(rest):
        cues.append(("학술지 논문", 0.8, "권: 쪽 형식", 2))
    elif VOL_ISSUE.search(rest) or (doi_only and not re.search(r"(?i)\b(press|publisher|book)", rest)):
        cues.append(("학술지 논문", 0.6, "권(호) 또는 DOI만 있음", 6))
    if re.search(r"(?i)\bproceedings\b|\bconference\b|\bsymposium\b|\bworkshop\b|학술\s*대회|학술\s*발표|심포지엄|워크숍|춘계|추계", rest):
        cues.append(("학회발표", 0.85, "학술대회 표기", 3))
    if re.search(r"(?i)\breport\b|technical\s+paper|working\s+paper|white\s+paper|보고서|연구\s*용역|백서|최종\s*보고|기본\s*계획|종합\s*계획", rest):
        cues.append(("보고서", 0.7, "보고서 표기", 4))
    if has_url and not doi_only:
        cues.append(("웹자료", 0.8, "URL만 있고 권·쪽 없음", 4))
    if re.search(r"\(\s*\d+(?:st|nd|rd|th)\s+ed\.?\s*\)|\d+\s*판\b", rest):
        cues.append(("단행본", 0.8, "판(edition) 표기", 4))
    elif (re.search(r"(?i)\b(?:press|publishers?|publishing|books|springer|wiley|elsevier|routledge|academic|sage|blackwell|mcgraw|crc)\b", rest)
          or re.search(r"(?:출판|서적|북스)\S*\s*\.?\s*$", rest)
          or re.search(rf"(?:{CITIES})\s*[:：]\s*[가-힣A-Za-z]+[^.]*\.?\s*$", rest)):
        cues.append(("단행본", 0.7, "출판사 단서", 4))
    if not cues:
        return "기타", 0.3, "단서를 찾지 못함"
    cues.sort(key=lambda c: (c[3], -c[1]))
    best = cues[0]
    # 책 속 장·학위논문·학회발표는 출판사/기관 단서가 함께 있는 것이 자연스러우므로 충돌로 보지 않는다
    natural = {"단행본", "보고서"} if best[0] in ("책 속 장", "학위논문", "학회발표") else set()
    others = {c[0] for c in cues if c[0] != best[0] and c[1] >= CONFIDENT and c[0] not in natural}
    confidence = min(best[1], 0.55) if others else best[1]
    reason = best[2] + (f" (다른 단서: {', '.join(sorted(others))})" if others else "")
    return best[0], confidence, reason


def type_key(text: str) -> str:
    return re.sub(r"[\W_]", "", text.lower())


# ----- 내보내기 / 불러오기 -----
HEADERS = ["번호", "시작 문단", "참고문헌 원문", "추정 유형", "확신도", "판단 근거", "유형(선택)"]


def export_types(path: Path, rows):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "참고문헌 유형"
    sheet.append(HEADERS)
    yellow = PatternFill("solid", fgColor="FFF2CC")
    for row in rows:
        sheet.append([row["번호"], row["문단"], row["원문"], row["추정"], round(row["확신"], 2), row["근거"], row["선택"]])
        if not row["선택"]:
            for column in (4, 5, 7):
                sheet.cell(sheet.max_row, column).fill = yellow
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="24476B")
    for letter, width in zip("ABCDEFG", (8, 9, 90, 14, 9, 36, 16)):
        sheet.column_dimensions[letter].width = width
    for line in sheet.iter_rows(min_row=2):
        for cell in line:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    if rows:
        validation = DataValidation(type="list", formula1='"' + ",".join(TYPES) + '"', allow_blank=True)
        sheet.add_data_validation(validation)
        validation.add(f"G2:G{len(rows) + 1}")
    guide = book.create_sheet("사용법")
    for line in ("1. 노란색 칸은 확신이 낮아 비워 둔 곳입니다. 'G열(유형(선택))'의 목록에서 직접 고르세요.",
                 "2. 미리 채워진 칸도 틀렸으면 고치세요. 이 칸의 값이 점검에 쓰입니다.",
                 "3. 저장한 뒤 이 파일을 점검 프로그램의 '유형 파일'로 넣으면 유형별 점검 결과가 17_유형별 점검 시트에 나옵니다.",
                 "4. 논문을 고쳐 다시 돌려도, 같은 참고문헌 원문은 여기서 고른 유형이 그대로 쓰입니다.",
                 "유형: " + ", ".join(TYPES)):
        guide.append([line])
    guide.column_dimensions["A"].width = 120
    book.save(path)


def read_types(path) -> dict:
    """{참고문헌 원문 키: 직접 고른 유형}"""
    sheet = openpyxl.load_workbook(path, read_only=True)["참고문헌 유형"]
    lines = list(sheet.values)
    head = {name: i for i, name in enumerate(lines[0])}
    for needed in ("참고문헌 원문", "유형(선택)"):
        if needed not in head:
            raise ValueError(f"유형 파일에 '{needed}' 열이 없습니다. 프로그램이 만든 유형 파일을 쓰세요.")
    chosen = {}
    for line in lines[1:]:
        value = str(line[head["유형(선택)"]] or "").strip()
        if value:
            if value not in TYPES:
                raise ValueError(f"알 수 없는 유형 '{value}': {', '.join(TYPES)} 중에서 고르세요.")
            chosen[type_key(str(line[head["참고문헌 원문"]] or ""))] = value
    return chosen


# ----- 유형별 점검 -----
def check_types(rows):
    unknown = [t for t in RULES["type_checks"] if t not in TYPES]
    if unknown:
        raise ValueError(f"type_checks 에 알 수 없는 유형이 있습니다: {', '.join(unknown)}")
    issues = []
    for row in rows:
        kind = row["선택"] or row["추정"]
        for rule in RULES["type_checks"].get(kind, []):
            if "require" in rule:
                failed = not re.search(rule["require"], row["원문"], re.I)
            else:
                failed = bool(re.search(rule["forbid"], row["원문"], re.I))
            if failed:
                issues.append({"참고문헌 번호": row["번호"], "유형": kind,
                               "확정": "직접 선택" if row["선택"] else "추정(미확인)",
                               "수준": rule.get("level", "확인"), "점검 내용": rule["message"],
                               "참고문헌 원문": row["원문"]})
    return issues


def process_types(output_path, items, types_path=None):
    """items: [(번호, 시작 문단, 원문)]. 유형 목록 파일을 만들고, 유형 파일이 주어지면 유형별 점검 시트를 붙인다."""
    previous = read_types(types_path) if types_path else {}
    rows = []
    for number, paragraph, text in items:
        guess, confidence, reason = classify(text)
        choice = previous.get(type_key(text), "")
        rows.append({"번호": number, "문단": paragraph, "원문": text, "추정": guess, "확신": confidence,
                     "근거": reason, "선택": choice or (guess if confidence >= CONFIDENT else "")})
    output_path = Path(output_path)
    target = output_path.with_name(output_path.stem + "_참고문헌_유형.xlsx")
    if target.exists():
        target = target.with_name(target.stem + time.strftime("_%Y%m%d_%H%M%S") + ".xlsx")
    export_types(target, rows)
    result = {"types_file": target, "type_unconfirmed": sum(1 for r in rows if not r["선택"])}
    if types_path:
        issues = check_types(rows)
        book = openpyxl.load_workbook(output_path)
        write_sheet(book.create_sheet("17_유형별 점검"),
                    ["참고문헌 번호", "유형", "확정", "수준", "점검 내용", "참고문헌 원문"], issues)
        book.save(output_path)
        result["type_issues"] = len(issues)
    return result
