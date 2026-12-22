문헌 인용 점검기 v5
===================
설치   : pip install openpyxl pypdf        (Python 3.10 이상)
실행   : python run.py                                  화면
         python run.py 논문.hwpx -o 결과.xlsx --style cse_name_year

exe 만들기 (Windows)
  1) build_exe.bat 을 더블클릭 -> dist\CitationChecker.exe 가 만들어집니다 (Python 3.10 이상 필요, 처음에는 몇 분 걸림).
  2) 파이썬이 없거나 설치하기 싫으면: 이 폴더를 GitHub 저장소에 올리고 Actions > "Build exe" > Run workflow
     (.github/workflows/build-exe.yml) 로 exe 를 내려받을 수 있습니다.
  3) exe 는 혼자 실행됩니다. 처음 실행하면 옆에 styles 폴더(양식 JSON)가 생기며, 그 파일을 고치면 바로 반영됩니다.
     지워도 다시 생깁니다. 오류가 나면 exe 옆 CitationChecker_error.log 에 내용이 남습니다.
  - 쓰기 권한이 없는 폴더(예: Program Files)에 두면 styles 를 만들 수 없으니 바탕화면이나 문서 폴더에 두세요.
  - 서명하지 않은 exe 는 백신이나 SmartScreen 이 경고할 수 있습니다 (직접 만든 파일이므로 허용하면 됩니다).
  - 검은 창 없이 화면만 뜹니다. 문제를 추적하려면 CitationChecker.spec 의 console=False 를 True 로 바꿔 다시 빌드하세요.

참고문헌 유형 점검 (단행본·학술지·보고서 등)
  1) 점검을 실행하면 결과 Excel 옆에 '..._참고문헌_유형.xlsx' 가 함께 만들어집니다.
     추정 유형과 확신도가 적혀 있고, 확신이 낮은 줄(노란색)은 'G열 유형(선택)'이 비어 있습니다.
  2) G열의 목록에서 유형을 고르거나 틀린 것을 고쳐 저장합니다.
  3) 화면의 '유형 파일' (명령줄은 --types)에 그 파일을 넣고 다시 점검하면 결과 Excel 에
     17_유형별 점검 시트(유형별로 빠진 권·쪽, 출판지, DOI 등)가 추가됩니다.
  - 같은 참고문헌 원문은 이전에 고른 유형이 그대로 쓰이므로, 논문을 고쳐 다시 돌려도 새 항목만 확인하면 됩니다.
  - 유형별 점검 규칙은 styles/*.json 의 type_checks (require=있어야 함, forbid=있으면 안 됨) 에서 고칩니다.
  - 아직 없는 것: docx 이탤릭 위치 점검, 서식을 맞춘 참고문헌 Word/hwpx 출력.

폴더 구조
  run.py                     시작 파일
  CitationChecker.spec, build_exe.bat   exe 빌드 설정
  citation_checker/
    readers.py               문서 읽기 (HWPX/DOCX/PDF → 문단)
    search.py                검색: 본문 내주·참고문헌 항목 찾기 (정규식)
    judge.py                 판별: 일치 여부, 서식, 순서
    numeric.py               번호 방식(Vancouver, IEEE) 검색+판별
    reftypes.py              참고문헌 유형 추정, 유형 파일 내보내기·불러오기, 유형별 점검
    report.py                Excel 보고서
    pipeline.py              실행 순서
    config.py                규칙 파일 읽기와 기본값
    gui.py, __main__.py      화면, 명령줄
  styles/                    양식별 규칙 (JSON)

고치는 곳
  새 내주 형식이 안 잡힘     search.py 또는 styles/*.json 의 extra_citation_patterns
  저자 일치 기준을 바꾸고 싶음  judge.py 의 author_matches
  오탐 단어 제외             styles/*.json 의 exclude_authors
  새 양식 추가               styles/apa7.json 을 복사해 이름과 항목을 고침 -> 화면 목록에 자동 표시

양식 파일의 주요 항목
  citation_mode   author_year(저자-연도) | numeric(번호)
  author_format   apa | harvard | chicago | cse   (참고문헌 저자 표기 해석)
  et_al_min_authors   본문에서 et al. 을 쓰는 저자 수
  order_method    apa | author_year | appearance(번호 방식은 처음 나온 순서)
  citation_checks / reference_checks   {pattern, message} 형식의 서식 점검 추가
  conjunction_rule   apa(괄호 안 &, 문장 속 and) | any(점검 안 함)
  citation_order     괄호 안 나열 순서: alphabetical(한글 가나다 → 영문 ABC, 단독 저자 우선) | chronological | none
  korean_surname_only   (조, 2013) 처럼 성만 쓴 한글 내주: off(불일치로 봄) | allow(일치로 인정) | warn(일치로 인정하고 APA 7 표기를 안내)
  check_citation_style   false 로 두면 내주 표기 점검 전체를 끕니다 (결과의 16_내주 형식 시트)
