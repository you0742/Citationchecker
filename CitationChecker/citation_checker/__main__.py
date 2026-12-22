"""명령줄 진입점."""
import argparse
from pathlib import Path

from .config import default_rules_path, ensure_rules_file, ensure_styles, styles_dir
from .pipeline import run_check


def main():
    ensure_styles()
    parser = argparse.ArgumentParser(description="문서 본문 내주와 참고문헌 대조 도구")
    parser.add_argument("input", nargs="?", help="분석할 .hwpx, .docx 또는 .pdf 파일 (생략하면 GUI 실행)")
    parser.add_argument("-o", "--output", help="결과 Excel 파일 경로")
    parser.add_argument("--style", help="styles 폴더의 양식 이름 (예: cse_name_year, vancouver)")
    parser.add_argument("--rules", help="규칙 JSON 파일 (생략하면 styles/apa7.json)")
    parser.add_argument("--types", help="참고문헌 유형 파일(.xlsx). 주면 유형별 점검 결과를 17_유형별 점검 시트에 추가")
    parser.add_argument("--references", help="참고문헌만 담긴 별도 .hwpx/.docx/.pdf 파일")
    parser.add_argument("--no-gui", action="store_true", help="파일 경로 인수 기반 CLI 모드")
    parser.add_argument("--no-parenthetical", action="store_true", help="괄호형 내주 추출 제외")
    parser.add_argument("--no-narrative", action="store_true", help="서술형 내주 추출 제외")
    args = parser.parse_args()

    if not args.no_gui and not args.input:
        try:
            ensure_rules_file(default_rules_path())
        except OSError:
            pass  # 쓰기 권한이 없으면 점검할 때 안내
        from .gui import launch_gui  # 화면이 필요할 때만 tkinter 를 불러옴
        launch_gui()
        return
    if not args.input:
        parser.error("CLI 모드에서는 입력 HWPX 파일 경로가 필요합니다.")
    supported = {".docx", ".hwpx", ".pdf"}
    input_path = Path(args.input).expanduser()
    if not input_path.exists() or input_path.suffix.lower() not in supported:
        parser.error(f"지원 입력 파일(.hwpx/.docx/.pdf)을 찾을 수 없습니다: {input_path}")
    reference_path = Path(args.references).expanduser() if args.references else None
    if reference_path and (not reference_path.exists() or reference_path.suffix.lower() not in supported):
        parser.error(f"참고문헌 파일(.hwpx/.docx/.pdf)을 찾을 수 없습니다: {reference_path}")
    output_path = Path(args.output) if args.output else input_path.with_name(input_path.stem + "_인용참고문헌_점검.xlsx")
    result = run_check(input_path, output_path, include_parenthetical=not args.no_parenthetical,
                       include_narrative=not args.no_narrative, reference_path=reference_path,
                       types_path=Path(args.types).expanduser() if args.types else None,
                       rules_path=args.rules or (styles_dir() / f"{args.style}.json" if args.style else None))
    print("점검이 완료되었습니다.")
    print(f"본문 문단 수: {result['body_paragraphs']}")
    print(f"본문 내주 추출 수: {result['citations']}")
    print(f"참고문헌 항목 추출 수: {result['references']}")
    print(f"결과 파일: {result['output'].resolve()}")


if __name__ == "__main__":
    main()
