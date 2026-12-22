"""Excel 보고서."""
from __future__ import annotations

from collections import defaultdict
from openpyxl import Workbook
from openpyxl.styles import Alignment
from openpyxl.styles import Font
from openpyxl.styles import PatternFill
from openpyxl.utils import get_column_letter


def write_sheet(ws, headers, rows):
    ws.append(headers)
    for row in rows:
        ws.append([row.get(h, "") for h in headers])
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="24476B")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    for col in ws.columns:
        letter = get_column_letter(col[0].column)
        max_len = max((len(str(c.value or "")) for c in col[:150]), default=10)
        ws.column_dimensions[letter].width = min(max(max_len + 2, 12), 65)
    ws.row_dimensions[1].height = 30


def create_workbook(out_path, citations, references, cite_rows, ref_rows, apa_rows, source_path,
                    validation_rows, review_rows, order_rows):
    wb = Workbook()
    ws = wb.active
    ws.title = "01_요약"
    counts = defaultdict(int)
    for r in cite_rows:
        counts[r["대조 결과"]] += 1
    ref_counts = defaultdict(int)
    for r in ref_rows:
        ref_counts[r["대조 결과"]] += 1
    summary = [
        ["항목", "건수 / 내용"],
        ["분석 파일", str(source_path)],
        ["1. 본문 내주 추출 수", len(citations)],
        ["2. 참고문헌 항목 추출 수", len(references)],
        ["3. 내주-참고문헌 일치 후보", counts["일치 후보 있음"]],
        ["4. 참고문헌 누락 의심", counts["참고문헌 누락 의심"]],
        ["5. 연도 불일치 의심", counts["연도 불일치 의심"]],
        ["6. 저자 불일치 또는 추출 오류", counts["저자 불일치 또는 추출 오류"]],
        ["7. 본문 미인용 의심", ref_counts["본문 미인용 의심"]],
        ["8. APA 참고문헌 순서 확인 필요", len(order_rows)],
        ["주의", "자동 대조는 후보 탐지입니다. et al., 기관 저자, 한글 저자, 다중 인용, 동일 저자·동일 연도는 원문 확인이 필요합니다."],
        ["주의", "HWPX의 표·각주·텍스트 상자 등은 문서 구조에 따라 추출 순서 또는 누락이 생길 수 있습니다."],
        ["주의", "APA 7판의 이탤릭체, 들여쓰기, 저널 권·호, DOI 유효성은 이 파일만으로 완전 판정하지 않습니다."],
    ]
    for row in summary:
        ws.append(row)
    ws.freeze_panes = "A2"
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 110
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="24476B")
    for row in ws.iter_rows():
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    summary_links = {
        "1. 본문 내주 추출 수": "03_추출-본문내주",
        "2. 참고문헌 항목 추출 수": "02_추출-참고문헌",
        "3. 내주-참고문헌 일치 후보": "06_일치 후보",
        "4. 참고문헌 누락 의심": "07_참고문헌 누락",
        "5. 연도 불일치 의심": "08_연도 불일치",
        "6. 저자 불일치 또는 추출 오류": "09_저자 불일치",
        "7. 본문 미인용 의심": "10_본문 미인용",
        "8. APA 참고문헌 순서 확인 필요": "11_APA 참고문헌 순서",
    }
    for row_idx in range(2, ws.max_row + 1):
        destination = summary_links.get(ws.cell(row_idx, 1).value)
        if not destination:
            continue
        count_cell = ws.cell(row_idx, 2)
        count_cell.hyperlink = f"#'{destination}'!A1"
        count_cell.style = "Hyperlink"

    ws2 = wb.create_sheet("04_내주-참고문헌")
    cite_headers = ["본문 문단", "본문 인용 원문", "추출 저자", "연도", "대조 결과", "참고문헌 결과번호", "참고문헌 후보", "본문 문장"]
    write_sheet(ws2, cite_headers, cite_rows)
    ws3 = wb.create_sheet("05_참고문헌-내주")
    ref_headers = ["참고문헌 번호", "시작 문단", "저자 원문", "연도", "대조 결과", "DOI 포함", "URL 포함", "참고문헌 원문"]
    write_sheet(ws3, ref_headers, ref_rows)
    ws4 = wb.create_sheet("12_APA 기본검사")
    apa_headers = ["참고문헌 번호", "시작 문단", "저자 원문", "연도", "APA 자동 점검", "참고문헌 원문"]
    write_sheet(ws4, apa_headers, apa_rows)
    ws5 = wb.create_sheet("03_추출-본문내주")
    write_sheet(ws5, ["내주 번호", "본문 문단", "본문 인용 원문", "추출 저자", "연도", "저자 비교키", "본문 문장"], citations)
    ws6 = wb.create_sheet("02_추출-참고문헌")
    write_sheet(ws6, ["참고문헌 번호", "시작 문단", "저자 원문", "연도", "DOI 포함", "URL 포함", "참고문헌 원문"], references)
    ws7 = wb.create_sheet("13_추출 검증")
    write_sheet(ws7, ["검증 항목", "결과"], validation_rows)
    ws8 = wb.create_sheet("14_괄호 표현 검토")
    write_sheet(ws8, ["본문 문단", "분류", "괄호 원문", "본문 문장"], review_rows)
    ws9 = wb.create_sheet("11_APA 참고문헌 순서")
    write_sheet(ws9, ["앞 항목 번호", "뒤 항목 번호", "순서 점검", "앞 항목 저자·연도", "뒤 항목 저자·연도",
                      "앞 참고문헌 원문", "뒤 참고문헌 원문"], order_rows)

    status_tabs = [
        ("06_일치 후보", "cite", "일치 후보 있음"),
        ("07_참고문헌 누락", "cite", "참고문헌 누락 의심"),
        ("08_연도 불일치", "cite", "연도 불일치 의심"),
        ("09_저자 불일치", "cite", "저자 불일치 또는 추출 오류"),
        ("10_본문 미인용", "ref", "본문 미인용 의심"),
        ("15_대조 확인 필요", "ref", "대조 확인 필요"),
    ]
    for title, kind, status in status_tabs:
        sheet = wb.create_sheet(title)
        if kind == "cite":
            rows = [row for row in cite_rows if row.get("대조 결과") == status]
            headers = cite_headers
        else:
            rows = [row for row in ref_rows if row.get("대조 결과") == status]
            headers = ref_headers
        write_sheet(sheet, headers, rows)

    for sheet_name in ("04_내주-참고문헌", "05_참고문헌-내주"):
        sh = wb[sheet_name]
        for row in sh.iter_rows(min_row=2):
            for cell in row:
                val = str(cell.value or "")
                if "누락" in val or "불일치" in val or "추출 오류" in val:
                    cell.fill = PatternFill("solid", fgColor="FCE4D6")
                elif "일치" in val or "인용 확인" in val:
                    cell.fill = PatternFill("solid", fgColor="E2F0D9")

    ordered_sheets = [
        "01_요약", "02_추출-참고문헌", "03_추출-본문내주", "04_내주-참고문헌", "05_참고문헌-내주",
        "06_일치 후보", "07_참고문헌 누락", "08_연도 불일치", "09_저자 불일치", "10_본문 미인용",
        "11_APA 참고문헌 순서", "12_APA 기본검사", "13_추출 검증", "14_괄호 표현 검토", "15_대조 확인 필요"]
    wb._sheets = [wb[name] for name in ordered_sheets]
    wb.save(out_path)
