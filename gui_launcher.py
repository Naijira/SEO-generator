"""
TORUS SEO — пульт управления
=============================
Окно с настройками (модель Groq, тестовый режим) и кнопками
запуска генераторов. Все настройки сохраняются в config.json,
который читают seo_auto.py и content_generator.py.

Запуск: pythonw gui_launcher.py (без окна консоли)
        или python gui_launcher.py (с консолью, для отладки)
"""

import os
import json
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, scrolledtext

CONFIG_FILE = "config.json"
SCRIPT_DIR  = os.path.dirname(os.path.abspath(__file__))

GROQ_MODELS = [
    "openai/gpt-oss-120b",      # рекомендует Groq взамен ллама-3.3-70b, вдвое больше дневной лимит токенов
    "openai/gpt-oss-20b",       # рекомендует Groq взамен llama-3.1-8b, быстрый и дешёвый
    "llama-3.3-70b-versatile",  # деприкейтнут 17.06.2026, ещё работает но скоро отключат
    "llama-3.1-8b-instant",     # деприкейтнут 17.06.2026, ещё работает но скоро отключат
]
# Исключены из списка: mixtral-8x7b-32768 и gemma2-9b-it —
# обе уже полностью сняты Groq (decommissioned), выбрать их нельзя.

DEFAULT_CONFIG = {
    "groq_model": "openai/gpt-oss-120b",
    "test_mode": True,
    "resume_mode": False,
    "delay_seconds": 1.0
}


def load_config() -> dict:
    path = os.path.join(SCRIPT_DIR, CONFIG_FILE)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return {**DEFAULT_CONFIG, **json.load(f)}
    return dict(DEFAULT_CONFIG)


def save_config(cfg: dict):
    path = os.path.join(SCRIPT_DIR, CONFIG_FILE)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


class TorusGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("TORUS SEO — пульт управления")
        self.root.geometry("640x520")
        self.root.configure(bg="#1e1e1e")
        self.proc = None

        self.cfg = load_config()
        self._build_ui()

    # ------------------------------------------------------------
    # UI
    # ------------------------------------------------------------
    def _build_ui(self):
        pad = {"padx": 12, "pady": 6}

        title = tk.Label(
            self.root, text="TORUS SEO — пульт управления",
            font=("Segoe UI", 14, "bold"), bg="#1e1e1e", fg="white"
        )
        title.pack(anchor="w", **pad)

        # ---------- Настройки ----------
        settings_frame = tk.LabelFrame(
            self.root, text="Настройки", bg="#1e1e1e", fg="white",
            font=("Segoe UI", 10, "bold")
        )
        settings_frame.pack(fill="x", **pad)

        # Модель Groq
        tk.Label(settings_frame, text="Модель Groq:", bg="#1e1e1e", fg="white")\
            .grid(row=0, column=0, sticky="w", padx=8, pady=8)

        self.model_var = tk.StringVar(value=self.cfg["groq_model"])
        model_dropdown = ttk.Combobox(
            settings_frame, textvariable=self.model_var,
            values=GROQ_MODELS, state="readonly", width=30
        )
        model_dropdown.grid(row=0, column=1, sticky="w", padx=8, pady=8)
        model_dropdown.bind("<<ComboboxSelected>>", lambda e: self._save())

        # Тестовый режим
        # Режимы тест/резюме взаимоисключающие
        self.test_var = tk.BooleanVar(value=self.cfg["test_mode"])
        test_check = tk.Checkbutton(
            settings_frame, text="Тестовый режим (только первые 3 проекта)",
            variable=self.test_var, bg="#1e1e1e", fg="white",
            selectcolor="#333333", activebackground="#1e1e1e",
            activeforeground="white", command=self._on_test_toggle
        )
        test_check.grid(row=1, column=0, columnspan=2, sticky="w", padx=8, pady=4)

        # Режим резюме
        self.resume_var = tk.BooleanVar(value=self.cfg["resume_mode"])
        resume_check = tk.Checkbutton(
            settings_frame, text="Резюме (пропустить уже готовые проекты)",
            variable=self.resume_var, bg="#1e1e1e", fg="white",
            selectcolor="#333333", activebackground="#1e1e1e",
            activeforeground="white", command=self._on_resume_toggle
        )
        resume_check.grid(row=2, column=0, columnspan=2, sticky="w", padx=8, pady=4)

        # ---------- Кнопки запуска ----------
        run_frame = tk.LabelFrame(
            self.root, text="Запуск", bg="#1e1e1e", fg="white",
            font=("Segoe UI", 10, "bold")
        )
        run_frame.pack(fill="x", **pad)

        btn_style = {"font": ("Segoe UI", 10), "width": 28, "height": 2}

        self.btn_seo = tk.Button(
            run_frame, text="Запустить SEO-генератор\n(title, meta, keywords)",
            bg="#2d6a4f", fg="white", **btn_style,
            command=lambda: self._run_script("seo_auto.py")
        )
        self.btn_seo.grid(row=0, column=0, padx=10, pady=10)

        self.btn_content = tk.Button(
            run_frame, text="Запустить контент-генератор\n(H1, H2-H3, FAQ)",
            bg="#1d3557", fg="white", **btn_style,
            command=lambda: self._run_script("content_generator.py")
        )
        self.btn_content.grid(row=0, column=1, padx=10, pady=10)

        self.btn_stop = tk.Button(
            run_frame, text="Остановить",
            bg="#9d0208", fg="white", font=("Segoe UI", 10), width=58,
            command=self._stop_script, state="disabled"
        )
        self.btn_stop.grid(row=1, column=0, columnspan=2, padx=10, pady=(0, 10))

        # ---------- Лог ----------
        log_frame = tk.LabelFrame(
            self.root, text="Журнал выполнения", bg="#1e1e1e", fg="white",
            font=("Segoe UI", 10, "bold")
        )
        log_frame.pack(fill="both", expand=True, **pad)

        self.log = scrolledtext.ScrolledText(
            log_frame, bg="#111111", fg="#d0d0d0",
            font=("Consolas", 9), wrap="word"
        )
        self.log.pack(fill="both", expand=True, padx=6, pady=6)

        self._log(f"Готов. Папка: {SCRIPT_DIR}")
        self._log(f"Настройки загружены из {CONFIG_FILE}")

    # ------------------------------------------------------------
    # Логика
    # ------------------------------------------------------------
    def _on_test_toggle(self):
        if self.test_var.get():
            self.resume_var.set(False)
        self._save()

    def _on_resume_toggle(self):
        if self.resume_var.get():
            self.test_var.set(False)
        self._save()

    def _save(self):
        self.cfg["groq_model"]   = self.model_var.get()
        self.cfg["test_mode"]    = self.test_var.get()
        self.cfg["resume_mode"]  = self.resume_var.get()
        save_config(self.cfg)
        self._log(f"Настройки сохранены: модель={self.cfg['groq_model']}, "
                   f"тест={self.cfg['test_mode']}, резюме={self.cfg['resume_mode']}")

    def _log(self, text: str):
        self.log.insert("end", text + "\n")
        self.log.see("end")

    def _run_script(self, script_name: str):
        if self.proc is not None:
            self._log("Сначала останови текущий процесс.")
            return

        script_path = os.path.join(SCRIPT_DIR, script_name)
        if not os.path.exists(script_path):
            self._log(f"ОШИБКА: файл {script_name} не найден в папке {SCRIPT_DIR}")
            return

        # Проверка API-ключа
        if not os.environ.get("GROQ_API_KEY"):
            self._log("ОШИБКА: переменная GROQ_API_KEY не установлена.")
            self._log('Установи в PowerShell: $env:GROQ_API_KEY = "gsk_..."')
            self._log("Потом перезапусти этот пульт из того же окна PowerShell.")
            return

        self._log(f"\n>>> Запуск {script_name} ...")
        self.btn_seo.config(state="disabled")
        self.btn_content.config(state="disabled")
        self.btn_stop.config(state="normal")

        thread = threading.Thread(target=self._stream_output, args=(script_path,))
        thread.daemon = True
        thread.start()

    def _stream_output(self, script_path: str):
        # На Windows подавить открытие отдельного окна консоли
        creationflags = 0
        startupinfo = None
        if os.name == "nt":
            creationflags = subprocess.CREATE_NO_WINDOW
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

        # флаг -u — отключает буферизацию вывода, иначе всё
        # печатается одним блоком в конце выполнения
        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"

        self.proc = subprocess.Popen(
            ["python", "-u", script_path],
            cwd=SCRIPT_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
            creationflags=creationflags,
            startupinfo=startupinfo
        )

        for line in self.proc.stdout:
            self.root.after(0, self._log, line.rstrip())

        self.proc.wait()
        self.root.after(0, self._on_finished)

    def _on_finished(self):
        self._log(">>> Завершено.\n")
        self.proc = None
        self.btn_seo.config(state="normal")
        self.btn_content.config(state="normal")
        self.btn_stop.config(state="disabled")

    def _stop_script(self):
        if self.proc is not None:
            self.proc.terminate()
            self._log(">>> Остановлено пользователем.")
            self.proc = None
            self.btn_seo.config(state="normal")
            self.btn_content.config(state="normal")
            self.btn_stop.config(state="disabled")


if __name__ == "__main__":
    root = tk.Tk()
    app = TorusGUI(root)
    root.mainloop()
