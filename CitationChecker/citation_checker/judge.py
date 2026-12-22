"""판별: 일치 여부, 서식, 순서."""
from __future__ import annotations

import re

from .config import RULES
from .search import author_key, strip_accents


def validate_extraction(paragraphs, body, ref_paragraphs, citations, references):
    issues = []
    if not paragraphs:
        issues.append("오류: Markdown에서 문단을 추출하지 못했습니다.")
    if not body:
        issues.append("확인 필요: 참고문헌 제목 앞 본문 문단이 없습니다.")
    if not ref_paragraphs:
        issues.append("오류: 참고문헌 제목 뒤 문단이 없습니다.")
    if not references:
        issues.append("오류: 참고문헌 항목을 구성하지 못했습니다.")
    if not citations:
        issues.append("확인 필요: 본문 내주가 추출되지 않았습니다. 인용 형식 또는 MD 내용을 확인하세요.")
    if references and sum(not r["연도"] or not r["저자 원문"] for r in references):
        issues.append("확인 필요: 저자 또는 연도 추출이 불완전한 참고문헌 항목이 있습니다.")
    if not issues:
        issues.append("자동 검증 통과: 본문, 참고문헌 구간, 내주 및 참고문헌 항목을 구성했습니다. 추출 원문 시트를 표본 확인하세요.")
    return [{"검증 항목": f"검증 {i + 1}", "결과": issue} for i, issue in enumerate(issues)]


def surname_key(value):
    return re.sub(r"[\W\d_]", "", strip_accents(value)).lower()


def reference_surnames(reference):
    """'Kim, A., Lee, B., & Park, C' -> ['kim', 'lee', 'park']"""
    text = re.sub(r"…|\.\.\.", ",", reference)
    if re.search(r"[가-힣]", text):
        parts = re.split(r"\s*[,·ㆍ&]\s*|\s+및\s+|(?<=[가-힣]{2})[과와]\s+", text)
        return [surname_key(p) for p in parts if surname_key(p)]
    style = RULES["author_format"]
    if style == "cse":
        parts = [p.strip(" .") for p in text.split(",") if p.strip(" .")]
        return [surname_key(re.sub(r"\s+[A-Z]{1,4}(?:\s+(?:Jr|Sr|II|III))?$", "", p)) for p in parts]
    if style == "chicago":
        parts = [p.strip(" .") for p in text.split(",") if p.strip(" .")]
        if len(parts) < 2:
            return [surname_key(text)]  # 기관 저자
        names = [surname_key(parts[0])]
        for part in parts[2:]:
            part = re.sub(r"^(?:and|&)\s+", "", part)
            if re.match(r"et al\b", part):
                return names + ["?"] * 4  # 7인 이상
            found = re.search(r"((?:(?:van|von|der|den|de|da|di|la|le)\s+)*[\w'’\-]+)$", part, re.I)
            if found:
                names.append(surname_key(found.group(1)))
        return names
    if style == "harvard":
        text = re.sub(r"\s+and\s+(?=[A-ZÀ-ÖØ-Þ])", ",", text) if re.search(r"[A-Z]\.", text) else text
    initials = re.compile(r"^(?:[A-ZÀ-ÖØ-Þ]\.?[\s\-]*){1,4}$|^(?:Jr|Sr|II|III)\.?$")
    parts = [p.strip() for p in re.split(r",|&|\band\b", text) if p.strip()]
    # 성 뒤에 쉼표 없이 이니셜이 붙은 표기("Cho C. U.", "Cho CU")는 이니셜을 떼고 성만 쓴다
    trailing = re.compile(r"(?<=[a-z])\.?\s+(?:[A-ZÀ-Þ]\.?[\s\-]*){1,4}$")
    if not any(initials.match(p) or trailing.search(p) for p in parts):
        return [surname_key(text)]  # 기관 저자
    return [surname_key(trailing.sub("", p)) for p in parts if not initials.match(p) and surname_key(trailing.sub("", p))]


def name_equal(cited, ref):
    """같은 이름인가. 국내 학술지 방식이면 성(1~2자)만 쓴 내주도 이름 앞부분과 같으면 인정."""
    if cited == ref:
        return True
    return bool(RULES["korean_surname_only"] != "off" and re.fullmatch(r"[가-힣]{1,2}", cited)
                and re.fullmatch(r"[가-힣]{2,4}", ref) and len(ref) > len(cited) and ref.startswith(cited))


def is_short_form(author):
    """et al.·등으로 줄였거나, 성만 쓴 내주."""
    if re.search(r"\bet\s+al|\s등$", author):
        return True
    return bool(RULES["korean_surname_only"] != "off"
                and re.fullmatch(r"[가-힣]{1,2}(?:\s*[&·ㆍ,]\s*[가-힣]{1,2})*", author.strip()))


def author_matches(cite_author, ref_author):
    citation = str(cite_author or "").strip()
    reference = str(ref_author or "").strip()
    names = reference_surnames(reference)
    if not citation or not names:
        return False
    if surname_key(citation) == surname_key(reference):
        return True
    short = re.split(r"\bet\s+al\b\.?|(?<=[가-힣])\s*등$", citation, maxsplit=1, flags=re.I)
    if len(short) == 2:
        # et al. / 등 : 앞에 쓴 저자가 순서대로 일치하고, 생략된 저자가 2인 이상.
        # APA 7: 저자-연도가 겹치면 "Kim, Adhikari, et al." 처럼 더 쓴다.
        lead = [surname_key(p) for p in re.split(r"[,·ㆍ]", short[0]) if surname_key(p)]
        return (bool(lead) and len(names) >= len(lead) + max(RULES["et_al_min_authors"] - 1, 1)
                and all(name_equal(a, b) for a, b in zip(lead, names)))
    cited = [surname_key(p) for p in re.split(
        r",\s*(?:and|&)\s+|\s*[,&·ㆍ]\s*|\s+and\s+|\s+및\s+|(?<=[가-힣]{2})[과와]\s+", citation) if surname_key(p)]
    return len(cited) == len(names) and all(name_equal(a, b) for a, b in zip(cited, names))


def compare_citations(citations, references):
    cite_rows = []
    ref_rows = []
    used_refs = set()
    for c in citations:
        candidates = [r for r in references
                      if c["연도"] == r["연도"] and author_matches(c["추출 저자"], r["저자 원문"])]
        if candidates:
            status = "일치 후보 있음"
            for r in candidates:
                used_refs.add(r["참고문헌 번호"])
            matched = " / ".join(f"#{r['참고문헌 번호']} {r['저자 원문']} ({r['연도']})" for r in candidates)
        else:
            same_author = [r for r in references if author_matches(c["추출 저자"], r["저자 원문"])]
            same_year = [r for r in references if c["연도"] == r["연도"]]
            if same_author:
                status = "연도 불일치 의심"
                matched = " / ".join(f"#{r['참고문헌 번호']} {r['저자 원문']} ({r['연도']})" for r in same_author)
            elif same_year:
                status = "저자 불일치 또는 추출 오류"
                matched = "동일 연도 문헌: " + " / ".join(
                    f"#{r['참고문헌 번호']} {r['저자 원문']}" for r in same_year[:5])
            else:
                status = "참고문헌 누락 의심"
                matched = ""
        # et al. 내주가 서로 다른 문헌 2건 이상에 해당하면 구분 필요
        if (RULES["flag_ambiguous_et_al"] and candidates and is_short_form(c["추출 저자"])
                and len({tuple(reference_surnames(r["저자 원문"])) for r in candidates}) > 1):
            status = "저자 불일치 또는 추출 오류"
            matched = (("성만으로는 문헌이 구분되지 않습니다 (이름을 더 써서 구분) - " if re.fullmatch(r"[가-힣].*", c["추출 저자"])
                        else "저자를 더 써서 구분 필요 (APA 7) - ") + matched)
        row = dict(c)
        row["대조 결과"] = status
        row["참고문헌 후보"] = matched
        row["참고문헌 결과번호"] = ", ".join(f"#{r['참고문헌 번호']}" for r in candidates) if candidates else ""
        cite_rows.append(row)
    for r in references:
        if r["참고문헌 번호"] not in used_refs:
            possible = [c for c in citations
                        if c["연도"] == r["연도"] and author_matches(c["추출 저자"], r["저자 원문"])]
            status = "본문 미인용 의심" if not possible else "대조 확인 필요"
        else:
            status = "본문 인용 확인"
        rr = dict(r)
        rr["대조 결과"] = status
        ref_rows.append(rr)
    return cite_rows, ref_rows


def reference_checks(references):
    rows = []
    for r in references:
        txt = r["참고문헌 원문"]
        issues = []
        if not r["연도"]:
            issues.append("발행연도 추출 실패")
        if not r["저자 원문"]:
            issues.append("저자 정보 추출 실패")
        for rule in RULES["reference_checks"]:
            target = r["저자 원문"] if rule.get("field") == "author" else txt
            if rule.get("unless") and re.search(rule["unless"], target, re.I):
                continue
            if re.search(rule["pattern"], target, re.I):
                issues.append(rule["message"])
        if RULES["require_final_period"] and not txt.endswith("."):
            issues.append("문헌 항목 끝 마침표 확인")
        if not issues:
            issues.append("자동 규칙상 뚜렷한 이상 없음 — 서지정보와 이탤릭체는 육안 확인")
        rows.append({"참고문헌 번호": r["참고문헌 번호"], "시작 문단": r["시작 문단"], "저자 원문": r["저자 원문"],
                     "연도": r["연도"], "APA 자동 점검": "; ".join(issues), "참고문헌 원문": txt})
    return rows


def reference_sort_key(reference):
    author = reference.get("저자 원문", "").strip()
    first = re.split(r"\s*,\s*|\s*&\s*|\s+and\s+", author, maxsplit=1, flags=re.I)[0].strip(" .")
    language_group = 0 if re.search(r"[가-힣]", first) else 1 if re.search(r"[A-Za-z]", first) else 2
    first_key = re.sub(r"[^a-z가-힣0-9]", "", first.lower())
    is_multi = bool(re.search(r"\s&\s|\band\b|\bet\s+al\b", author, re.I))
    coauthor_key = author_key(author)
    year = reference.get("연도", "")
    if str(year).lower() == "n.d.":
        year_num, suffix = 0, ""
    else:
        ym = re.match(r"(\d{4})([a-z]?)", str(year), re.I)
        year_num = int(ym.group(1)) if ym else 9999
        suffix = ym.group(2).lower() if ym else ""
    return language_group, first_key, 1 if is_multi else 0, coauthor_key, year_num, suffix


def apa_reference_order_checks(references):
    """국문 가나다순·영문 알파벳순 및 저자/연도별 APA 7 순서를 점검."""
    rows = []
    for previous, current in zip(references, references[1:]):
        prev_key = reference_sort_key(previous)
        curr_key = reference_sort_key(current)
        if not curr_key < prev_key:
            continue
        prev_first = re.split(r"\s*,\s*|\s*&\s*|\s+and\s+", previous.get("저자 원문", ""), maxsplit=1, flags=re.I)[0].strip(" .")
        curr_first = re.split(r"\s*,\s*|\s*&\s*|\s+and\s+", current.get("저자 원문", ""), maxsplit=1, flags=re.I)[0].strip(" .")
        prev_multi = bool(re.search(r"\s&\s|\band\b|\bet\s+al\b", previous.get("저자 원문", ""), re.I))
        curr_multi = bool(re.search(r"\s&\s|\band\b|\bet\s+al\b", current.get("저자 원문", ""), re.I))
        if author_key(prev_first) == author_key(curr_first) and prev_multi and not curr_multi:
            reason = "순서 확인 필요: 동일 첫 저자의 단독 저자 항목이 공저 항목보다 뒤에 있음"
        elif (author_key(previous.get("저자 원문", "")) == author_key(current.get("저자 원문", ""))
              and prev_key[4:] > curr_key[4:]):
            reason = "순서 확인 필요: 동일 저자 항목의 연도가 오름차순이 아님"
        elif prev_key[0] == curr_key[0] and curr_key[1] < prev_key[1]:
            reason = "순서 확인 필요: 저자 가나다·알파벳 순서가 역전됨"
        elif author_key(prev_first) == author_key(curr_first):
            reason = "순서 확인 필요: 동일 첫 저자의 공저자 순서가 역전됐을 수 있음"
        else:
            reason = "순서 확인 필요: 참고문헌 저자 가나다·알파벳 순서가 역전됨"
        rows.append({
            "앞 항목 번호": previous["참고문헌 번호"], "뒤 항목 번호": current["참고문헌 번호"], "순서 점검": reason,
            "앞 항목 저자·연도": f"{previous.get('저자 원문', '')} ({previous.get('연도', '')})",
            "뒤 항목 저자·연도": f"{current.get('저자 원문', '')} ({current.get('연도', '')})",
            "앞 참고문헌 원문": previous.get("참고문헌 원문", ""), "뒤 참고문헌 원문": current.get("참고문헌 원문", "")})
    return rows


def order_checks(references):
    """양식의 order_method 에 따라 참고문헌 순서를 점검합니다."""
    if RULES["order_method"] == "apa":
        return apa_reference_order_checks(references)
    if RULES["order_method"] != "author_year":
        return []

    def key(r):
        korean = 0 if re.search(r"[가-힣]", r["저자 원문"]) else 1
        return korean, reference_surnames(r["저자 원문"]), r["연도"]

    rows = []
    for previous, current in zip(references, references[1:]):
        if key(current) < key(previous):
            rows.append({
                "앞 항목 번호": previous["참고문헌 번호"], "뒤 항목 번호": current["참고문헌 번호"],
                "순서 점검": "순서 확인 필요: 저자·연도 순서",
                "앞 항목 저자·연도": f"{previous['저자 원문']} ({previous['연도']})",
                "뒤 항목 저자·연도": f"{current['저자 원문']} ({current['연도']})",
                "앞 참고문헌 원문": previous["참고문헌 원문"], "뒤 참고문헌 원문": current["참고문헌 원문"]})
    return rows


def _intext_key(author, year):
    """내주 순서 비교 키: (한글 먼저, 첫 저자, 공저 여부), 저자 전체, 연도."""
    plain = re.sub(r"\bet\s+al\.?|(?<=[가-힣])\s*등$", "", author, flags=re.I)
    names = [surname_key(p) for p in re.split(
        r",\s*(?:and|&)\s+|\s*[,&·ㆍ]\s*|\s+and\s+|(?<=[가-힣]{2})[과와]\s+", plain) if surname_key(p)]
    multi = len(names) > 1 or bool(re.search(r"\bet\s+al\b|등$", author, re.I))
    ym = re.match(r"(\d{4})([a-z]?)", str(year))
    year_num = int(ym.group(1)) if ym else (0 if str(year) == "n.d." else 9999)
    lang = 0 if re.search(r"[가-힣]", author) else 1
    return (lang, names[0] if names else "", multi), "".join(names), (year_num, ym.group(2) if ym else "")


def citation_style_checks(citations, cite_rows, references):
    """본문 내주의 표기를 점검합니다: and/& 사용, 괄호 안 나열 순서, 양식별 정규식 규칙."""
    if not RULES["check_citation_style"]:
        return []
    rows, seen = [], set()

    def add(c, message):
        key = (c["본문 문단"], c["본문 인용 원문"], message)
        if key not in seen:
            seen.add(key)
            rows.append({"본문 문단": c["본문 문단"], "본문 인용 원문": c["본문 인용 원문"], "확인 내용": message})

    by_number = {r["참고문헌 번호"]: r for r in references}
    matched = {(r["본문 문단"], r["본문 인용 원문"], r["추출 저자"]): r.get("참고문헌 결과번호", "") for r in cite_rows}

    def is_organization(c):
        numbers = [int(n) for n in re.findall(r"#(\d+)", matched.get((c["본문 문단"], c["본문 인용 원문"], c["추출 저자"]), ""))]
        found = [by_number[n] for n in numbers if n in by_number]
        if found:
            return any(len(reference_surnames(r["저자 원문"])) == 1 for r in found)
        return not re.fullmatch(r"[A-ZÀ-Þ][\w'’\-]+ and [A-ZÀ-Þ][\w'’\-]+", c["추출 저자"])

    # 1) and / &
    if RULES["conjunction_rule"] == "apa":
        for c in citations:
            parenthetical = c["본문 인용 원문"].startswith("(")
            if parenthetical and re.search(r"\band\b", c["추출 저자"], re.I) and not is_organization(c):
                add(c, "괄호 안에서는 'and' 대신 '&' 를 씁니다 (APA 7)")
            elif not parenthetical and "&" in c["추출 저자"]:
                add(c, "문장 속(서술형)에서는 '&' 대신 'and' 를 씁니다 (APA 7)")

    # 1-2) 성만 쓴 한글 내주: 일치로 보되 APA 7 표기(이름 전체)를 안내
    if RULES["korean_surname_only"] == "warn":
        for c in citations:
            if not re.search(r"[가-힣]", c["추출 저자"]):
                continue
            numbers = [int(n) for n in re.findall(r"#(\d+)", matched.get((c["본문 문단"], c["본문 인용 원문"], c["추출 저자"]), ""))]
            found = [by_number[n] for n in numbers if n in by_number]
            if not found or len({tuple(reference_surnames(r["저자 원문"])) for r in found}) != 1:
                continue  # 문헌이 정해지지 않으면 안내하지 않음
            names = reference_surnames(found[0]["저자 원문"])
            et_al = bool(re.search(r"\s*등$", c["추출 저자"]))
            cited = [surname_key(p) for p in re.split(
                r"\s*[,&·ㆍ]\s*|\s+및\s+|(?<=[가-힣]{2})[과와]\s+", re.sub(r"\s*등$", "", c["추출 저자"])) if surname_key(p)]
            if any(a != b for a, b in zip(cited, names)):
                add(c, "성만 표기됨: APA 7에서는 저자 이름 전체를 씁니다 → "
                       + " & ".join(names[:len(cited)]) + (" 등" if et_al else "") + f", {c['연도']}")

    # 2) 한 괄호 안에서 여러 문헌을 나열하는 순서
    mode = RULES["citation_order"]
    groups = {}
    for c in citations:
        if c["본문 인용 원문"].startswith("("):
            groups.setdefault((c["본문 문단"], c["본문 인용 원문"]), []).append(c)
    for members in groups.values():
        keys = [_intext_key(c["추출 저자"], c["연도"]) for c in members]
        for before, after, kb, ka in zip(members, members[1:], keys, keys[1:]):
            if mode == "alphabetical":
                wrong = kb[0] > ka[0] or (kb[0] == ka[0] and kb[1] == ka[1] and kb[2] > ka[2])
                hint = "한글 가나다 → 영문 ABC, 같은 첫 저자는 단독 저자 먼저, 같은 저자는 연도순"
            elif mode == "chronological":
                wrong = kb[2][0] > ka[2][0]
                hint = "연도 오름차순"
            else:
                break
            if wrong:
                add(after, f"내주 나열 순서 확인: '{after['추출 저자']} {after['연도']}' 가 "
                           f"'{before['추출 저자']} {before['연도']}' 보다 앞에 와야 합니다 ({hint})")
                break

    # 3) 양식별 정규식 규칙
    for c in citations:
        for rule in RULES["citation_checks"]:
            if re.search(rule["pattern"], c["본문 인용 원문"]):
                add(c, rule["message"])
    return sorted(rows, key=lambda r: r["본문 문단"])
