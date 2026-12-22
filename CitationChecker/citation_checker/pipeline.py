"""점검 실행 순서."""
from __future__ import annotations

import csv
import openpyxl
from pathlib import Path

from .config import RULES, load_rules
from .judge import citation_style_checks, compare_citations, order_checks, reference_checks, validate_extraction
from .numeric import run_numeric_check
from .reftypes import process_types
from .readers import extract_document, paragraphs_to_markdown, read_markdown
from .report import create_workbook, write_sheet
from .search import build_reference_entries, extract_citations, extract_parenthetical_review, normalize_heading, rejoin_pdf_reference_fragments, split_reference_section


def run_check(input_path, output_path, include_parenthetical=True,
                     include_narrative=True, reference_path=None, rules_path=None,
                     types_path=None):
    load_rules(rules_path)
    if RULES["citation_mode"] == "numeric":
        return run_numeric_check(input_path, output_path, reference_path, types_path)
    input_path = Path(input_path)
    output_path = Path(output_path)
    reference_path = Path(reference_path) if reference_path else None
    stem = input_path.stem
    stage_dir = output_path.parent
    stage_dir.mkdir(parents=True, exist_ok=True)

    extracted = extract_document(input_path)
    full_md = stage_dir / f"{stem}_01_전체추출.md"
    full_md.write_text(paragraphs_to_markdown(extracted, input_path.suffix[1:].upper()), encoding="utf-8")
    paragraphs = read_markdown(full_md)

    reference_md = None
    if reference_path:
        ref_extracted = extract_document(reference_path)
        reference_md = stage_dir / f"{stem}_03_참고문헌추출.md"
        reference_md.write_text(paragraphs_to_markdown(ref_extracted, reference_path.suffix[1:].upper()), encoding="utf-8")
        ref_paragraphs = [x for x in read_markdown(reference_md)
                          if normalize_heading(x["text"]) not in RULES["reference_headings"]]
        if reference_path.suffix.lower() == ".pdf":
            ref_paragraphs = rejoin_pdf_reference_fragments(ref_paragraphs)
            reference_md.write_text(paragraphs_to_markdown(ref_paragraphs, "PDF"), encoding="utf-8")
            ref_paragraphs = read_markdown(reference_md)
        try:
            body, _, _ = split_reference_section(paragraphs)
        except ValueError:
            body = paragraphs
        body_md = stage_dir / f"{stem}_02_본문추출.md"
        body_md.write_text(paragraphs_to_markdown(body, input_path.suffix[1:].upper()), encoding="utf-8")
        body = read_markdown(body_md)
    else:
        body, ref_paragraphs, _ = split_reference_section(paragraphs)
        body_md = stage_dir / f"{stem}_02_본문추출.md"
        reference_md = stage_dir / f"{stem}_03_참고문헌추출.md"
        body_md.write_text(paragraphs_to_markdown(body, input_path.suffix[1:].upper()), encoding="utf-8")
        reference_md.write_text(paragraphs_to_markdown(ref_paragraphs, input_path.suffix[1:].upper()), encoding="utf-8")
        body = read_markdown(body_md)
        ref_paragraphs = read_markdown(reference_md)
        if input_path.suffix.lower() == ".pdf":
            ref_paragraphs = rejoin_pdf_reference_fragments(ref_paragraphs)
            reference_md.write_text(paragraphs_to_markdown(ref_paragraphs, "PDF"), encoding="utf-8")
            ref_paragraphs = read_markdown(reference_md)

    references = build_reference_entries(ref_paragraphs)
    ref_is_pdf = (reference_path or input_path).suffix.lower() == ".pdf"
    failed = []
    if ref_is_pdf:
        failed = [r for r in references if not (r.get("저자 비교키") and r.get("연도"))]
        references = [r for r in references if r.get("저자 비교키") and r.get("연도")]
    citations = extract_citations(body, include_parenthetical=include_parenthetical,
                                           include_narrative=include_narrative)
    cite_rows, ref_rows = compare_citations(citations, references)
    citation_csv = stage_dir / f"{stem}_04_본문내주목록.csv"
    reference_csv = stage_dir / f"{stem}_05_참고문헌목록.csv"
    for path, rows in ((citation_csv, citations), (reference_csv, references)):
        fields = list(rows[0].keys()) if rows else []
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            if fields:
                writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)

    validation_rows = validate_extraction(paragraphs, body, ref_paragraphs, citations, references)
    review_rows = extract_parenthetical_review(body)
    apa_rows = reference_checks(references) if RULES["check_reference_format"] else []
    order_rows = order_checks(references) if RULES["check_reference_order"] else []
    source_label = f"본문: {input_path}; 참고문헌: {reference_path}" if reference_path else input_path
    create_workbook(output_path, citations, references, cite_rows, ref_rows, apa_rows,
                            source_label, validation_rows, review_rows, order_rows)
    format_rows = citation_style_checks(citations, cite_rows, references)
    if format_rows:
        book = openpyxl.load_workbook(output_path)
        write_sheet(book.create_sheet("16_내주 형식"), ["본문 문단", "본문 인용 원문", "확인 내용"], format_rows)
        book.save(output_path)
    if failed:
        book = openpyxl.load_workbook(output_path)
        sheet = book.create_sheet("해석 실패 문헌")
        sheet.append(["시작 문단", "참고문헌 원문"])
        for row in failed:
            sheet.append([row.get("시작 문단"), row.get("참고문헌 원문")])
        sheet.column_dimensions["B"].width = 120
        book.save(output_path)
    result = {"paragraphs": len(paragraphs), "body_paragraphs": len(body),
            "citations": len(citations), "references": len(references),
            "markdown": str(body_md), "reference_markdown": str(reference_md),
            "validation": validation_rows, "review_items": len(review_rows),
            "order_issues": len(order_rows), "failed": len(failed), "output": output_path}
    result.update(process_types(output_path, [(r["참고문헌 번호"], r["시작 문단"], r["참고문헌 원문"])
                                              for r in references], types_path))
    return result
