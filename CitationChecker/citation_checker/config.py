"""규칙(양식) 설정 읽기."""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path


RULES_FILE = "apa7.json"


# styles/apa7.json 이 없으면 아래 기본값으로 만듭니다. 규칙은 JSON 파일에서 고치세요.
DEFAULT_RULES = {
    "_설명": [
        "정규식의 역슬래시는 두 번 씁니다 (예: \\\\d{4}). 저장한 뒤 점검을 다시 실행하면 적용됩니다.",
        "exclude_patterns: 괄호 안 글이 pattern 에 맞으면 내주에서 제외합니다.",
        "extra_citation_patterns: (?P<author>...) 와 (?P<year>...) 가 있는 정규식을 추가합니다.",
        "reference_checks: 참고문헌에서 pattern 이 발견되면 message 를 표시합니다. unless 에 맞으면 넘어갑니다.",
    ],
    "style_name": "APA 7",
    "citation_mode": "author_year",
    "author_format": "apa",
    "order_method": "apa",
    "reference_start_pattern": "",
    "numeric_citation_pattern": r"\[\s*(\d{1,3}(?:\s*[-–—,;]\s*\d{1,3})*)\s*\]",
    "korean_surname_only": "warn",
    "type_checks": {
        "학술지 논문": [
            {"require": r",\s*\d+\s*(?:\(\s*[\w\-]+\s*\))?\s*,\s*(?:[A-Za-z]?\d+\s*[-–—]\s*[A-Za-z]?\d+|[A-Za-z]?\d{4,})|\b\d+\s*(?:\(\s*[\w\-]+\s*\))?\s*[:：]\s*[A-Za-z]?\d+\s*[-–—]\s*[A-Za-z]?\d+",
             "message": "권(호)와 쪽(또는 논문 번호)이 필요합니다", "level": "확인"},
            {"require": r"(?i)doi|https?://", "message": "DOI(또는 URL)가 있으면 적습니다", "level": "권장"}],
        "책 속 장": [
            {"require": r"\(\s*(?:pp?\.|쪽)?\s*\d+\s*[-–—]\s*\d+\s*\)", "message": "쪽 범위가 필요합니다: (pp. 시작-끝)", "level": "확인"},
            {"require": r"\bIn\b|편\)|\(Eds?\.?\)", "message": "편집자와 책 제목 표기가 필요합니다: In 편집자 (Ed.), 책 제목", "level": "확인"}],
        "학위논문": [
            {"require": r"(?i)(dissertation|thesis)|학위논문|박사|석사", "message": "학위 구분 표기가 필요합니다: [Doctoral dissertation, 대학명]", "level": "확인"}],
        "웹자료": [{"require": r"https?://", "message": "URL이 필요합니다", "level": "확인"}],
        "학회발표": [
            {"require": r"(?i)conference|symposium|proceedings|workshop|학술대회|심포지엄|학술발표|워크숍", "message": "학술대회명이 필요합니다", "level": "확인"}],
        "단행본": [
            {"forbid": r"[,.]\s*\d+\s*(?:\(\s*[\w\-]+\s*\))?\s*,\s*[A-Za-z]?\d+\s*[-–—]\s*[A-Za-z]?\d+",
             "message": "권(호)·쪽이 있어 학술지 논문일 수 있습니다. 유형을 확인하세요", "level": "확인"},
            {"forbid": r"(?:^|[\s.])(?:서울|부산|대구|대전|광주|인천|울산|세종|수원|성남|창원|청주|전주|제주|New York|London|Boston|Oxford|Cambridge|Berlin|Chicago)\s*(?:,\s*[A-Z]{2})?\s*:\s*\S",
             "message": "APA 7에서는 출판지를 쓰지 않습니다 (예: 서울: 출판사 → 출판사)", "level": "확인"}],
    },
    "check_citation_style": True,
    "conjunction_rule": "apa",
    "citation_order": "alphabetical",
    "citation_checks": [
        {"pattern": r"[A-Za-z가-힣.]\s+(?:(?:18|19|20)\d{2}[a-z]?|n\.d\.)\s*(?:[;)]|$)",
         "message": "저자와 연도 사이에 쉼표가 필요합니다 (APA 7)"},
    ],
    "exclude_authors": ["in", "of", "for", "the", "and", "on", "at", "from", "since", "until", "during",
                        "korea", "china", "japan", "asia", "europe", "january", "february", "march",
                        "april", "may", "june", "july", "august", "september", "october", "november",
                        "december"],
    "exclude_korean_words": ["야생동식물", "식물", "동물"],
    "reference_headings": ["참고문헌", "참고 문헌", "인용문헌", "References", "REFERENCES",
                           "Literature Cited", "Literature cited"],
    "stop_headings": ["감사의 글", "부록", "Acknowledgments", "Acknowledgements"],
    "exclude_field_location_date": True,
    "exclude_statistical_period": True,
    "exclude_full_date": True,
    "exclude_patterns": [
        {"label": "난수 시드 코드", "pattern": r"^\s*set\s*\.\s*seed\s+\d+\s*$"},
        {"label": "좌표", "pattern": r"\d+(?:\.\d+)?\s*°\s*[NSEW]"},
        {"label": "개인 교신", "pattern": r"\bpers\.?\s*comm\b|personal\s+communication|개인\s*교신"},
        {"label": "그림 범례의 월·연도",
         "pattern": r"(?:\b(?:January|February|March|April|June|July|August|September|October|November|December)|:\s*May)\b,?\s*(?:18|19|20)\d{2}\s*$"},
        {"label": "관찰·약어 설명", "pattern": r"\b(?:pers\.?\s*obs\.?|hereafter|hereinafter)\b"},
    ],
    "extra_citation_patterns": [],
    "et_al_min_authors": 3,
    "flag_ambiguous_et_al": True,
    "check_reference_order": True,
    "check_reference_format": True,
    "require_final_period": True,
    "reference_checks": [
        {"field": "full", "pattern": r"\bdoi\s*:", "unless": r"\bhttps?://doi\.org/10\.",
         "message": "구형 DOI 표기 가능성: https://doi.org/ 형식 확인"},
        {"field": "author", "pattern": r"(?:^|,\s*(?:&\s*)?)[A-ZÀ-Þ][\w'’\-]+\s+[A-Z]\.\s*(?:[A-Z]\.\s*)*(?=[,&]|$)",
         "message": "저자 표기가 '성, 이니셜' 형식이 아닙니다 (예: Cho, C. U.)"},
        {"field": "author", "pattern": r"\bet\s+al\.?\b",
         "message": "참고문헌 저자 목록의 et al. 사용 여부 확인 (APA 7판은 최대 20명 표기)"},
        {"field": "full", "pattern": r"\s{2,}", "message": "연속 공백 확인"},
    ],
}


RULES = dict(DEFAULT_RULES)


def styles_dir() -> Path:
    base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
    return base / "styles"


def ensure_styles() -> None:
    """exe 로 실행할 때, 내장된 양식 파일 중 styles 폴더에 없는 것을 꺼내 둡니다 (지워도 다시 생깁니다)."""
    bundle = Path(getattr(sys, "_MEIPASS", "")) / "styles"
    if not getattr(sys, "frozen", False) or not bundle.is_dir():
        return
    try:
        styles_dir().mkdir(parents=True, exist_ok=True)
        for source in bundle.glob("*.json"):
            target = styles_dir() / source.name
            if not target.exists():
                shutil.copyfile(source, target)
    except OSError:
        pass  # 쓰기 권한이 없는 폴더면 건너뜀


def default_rules_path() -> Path:
    return styles_dir() / RULES_FILE


def ensure_rules_file(path: Path) -> Path:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(DEFAULT_RULES, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_rules(path=None):
    """규칙 파일을 읽어 적용합니다. 빠진 항목은 기본값을 씁니다."""
    path = Path(path) if path else ensure_rules_file(default_rules_path())
    try:
        user = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"규칙 파일을 읽지 못했습니다: {path}\n{exc}") from exc
    if "apa_checks" in user:  # v4 규칙 파일 호환
        user["reference_checks"] = user.pop("apa_checks")
    if isinstance(user.get("korean_surname_only"), bool):  # 이전 규칙 파일 호환
        user["korean_surname_only"] = "allow" if user["korean_surname_only"] else "off"
    unknown = [k for k in user if k not in DEFAULT_RULES]
    if unknown:
        raise ValueError(f"규칙 파일에 알 수 없는 항목이 있습니다: {', '.join(unknown)}")
    for key, value in user.items():
        if type(value) is not type(DEFAULT_RULES[key]):
            raise ValueError(f"규칙 '{key}' 의 값 형식이 기본값과 다릅니다.")
    rules = {**DEFAULT_RULES, **user}
    for key in ("exclude_patterns", "extra_citation_patterns", "reference_checks", "citation_checks"):
        for number, rule in enumerate(rules[key], 1):
            try:
                compiled = re.compile(rule["pattern"])
                if rule.get("unless"):
                    re.compile(rule["unless"])
                if key == "extra_citation_patterns":
                    if not {"author", "year"} <= set(compiled.groupindex):
                        raise ValueError("(?P<author>) 와 (?P<year>) 가 필요합니다")
                elif not rule["label" if key == "exclude_patterns" else "message"]:
                    raise ValueError("설명이 비어 있습니다")
            except (KeyError, TypeError, ValueError, re.error) as exc:
                raise ValueError(f"{key} {number}번째 규칙 오류: {exc}") from exc
    for key, allowed in (("citation_mode", ("author_year", "numeric")),
                         ("author_format", ("apa", "harvard", "chicago", "cse")),
                         ("order_method", ("apa", "author_year", "appearance")),
                         ("korean_surname_only", ("off", "allow", "warn")),
                         ("conjunction_rule", ("apa", "any")),
                         ("citation_order", ("alphabetical", "chronological", "none"))):
        if rules[key] not in allowed:
            raise ValueError(f"'{key}' 는 {', '.join(allowed)} 중 하나여야 합니다.")
    for kind, rules_list in rules["type_checks"].items():
        for number, rule in enumerate(rules_list, 1):
            try:
                if ("require" in rule) == ("forbid" in rule) or not rule.get("message"):
                    raise ValueError("require 또는 forbid 중 하나와 message 가 필요합니다")
                re.compile(rule.get("require") or rule["forbid"])
            except (TypeError, ValueError, re.error, AttributeError) as exc:
                raise ValueError(f"type_checks '{kind}' {number}번째 규칙 오류: {exc}") from exc
    for key in ("reference_start_pattern", "numeric_citation_pattern"):
        try:
            compiled = re.compile(rules[key])
        except re.error as exc:
            raise ValueError(f"{key} 오류: {exc}") from exc
        if key == "numeric_citation_pattern" and compiled.groups < 1:
            raise ValueError("numeric_citation_pattern 에는 번호를 잡는 괄호 그룹이 필요합니다.")
    RULES.clear()
    RULES.update(rules)
