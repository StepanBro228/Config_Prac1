import os
import socket
import shlex
import tkinter as tk
from tkinter.scrolledtext import ScrolledText

APP_NAME = "Эмулятор"

class ShellGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        username = os.getenv("USER") or os.getenv("USERNAME") or "user"
        hostname = socket.gethostname() or "host"
        self.title(f"{APP_NAME} - [{username}@{hostname}]")

        self.output = ScrolledText(self, wrap="word", height=20, width=80, state="disabled")
        self.output.pack(fill="both", expand=True, padx=8, pady=(8, 4))

        self.input = tk.Entry(self)
        self.input.pack(fill="x", padx=8, pady=(0, 8))
        self.input.bind("<Return>", self.on_enter)

        self.cwd = "~"  #  держим текущий каталог
        self.print_line("Добро пожаловать! Введите команды. Доступно: ls, cd, exit.")
        self.show_prompt()

    def show_prompt(self):
        self.print_text(f"{self.prompt()} ")

    def prompt(self):
        return f"$PWD={self.cwd}$"

    def print_text(self, text):
        self.output.configure(state="normal")
        self.output.insert("end", text)
        self.output.see("end")
        self.output.configure(state="disabled")

    def print_line(self, text=""):
        self.print_text(text + "\n")

    def on_enter(self, event=None):
        line = self.input.get()
        self.input.delete(0, "end")

        self.print_line(line)

        try:
            # раскрытие переменных окружения
            expanded = os.path.expandvars(line).replace("\\", "/")

            # разбор аргументов
            args = shlex.split(expanded)
            if not args:
                self.show_prompt()
                return

            cmd, *rest = args

            if cmd == "exit":
                self.print_line("Выход из эмулятора.")
                self.after(150, self.destroy)
                return

            elif cmd == "ls":
                self.print_line(f"{cmd} args={rest}")

            elif cmd == "cd":
                self.print_line(f"{cmd} args={rest}")

            else:
                self.print_line(f"Ошибка: неизвестная команда '{cmd}'")

        except Exception as e:
            self.print_line(f"Ошибка выполнения: {e}")

        self.show_prompt()
if __name__ == "__main__":
    app = ShellGUI()
    app.mainloop()
