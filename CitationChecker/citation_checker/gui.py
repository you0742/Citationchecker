"""화면(Tkinter)."""
import json
import os
import subprocess
import threading
import time
import tkinter
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import APP_NAME, AUTHOR
from .config import default_rules_path, ensure_rules_file, styles_dir
from .pipeline import run_check


def type_note(result):
    """완료 창에 덧붙일 참고문헌 유형 안내."""
    note = ""
    if result.get("types_file"):
        note += f"\n\n유형 목록(확인 후 '유형 파일'로 사용):\n{result['types_file']}"
        if result.get("type_unconfirmed"):
            note += f"\n직접 고를 항목: {result['type_unconfirmed']}건 (노란색)"
    if result.get("type_issues") is not None:
        note += f"\n유형별 점검: {result['type_issues']}건 (17_유형별 점검 시트)"
    return note


def launch_gui():
    root = tkinter.Tk()
    root.title(APP_NAME)
    root.geometry("780x650")
    root.minsize(680, 620)
    input_var = tkinter.StringVar()
    reference_var = tkinter.StringVar()
    output_var = tkinter.StringVar()
    status_var = tkinter.StringVar(value="입력 파일을 선택하면 결과 저장 위치를 같은 폴더로 자동 지정합니다.")

    outer = ttk.Frame(root, padding=20)
    outer.pack(fill="both", expand=True)
    ttk.Label(outer, text=APP_NAME, font=("맑은 고딕", 16, "bold")).pack(anchor="w", pady=(0, 8))
    ttk.Label(outer, text="파일을 선택한 뒤 점검을 시작하세요. 새 입력 파일을 고르면 저장 경로도 자동으로 갱신됩니다.", wraplength=700).pack(anchor="w", pady=(0, 18))

    fields = ttk.Frame(outer)
    fields.pack(fill="x")

    def add_row(row, label, variable, command, button_text):
        ttk.Label(fields, text=label).grid(row=row, column=0, sticky="w", pady=7)
        ttk.Entry(fields, textvariable=variable).grid(row=row, column=1, sticky="ew", padx=10, pady=7)
        ttk.Button(fields, text=button_text, command=command).grid(row=row, column=2, pady=7)

    fields.columnconfigure(1, weight=1)

    def default_output(*_):
        source = Path(input_var.get().strip().strip('"'))
        if source.suffix.lower() in (".hwpx", ".docx", ".pdf"):
            output_var.set(str(source.parent / source.stem / (source.stem + "_인용참고문헌_점검.xlsx")))
        else:
            output_var.set("")

    input_var.trace_add("write", default_output)

    def choose_input():
        path = filedialog.askopenfilename(title="논문 파일 선택", filetypes=[("지원 문서", "*.hwpx *.docx *.pdf"), ("모든 파일", "*.*")])
        if path:
            input_var.set(path)

    def choose_reference():
        path = filedialog.askopenfilename(title="참고문헌 파일 선택", filetypes=[("지원 문서", "*.hwpx *.docx *.pdf"), ("모든 파일", "*.*")])
        if path:
            reference_var.set(path)

    def choose_output():
        output_path = Path(output_var.get()) if output_var.get() else None
        path = filedialog.asksaveasfilename(title="결과 Excel 저장", defaultextension=".xlsx", filetypes=[("Excel 파일", "*.xlsx")], initialdir=str(output_path.parent) if output_path else None, initialfile=output_path.name if output_path else "인용참고문헌_점검.xlsx")
        if path:
            output_var.set(path)

    add_row(0, "논문 파일", input_var, choose_input, "찾아보기...")
    add_row(1, "참고문헌 파일 (선택)", reference_var, choose_reference, "찾아보기...")
    add_row(2, "결과 Excel", output_var, choose_output, "저장 위치...")

    rules_var = tkinter.StringVar(value=str(default_rules_path()))
    styles = {}
    for path in sorted(styles_dir().glob("*.json")):
        try:
            name = json.loads(path.read_text(encoding="utf-8-sig")).get("style_name", path.stem)
        except (OSError, ValueError):
            name = path.stem
        styles[name] = str(path)
    style_var = tkinter.StringVar(value="APA 7")

    def pick_style(_event=None):
        rules_var.set(styles[style_var.get()])

    ttk.Label(fields, text="인용 양식").grid(row=3, column=0, sticky="w", pady=7)
    box_style = ttk.Combobox(fields, textvariable=style_var, values=list(styles), state="readonly")
    box_style.grid(row=3, column=1, sticky="ew", padx=10, pady=7)
    box_style.bind("<<ComboboxSelected>>", pick_style)

    def choose_rules():
        path = filedialog.askopenfilename(title="규칙 파일 선택", filetypes=[("규칙 파일", "*.json")])
        if path:
            rules_var.set(path)
            style_var.set("사용자 파일")

    def edit_rules():
        try:
            path = Path(rules_var.get())
            if path == default_rules_path():
                ensure_rules_file(path)
            if os.name == "nt":
                subprocess.Popen(["notepad.exe", str(path)])
            else:
                messagebox.showinfo("규칙 파일", str(path), parent=root)
        except OSError as exc:
            messagebox.showerror("규칙 파일", str(exc), parent=root)

    types_var = tkinter.StringVar()

    def choose_types():
        path = filedialog.askopenfilename(title="참고문헌 유형 파일 선택", filetypes=[("유형 파일", "*.xlsx")])
        if path:
            types_var.set(path)

    add_row(4, "규칙 파일", rules_var, choose_rules, "선택...")
    add_row(5, "유형 파일 (선택)", types_var, choose_types, "선택...")
    ttk.Button(fields, text="편집", command=edit_rules).grid(row=4, column=3, padx=(6, 0))

    options = ttk.Frame(outer)
    options.pack(fill="x", pady=(10, 0))
    paren_var = tkinter.BooleanVar(value=True)
    narr_var = tkinter.BooleanVar(value=True)
    ttk.Label(options, text="점검할 내주 형식").pack(side="left")
    ttk.Checkbutton(options, text="괄호형 (Kim, 2020)", variable=paren_var).pack(side="left", padx=10)
    ttk.Checkbutton(options, text="서술형 Kim (2020)", variable=narr_var).pack(side="left")

    controls = ttk.Frame(outer)
    controls.pack(fill="x", pady=(20, 8))

    def reset_fields():
        input_var.set("")
        reference_var.set("")
        output_var.set("")
        status_var.set("입력값과 저장 경로를 초기화했습니다.")

    def start_check():
        if not input_var.get().strip():
            messagebox.showwarning("파일 필요", "먼저 논문 파일을 선택하세요.", parent=root)
            return
        if not output_var.get().strip():
            source = Path(input_var.get())
            result_dir = source.parent / source.stem
            output_var.set(str(result_dir / (source.stem + "_인용참고문헌_점검.xlsx")))
        if not (paren_var.get() or narr_var.get()):
            messagebox.showwarning("내주 설정", "내주 형식을 하나 이상 선택하세요.", parent=root)
            return
        target = Path(output_var.get())
        if target.exists():  # 기존 결과는 덮어쓰지 않는다
            target = target.with_name(f"{target.stem}_{time.strftime('%Y%m%d_%H%M%S')}.xlsx")
        args = (input_var.get().strip().strip('"'), str(target), paren_var.get(), narr_var.get(),
                reference_var.get() or None, rules_var.get().strip() or None, types_var.get().strip() or None)
        box = {}

        def work():
            try:
                box["result"] = run_check(*args)
            except Exception as exc:
                box["error"] = exc

        worker = threading.Thread(target=work, daemon=True)

        def poll():
            if worker.is_alive():
                root.after(100, poll)
                return
            progress.stop()
            run_button.configure(state="normal")
            if "error" in box:
                exc = box["error"]
                text = ("파일에 접근할 수 없습니다. 결과 Excel이 열려 있으면 닫고 다시 실행하세요.\n\n"
                        f"{exc}") if isinstance(exc, PermissionError) else str(exc)
                status_var.set("점검 중 오류가 발생했습니다.")
                messagebox.showerror("점검 오류", text, parent=root)
                return
            result = box["result"]
            status_var.set(f"완료: {result['output']}")
            open_button.configure(state="normal")
            last["folder"] = Path(result["output"]).parent
            messagebox.showinfo("점검 완료", f"본문 내주: {result['citations']}건\n참고문헌: {result['references']}건\n해석 실패 문헌: {result['failed']}건\n\n결과 파일:\n{result['output']}" + type_note(result), parent=root)

        run_button.configure(state="disabled")
        status_var.set("파일을 분석하고 중간 결과와 Excel 보고서를 저장하고 있습니다...")
        progress.start(10)
        worker.start()
        poll()

    last = {}

    def open_folder():
        if hasattr(os, "startfile"):
            os.startfile(last["folder"])

    ttk.Button(controls, text="입력값 초기화", command=reset_fields).pack(side="left")
    run_button = ttk.Button(controls, text="점검 및 Excel 생성", command=start_check)
    run_button.pack(side="right")
    open_button = ttk.Button(controls, text="결과 폴더 열기", command=open_folder, state="disabled")
    open_button.pack(side="right", padx=8)
    progress = ttk.Progressbar(outer, mode="indeterminate")
    progress.pack(fill="x")
    ttk.Label(outer, textvariable=status_var, wraplength=700).pack(anchor="w", pady=(12, 0))
    ttk.Label(outer, text=f"제작: {AUTHOR}", foreground="#777777").pack(side="bottom", anchor="e")
    root.mainloop()
