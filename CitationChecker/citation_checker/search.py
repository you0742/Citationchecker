"""검색: 본문 내주와 참고문헌 항목 찾기."""
from __future__ import annotations

import re
import unicodedata

from .config import RULES


YEAR_RE = re.compile(r"(?<![\d.])((?:18|19|20)\d{2}[a-z]?)(?!\d)", re.I)


YEAR_TOKEN_RE = re.compile(r"(?<![\d.])((?:18|19|20)\d{2}[a-z]?|n\.d\.|(?<=\()in press(?=\)))(?!\d)", re.I)
IN_PRESS_RE = re.compile(r"(?:^|[,\s])(in press|forthcoming)\s*$", re.I)
SIGNAL_RE = re.compile(
    r"^(?:(?:see\s+also|see|e\.g\.|i\.e\.|cf\.|compare|for\s+example|also|cited\s+from|adapted\s+from|modified\s+from|redrawn\s+from|data\s+from|based\s+on|from)\s*[,:]?\s+|(?:예|참조|참고|예를\s*들어)\s*[:,]\s*|(?:예|참조|참고)\s+)+", re.I)


FULL_DATE_RE = re.compile(
    r"\b\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+(?:18|19|20)\d{2}\b",
    re.I,
)


YEAR_RANGE_RE = re.compile(r"\b(?:18|19|20)\d{2}\s*[–—-]\s*(?:18|19|20)\d{2}(?!\d)")


def normalize_heading(s: str) -> str:
    s = re.sub(r"^[\s\dⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ().-]+", "", s)
    return re.sub(r"\s+", " ", s).strip().rstrip(" .")


def split_reference_section(paragraphs: list[dict]):
    candidates = []
    for i, item in enumerate(paragraphs):
        heading = normalize_heading(item["text"])
        if heading in RULES["reference_headings"]:
            candidates.append(i)
    if not candidates:
        for i, item in enumerate(paragraphs):
            t = normalize_heading(item["text"]).lower()
            if t in {h.lower() for h in RULES["reference_headings"]}:
                candidates.append(i)
    start = candidates[-1] if candidates else None
    if start is None:
        raise ValueError(
            "참고문헌 시작 제목을 찾지 못했습니다. 문서의 제목이 '참고문헌' 또는 'References'인지 확인하세요. 제목이 다르면 스크립트의 REF_HEADINGS에 추가하세요."
        )
    heading_section = paragraphs[start].get("section")
    ref_start = start + 1
    end = len(paragraphs)
    stop_words = set(RULES["stop_headings"])
    reference_starts_seen = 0
    for i in range(ref_start, len(paragraphs)):
        item = paragraphs[i]
        if normalize_heading(item["text"]) in stop_words:
            end = i
            break
        if is_probable_reference_start(item["text"]):
            reference_starts_seen += 1
        elif (not str(heading_section).startswith("PDF/") and reference_starts_seen >= 100
              and len(item["text"].strip()) > 40 and item["text"].strip().endswith(":")
              and not YEAR_TOKEN_RE.search(item["text"])):
            end = i
            break
        if (heading_section and not str(heading_section).startswith("PDF/")
                and item.get("section") != heading_section
                and not is_probable_reference_start(item["text"])):
            end = i
            break
    refs = paragraphs[ref_start:end]
    body = paragraphs[:start] + paragraphs[end:]
    return body, refs, start + 1


def is_field_location_date(content: str) -> bool:
    """지명과 일-월-연도 현장 날짜가 함께 있는 괄호를 내주에서 제외."""
    if not FULL_DATE_RE.search(content):
        return False
    without_date = FULL_DATE_RE.sub(" ", content, count=1)
    place_cues = re.search(
        r"\b(?:dong|gu|si|county|city|province|state|south korea|north korea|korea)\b", without_date, re.I)
    comma_segments = [part.strip() for part in without_date.split(",") if part.strip()]
    return bool(place_cues or len(comma_segments) >= 3)


def is_statistical_period(content: str) -> bool:
    """비율·통계값과 연도 범위(예: 10.3%, 2041–2060년)만 있는 괄호 판별."""
    has_range = bool(YEAR_RANGE_RE.search(content))
    has_percent = bool(re.search(r"\d+(?:\.\d+)?\s*%", content))
    has_period_marker = bool(re.search(r"(?:년|년대|기간|시기)\b", content))
    return has_range and (has_percent or has_period_marker)


def non_citation_parenthetical_kind(content: str) -> str | None:
    """명백한 날짜·통계·코드 표현의 내주 제외 분류."""
    if RULES["exclude_field_location_date"] and is_field_location_date(content):
        return "현장 위치·조사일 (내주 제외)"
    if RULES["exclude_statistical_period"] and is_statistical_period(content):
        return "통계값·연도 범위 (내주 제외)"
    if RULES["exclude_full_date"] and FULL_DATE_RE.fullmatch(content.strip()):
        return "날짜 (내주 제외)"
    for rule in RULES["exclude_patterns"]:
        if re.search(rule["pattern"], content, re.I):
            return f"{rule['label']} (내주 제외)"
    return None


def clean_author(author: str) -> str:
    a = author.strip()
    a = re.sub(r"^[\s,;:]+|[\s,;:]+$", "", a)
    a = re.sub(r"\bet\s+al\.?\b", "", a, flags=re.I).strip()
    a = re.sub(r"(?<=[가-힣])\s*(?:과|와|및|·|ㆍ)\s*(?=[가-힣])", " ", a)
    a = re.sub(r"\band\b|&", " ", a, flags=re.I)
    a = re.sub(r"\s+", " ", a)
    return a


def strip_accents(text: str) -> str:
    """Álvarez -> Alvarez (한글 등 라틴 문자가 아닌 글자는 그대로 둔다)."""
    return "".join(c for ch in text for c in (unicodedata.normalize("NFKD", ch) if ord(ch) < 0x2000 else ch)
                   if not unicodedata.combining(c))


def author_key(author: str) -> str:
    """저자 문자열을 느슨하게 비교하기 위한 키."""
    a = strip_accents(clean_author(author)).lower()
    a = re.sub(r"[^a-z가-힣]", "", a)
    return a


def split_multi_citation(content: str) -> list[str]:
    return [x.strip() for x in re.split(r"\s*;\s*", content) if x.strip()]


def normalize_pdf_citation_spacing(text: str) -> str:
    """PDF 텍스트 추출에서 공백이 사라진 et al.과 연도 쉼표를 복원합니다."""
    text = re.sub(r"(?i)\b([A-Z][A-Za-z'’\-]+?)et\s*al\.?", r"\1 et al.", text)
    text = re.sub(r",(?=(?:18|19|20)\d{2}[a-z]?|n\.d\.)", ", ", text, flags=re.I)
    return text


def parse_citation_piece(piece: str):
    """
괄호형 인용 한 항목을 저자/연도로 분리.
예: Smith & Jones, 2020 / 홍길동, 2021 / Kim, 2019a, b
"""
    secondary = re.search(r"\bas\s+cited\s+in\b|\bcited\s+in\b", piece, re.I)
    if secondary:  # 재인용: 실제로 본 문헌(뒤쪽)만 참고문헌과 대조
        piece = piece[secondary.end():].strip()
    m = YEAR_TOKEN_RE.search(piece)
    if not m:
        in_press = IN_PRESS_RE.search(piece)
        author = SIGNAL_RE.sub("", piece[:in_press.start()].strip(" ,.;:")) if in_press else ""
        return [(author, in_press.group(1).lower())] if author else []
    author = piece[:m.start()].strip(" ,.;:")
    if not author:
        return []
    author = SIGNAL_RE.sub("", author).strip(" ,.;:")
    author = re.sub(r"\s*[\[(][A-Z][A-Za-z0-9&\-]{1,12}[\])]$", "", author)  # [WHO] 약어 표기
    author = re.sub(r"['’]s?$", "", author)
    if not author:
        return []
    author = re.sub(r"^(?:fig(?:ure)?\.?\s*\d+[a-z]?\s*,\s*)+", "", author, flags=re.I)
    years = [m.group(1).lower()]
    tail = piece[m.end():]
    if re.search(r"\d{4}[a-z]$", years[0], re.I):
        base = years[0][:-1]
        years.extend(base + suffix.lower() for suffix in re.findall(r"[,;]\s*([a-z])\b", tail, re.I))
    years.extend(match.group(1).lower() for match in YEAR_TOKEN_RE.finditer(tail))
    return [(author, year) for year in dict.fromkeys(years)]


def parse_parentheticals(text: str):
    found = []
    for m in re.finditer(r"\(([^()]{1,250})\)", text):
        content = normalize_pdf_citation_spacing(m.group(1))
        if non_citation_parenthetical_kind(content):
            continue
        if not YEAR_TOKEN_RE.search(content) and not IN_PRESS_RE.search(content):
            continue
        for piece in split_multi_citation(content):
            parsed_items = parse_citation_piece(piece)
            for author, year in parsed_items:
                found.append((author, year, m.group(0), m.start()))
    return found


def extract_parenthetical_citations(text: str):
    # Clean only inside each parenthesis; never let a paragraph-level
    # semicolon or comma rewrite remove the citation's opening delimiter.
    def clean_group(match):
        content = match.group(1)
        cleaned_parts = []
        for part in re.split(r"(;)", content):
            if part == ";":
                cleaned_parts.append(part)
                continue
            year = re.search(r"((?:18|19|20)\d{2}[a-z]?|n\.d\.)\s*$", part, re.I)
            if year:
                before_year = part[:year.start()].rstrip()
                comma = before_year.rfind(",")
                prefix = before_year[:comma] if comma >= 0 else ""
                has_numeric_lead = re.search(r"\d|[:∼~–—]", prefix) and not re.match(
                    r"\s*[A-ZÀ-ÖØ-Þ]", prefix
                )
                if comma >= 0 and has_numeric_lead:
                    part = before_year[comma + 1:].strip() + ", " + year.group(1)
            cleaned_parts.append(part)
        return "(" + "".join(cleaned_parts) + ")"

    cleaned = re.sub(r"\(([^()]*)\)", clean_group, text)
    return parse_parentheticals(cleaned)


def extract_parenthetical_review(body: list[dict]):
    """내주로 인식하지 않은 날짜·좌표·현장정보 표현을 별도 확인용으로 모음."""
    rows = []
    for item in body:
        for m in re.finditer(r"\(([^()]{1,250})\)", item["text"]):
            content = m.group(1)
            kind = non_citation_parenthetical_kind(content)
            if not kind:
                continue
            rows.append({"본문 문단": item["paragraph"], "분류": kind,
                         "괄호 원문": m.group(0), "본문 문장": item["text"][:500]})
        for m in re.finditer(r"\b([A-Z][A-Za-z'’\-]+)\s*\(((?:18|19|20)\d{2})\)", item["text"]):
            prefix = item["text"][max(0, m.start() - 32):m.start()]
            if re.search(r"\b(?:from|at|near)\s+$", prefix, re.I):
                rows.append({"본문 문단": item["paragraph"], "분류": "지점명 뒤 기록연도 (내주 제외)",
                             "괄호 원문": m.group(0), "본문 문장": item["text"][:500]})
    return rows


def basic_narrative(text: str):
    found = []
    patterns = [
        re.compile(r"([A-Z][A-Za-z'’\-]+(?:\s+(?:&|and)\s+[A-Z][A-Za-z'’\-]+|\s+et\s+al\.?)?)\s*\(((?:18|19|20)\d{2}[a-z]?|n\.d\.)\)", re.I),
        re.compile(r"(?<![가-힣])([가-힣]{1,4}\s*(?:과|와|·|ㆍ|&)\s*[가-힣]{1,4})\s*\(((?:18|19|20)\d{2}[a-z]?|n\.d\.)\)", re.I),
        re.compile(r"(?<![가-힣·])([가-힣]{2,}(?:\s*등)?)\s*\(((?:18|19|20)\d{2}[a-z]?|n\.d\.)\)", re.I),
    ]
    for pat in patterns:
        for m in pat.finditer(text):
            if pat is patterns[2] and re.search(r"(?:과|와|·|ㆍ|&)\s*$", text[:m.start()]):
                continue
            if m.group(1).strip() in RULES["exclude_korean_words"]:
                continue
            prefix = text[max(0, m.start() - 32):m.start()]
            if re.search(r"\b(?:from|at|near)\s+$", prefix, re.I):
                continue
            found.append((m.group(1).strip(), m.group(2).lower(), m.group(0), m.start()))
    return found


LATIN_NARRATIVE = re.compile(
    r"((?:[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿĀ-ž'’\-]+|"
    r"of|for|the|and|in|on|at|&)(?:\s+(?:[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿĀ-ž'’\-]+|"
    r"of|for|the|and|in|on|at|&)){0,6}?(?:\s+et\s+al\.?)?)"
    r"\s*\(((?:18|19|20)\d{2}[a-z]?|n\.d\.)\)",
)


def narrative_core(text: str):
    ascii_rows = basic_narrative(text)
    unicode_rows = []
    unicode_spans = []
    for match in LATIN_NARRATIVE.finditer(text):
        author = match.group(1).strip()
        author = re.sub(r"^(?:of|for|the|and|in|on|at)\s+", "", author, flags=re.I)
        author = re.sub(
            r"^(?:(?:following|based\s+on|according\s+to|compared\s+with|"
            r"consistent\s+with|see|citing|using|after|before)\s+)+",
            "", author, flags=re.I,
        )
        prefix = text[max(0, match.start() - 32):match.start()]
        if re.search(r"\b(?:from|at|near)\s+$", prefix, re.I):
            continue
        unicode_rows.append((author, match.group(2).lower(), match.group(0), match.start()))
        unicode_spans.append(match.span())
    ascii_rows = [row for row in ascii_rows if not any(start <= row[3] < end for start, end in unicode_spans)]
    particles = re.compile(
        r"(?:\b[A-ZÀ-ÖØ-Þ][\w'’\-]+\s+(?:and|&)\s+)?"
        r"(?:\b(?:van|von|der|den|del|de|da|di|du|la|le|Van|Von|De|La|Le)\s+)+$")
    # APA 7 저자 구분형: "Kim, Adhikari, et al. (2021)"
    long_form = re.compile(
        r"((?:\b(?:(?:van|von|der|den|de|da|di|la|le)\s+)*[A-ZÀ-ÖØ-Þ][\w'’\-]+,\s+)+et\s+al\.?)"
        r"\s*\(((?:18|19|20)\d{2}[a-z]?|n\.d\.)\)")
    longs = list(long_form.finditer(text))
    inside = lambda pos: any(m.start() <= pos < m.end() for m in longs)
    ascii_rows = [r for r in ascii_rows if not inside(r[3])]
    unicode_rows = [r for r in unicode_rows if not inside(r[3])]
    unicode_rows += [(m.group(1), m.group(2).lower(), m.group(0), m.start()) for m in longs]
    rows = []
    for author, year, raw, start in ascii_rows + unicode_rows:
        position = text.find(author, start)
        if position >= 0:
            lead = particles.search(text[:position])
            if lead:
                author = lead.group(0) + author
                raw = text[lead.start():start + len(raw)]
                start = lead.start()
        if author.lower().rstrip(".") in {w.lower() for w in RULES["exclude_authors"]}:
            continue
        rows.append((author, year, raw, start))
    return sorted(rows, key=lambda row: row[3])


MULTI_YEAR_NARRATIVE = re.compile(
    r"(?<![가-힣·\w])((?:[A-ZÀ-ÖØ-Þ][\w'’\-]+(?:\s+(?:&|and)\s+[A-ZÀ-ÖØ-Þ][\w'’\-]+|\s+et\s+al\.?)?)"
    r"|(?:[가-힣]{2,}(?:\s*(?:과|와|·|ㆍ)\s*[가-힣]{2,})?(?:\s*등)?))"
    r"\s*\(((?:18|19|20)\d{2}[a-z]?(?:\s*,\s*(?:(?:18|19|20)\d{2}[a-z]?|[a-z]\b))+)\)")


def extract_narrative_citations(text: str):
    """서술형 내주: 소유격(Kim's)을 떼고, Kim (2019, 2020) 같은 복수 연도도 찾는다."""
    rows = []
    for author, year, raw, pos in narrative_core(text):
        rows.append((re.sub(r"['’]s?$", "", author), year, raw, pos))
    for m in MULTI_YEAR_NARRATIVE.finditer(text):
        prefix = text[max(0, m.start() - 32):m.start()]
        if re.search(r"\b(?:from|at|near)\s+$", prefix, re.I):
            continue
        for author, year in parse_citation_piece(f"{m.group(1)}, {m.group(2)}"):
            rows.append((author, year, m.group(0), m.start()))
    return sorted(rows, key=lambda row: row[3])


def extract_citations(body: list[dict], include_parenthetical=True, include_narrative=True):
    rows = []
    seen = set()
    for item in body:
        text = item["text"]
        candidates = []
        if include_parenthetical:
            candidates.extend(extract_parenthetical_citations(text))
        if include_narrative:
            candidates.extend(extract_narrative_citations(text))
        for rule in RULES["extra_citation_patterns"]:
            candidates.extend((m.group("author").strip(), m.group("year").lower(), m.group(0), m.start())
                              for m in re.finditer(rule["pattern"], text)
                              if m.group("author") and m.group("year"))
        for author, year, raw, pos in candidates:
            key = (author_key(author), year, item["paragraph"], raw)
            if key in seen:
                continue
            seen.add(key)
            rows.append({"내주 번호": len(rows) + 1, "본문 문단": item["paragraph"], "본문 인용 원문": raw,
                         "추출 저자": author, "연도": year, "저자 비교키": author_key(author),
                         "본문 문장": text[:500]})
    return rows


def is_probable_reference_start(text: str) -> bool:
    """새 참고문헌 항목으로 보이는 문단인지 판단."""
    t = text.strip()
    if not t:
        return False
    if RULES["reference_start_pattern"] and re.match(RULES["reference_start_pattern"], t):
        return True
    english_author_list = bool(re.match(r"^[^\W\d_][\w'’:\-&. ]{1,100},\s*(?:[^\W\d_]|&)", t, re.UNICODE))
    org_author = bool(re.match(
        r"^[^\W\d_][\w'’\-]*(?:\s+[^\W\d_][\w'’\-]*){0,8}[.,]\s*\((?:18|19|20)\d{2}[a-z]?|n\.d\.",
        t, re.I | re.UNICODE))
    korean_author = bool(re.match(r"^[가-힣]{2,}(?:\s*등)?(?:,|\.|\s+\()", t))
    has_year = bool(YEAR_RE.search(t) or re.search(r"\(\s*n\.d\.", t, re.I))
    return english_author_list or org_author or korean_author and has_year and len(t) > 12


def is_reference_author_line(text: str) -> bool:
    """PDF에서 저자 목록과 연도가 서로 다른 줄로 추출된 경우의 저자 줄 판별."""
    t = text.strip()
    if len(t) < 8:
        return False
    return bool(re.match(r"^[^\W\d_][\w'’\-]+,\s*[A-Z](?:\.|[A-Z])", t, re.UNICODE)
                or re.match(r"^[가-힣]{2,}(?:\s*등)?\s*,\s*[가-힣]{2,}", t))


def split_concatenated_references(text: str) -> list[str]:
    """PDF에서 같은 줄에 붙은 DOI 또는 다음 저자-연도 항목을 분리."""
    author_year_start = re.compile(
        r"\s+(?=(?:[^\W\d_][\w'’\-]+,\s+[^\W\d_]|[^\W\d_][\w'’\-]*(?:\s+[^\W\d_][\w'’\-]*){0,6}[.,]\s*).{0,180}?\(\s*(?:18|19|20)\d{2}[a-z]?\s*\)\.)",
        re.I)
    urls = list(re.finditer(r"https?://[^\s]+", text, re.I))
    boundaries = []
    for url in urls:
        tail = text[url.end():]
        m = author_year_start.match(tail)
        if m:
            boundaries.append(url.end() + m.end())
    for m in re.finditer(r"(?<=[.!?])\s+(?=[^\W\d_])", text, re.UNICODE):
        candidate = text[m.end():]
        has_surname_shape = bool(re.match(
            r"^(?:[^\W\d_][\w'’\-]{1,}(?:\s+[^\W\d_][\w'’\-]*)?\s*,|[가-힣]{2,}(?:\s*등)?[,\.])",
            candidate, re.UNICODE))
        if (has_surname_shape and not re.match(r"(?:and|et|und)\s", candidate, re.I)
                and is_probable_reference_start(candidate)):
            boundaries.append(m.end())
    if not boundaries:
        return [text.strip()]
    chunks = []
    start = 0
    for boundary in sorted(set(boundaries)):
        if boundary <= start or boundary >= len(text):
            continue
        chunks.append(text[start:boundary].strip())
        start = boundary
    chunks.append(text[start:].strip())
    return [chunk for chunk in chunks if chunk]


def build_reference_entries(ref_paragraphs: list[dict]):
    """
참고문헌 문단을 항목으로 묶습니다.
새 문단에 저자/연도가 있으면 새 항목으로 간주하고,
연도가 없는 짧은 후속 줄은 직전 항목에 연결합니다.
"""
    entries = []
    current = None
    for item in ref_paragraphs:
        t = item["text"].strip()
        if not t:
            continue
        chunks = split_concatenated_references(t)
        for chunk in chunks:
            pdf_author_line = item.get("section", "").startswith("PDF/") and is_reference_author_line(chunk)
            if is_probable_reference_start(chunk) or pdf_author_line:
                if current:
                    entries.append(current)
                current = {"참고문헌 번호": len(entries) + 1, "시작 문단": item["paragraph"], "참고문헌 원문": chunk}
            elif current:
                current["참고문헌 원문"] += " " + chunk
            else:
                current = {"참고문헌 번호": len(entries) + 1, "시작 문단": item["paragraph"], "참고문헌 원문": chunk}
    if current:
        entries.append(current)
    for entry in entries:
        txt = entry["참고문헌 원문"]
        ym = YEAR_TOKEN_RE.search(txt)
        entry["연도"] = ym.group(1).lower() if ym else ""
        entry["저자 원문"] = txt[:ym.start()].strip(" .,(;") if ym else ""
        entry["저자 비교키"] = author_key(entry["저자 원문"])
        entry["DOI 포함"] = "예" if re.search(r"\bdoi\b|doi\.org/", txt, re.I) else "아니오"
        entry["URL 포함"] = "예" if re.search(r"https?://", txt, re.I) else "아니오"
    return entries


def rejoin_pdf_reference_fragments(paragraphs):
    """PDF에서 줄바꿈된 참고문헌의 이어지는 줄을 앞 문헌에 붙인다."""
    year = re.compile(r"(?<![\d.])(?:18|19|20)\d{2}[a-z]?(?!\d)|n\.d\.")
    start = re.compile(
        r"^(?:[A-ZÀ-ÖØ-Þa-z][\w'’\- ]{1,40},\s*[A-ZÀ-ÖØ-Þ](?:\.|\b)"
        r"|[가-힣]{2,5}\s*(?:등\s*)?\.?\s*\("
        r"|[가-힣]{2,4}\s*[,·ㆍ]\s*[가-힣]{2,4}\s*(?:[,·ㆍ(]|\.\s*\()"
        r"|[^()]{2,90}\((?:(?:18|19|20)\d{2}[a-z]?|n\.d\.)\))")
    result = []
    for item in paragraphs:
        text = item.get("text", "").strip()
        if not text:
            continue
        previous = result[-1]["text"] if result else ""
        style = RULES["reference_start_pattern"]
        begins = start.match(text) or (style and re.match(style, text))
        if result and not (begins and year.search(previous)):
            result[-1]["text"] = previous + " " + text
        else:
            result.append({"section": "PDF/references", "paragraph": item.get("paragraph"), "text": text})
    return result
