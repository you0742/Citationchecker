"""실행: python run.py  (화면) / python run.py 논문.hwpx -o 결과.xlsx --style apa7"""
import sys
import traceback
from pathlib import Path


def show_error(text):
    """exe(창 모드)에서는 콘솔이 없으므로 오류를 창과 파일로 남깁니다."""
    base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    try:
        (base / "CitationChecker_error.log").write_text(text, encoding="utf-8")
    except OSError:
        pass
    try:
        import tkinter
        from tkinter import messagebox
        root = tkinter.Tk()
        root.withdraw()
        messagebox.showerror("문헌 인용 점검기 - 오류", text[-1500:])
        root.destroy()
    except Exception:
        print(text, file=sys.stderr)


if __name__ == "__main__":
    try:
        from citation_checker.__main__ import main
        main()
    except SystemExit:
        raise
    except Exception:
        show_error(traceback.format_exc())
        sys.exit(1)
