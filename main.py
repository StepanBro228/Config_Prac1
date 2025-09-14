import os
import sys
import json
import shlex
import socket
import argparse
import tkinter as tk
from datetime import datetime
from tkinter.scrolledtext import ScrolledText

# python main.py --vfs ./vfs --log ./logs/run.jsonl --script ./scripts/start.txt
#python main.py --vfs ./vfs --log ./logs/run.jsonl


APP_NAME = "Эмулятор"

def ensure_parent_dir(path: str):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)

class ShellGUI(tk.Tk):
    def __init__(self, config):
        super().__init__()
        self.config_map = config
        self.username = os.getenv("USER") or os.getenv("USERNAME") or "user"
        self.hostname = socket.gethostname() or "host"

        # заголовок окна
        self.title(f"{APP_NAME} - [{self.username}@{self.hostname}]")

        self.output = ScrolledText(self, wrap="word", height=20, width=80, state="disabled")
        self.output.pack(fill="both", expand=True, padx=8, pady=(8, 4))

        self.input = tk.Entry(self)
        self.input.pack(fill="x", padx=8, pady=(0, 8))
        self.input.bind("<Return>", self.on_enter)

        self.cwd = "~"  #PWD для прототипа

        # Отладочный вывод параметров
        self.print_line("Параметры запуска:")
        for k, v in self.config_map.items():
            self.print_line(f"  {k} = {v}")
        self.print_line("")
        self.print_line("Доступно: ls, cd, conf-dump, exit.")
        self.show_prompt()

        #Если есть скрипт, то выполняем его
        if self.config_map.get("script"):
            self.run_script(self.config_map["script"])

    def show_prompt(self):
        self.print_text(f"{self.prompt()} ")

    def prompt(self):
        return f"{self.username}@{self.hostname}:{self.cwd}$"

    def print_text(self, text):
        self.output.configure(state="normal")
        self.output.insert("end", text)
        self.output.see("end")
        self.output.configure(state="disabled")

    def print_line(self, text=""):
        self.print_text(text + "\n")

    #Логирование в JSON
    def log_event(self, raw_line, ok=True, error=None):
        log_path = self.config_map.get("log")
        if not log_path:
            return
        ensure_parent_dir(log_path)
        event = {
            "user": self.username,                 # имя пользователя (требование)
            "time": datetime.now().isoformat(),    # дата/время (требование)
            "host": self.hostname,
            "input": raw_line,
            "ok": bool(ok),
            "error": str(error) if error else None
        }
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")

    # ---------- выполнение одной командной строки ----------
    def execute_line(self, line: str, echo: bool = False):
        if echo:
            self.print_line(f"{self.prompt()} {line}")

        try:
            # раскрытие любых переменных окружения ОС
            expanded = os.path.expandvars(line).replace("\\", "/")

            # корректная обработка кавычек/пробелов
            args = shlex.split(expanded)
            if not args:
                self.log_event(line, ok=True)
                return True

            cmd, *rest = args

            if cmd == "exit":
                self.print_line("Выход из эмулятора.")
                self.log_event(line, ok=True)
                self.after(150, self.destroy)
                return True

            elif cmd in ("ls", "cd"):
                self.print_line(f" {cmd} args={rest}")
                if cmd == "cd" and rest:
                    self.cwd = rest[0]
                self.log_event(line, ok=True)
                return True

            elif cmd == "conf-dump":   #Команда вывода параметров
                for k, v in self.config_map.items():
                    self.print_line(f"{k}={v}")
                self.log_event(line, ok=True)
                return True

            else:
                msg = f"Ошибка: неизвестная команда '{cmd}'"
                self.print_line(msg)
                self.log_event(line, ok=False, error=msg)
                return False

        except Exception as e:
            self.print_line(f"Ошибка выполнения: {e}")
            self.log_event(line, ok=False, error=e)
            return False

    #Ввод из GUI
    def on_enter(self, event=None):
        line = self.input.get()
        self.input.delete(0, "end")
        ok = self.execute_line(line, echo=False)
        if self.winfo_exists():
            self.show_prompt()

    # Выполнение стартового скрипта
    def run_script(self, script_path: str):
        try:
            with open(script_path, "r", encoding="utf-8") as f:
                for raw in f:
                    line = raw.strip()
                    if not line:
                        continue
                    ok = self.execute_line(line, echo= True)
                    if not ok:  # остановка при первой ошибке
                        self.print_line("Ошибка в скрипте: выполнение остановлено.")
                        break
        except Exception as e:
            # Ошибка чтения/пути
            self.print_line(f"Не удалось выполнить скрипт '{script_path}': {e}")

def parse_args():
    p = argparse.ArgumentParser(description="Эмулятор (вариант 8) — Этап 2")
    p.add_argument("--vfs",   required=True, help="Путь к физическому расположению VFS")
    p.add_argument("--log",   required=True, help="Путь к лог-файлу JSON (по строке на событие)")
    p.add_argument("--script",            help="Путь к стартовому скрипту")
    return p.parse_args()

if __name__ == "__main__":
    args = parse_args()
    config = {"vfs": args.vfs, "log": args.log, "script": args.script}
    app = ShellGUI(config)
    app.mainloop()
