import os
import sys
import json
import shlex
import socket
import base64
import argparse
import tkinter as tk
import xml.etree.ElementTree as ET
from datetime import datetime
from tkinter.scrolledtext import ScrolledText

APP_NAME = "Эмулятор"
#pst


def ensure_parent_dir(path: str):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
#Базовый класс
class VfsNode:
    def __init__(self, name: str):
        self.name = name
# Класс файла
class VfsFile(VfsNode):
    def __init__(self, name: str, content: bytes):
        super().__init__(name)
        self.content = content  # уже декодированные bytes
# Класс директории
class VfsDir(VfsNode):
    def __init__(self, name: str):
        super().__init__(name)
        self.children = {}  # name -> VfsDir|VfsFile

    def add(self, node: VfsNode):
        self.children[node.name] = node

    def get(self, name: str):
        return self.children.get(name)

class Vfs:
    def __init__(self, root: VfsDir):
        self.root = root

    @staticmethod
    def from_xml_file(path: str) -> "Vfs":
        if not os.path.isfile(path):
            raise FileNotFoundError(f"VFS XML не найден: {path}")
        try:
            tree = ET.parse(path)
            root_elem = tree.getroot()
        except ET.ParseError as e:
            raise ValueError(f"Некорректный XML: {e}")

        # ищем корневую директорию
        dir_elem = None
        if root_elem.tag == "dir":
            dir_elem = root_elem
        elif root_elem.tag == "vfs":
            # ожидаем child <dir name="/">
            for ch in root_elem:
                if ch.tag == "dir":
                    dir_elem = ch
                    break
        if dir_elem is None:
            raise ValueError("В XML не найден корневой <dir>")

        root_dir = Vfs._parse_dir(dir_elem)
        return Vfs(root_dir)

    @staticmethod
    def _parse_dir(elem: ET.Element) -> VfsDir:
        name = elem.attrib.get("name", "")
        d = VfsDir(name or "/")
        for ch in elem:
            if ch.tag == "dir":
                d.add(Vfs._parse_dir(ch))
            elif ch.tag == "file":
                fname = ch.attrib.get("name")
                enc = ch.attrib.get("encoding", "utf-8")
                text = (ch.text or "").strip()
                if enc.lower() == "base64":
                    try:
                        content = base64.b64decode(text) if text else b""
                    except Exception as e:
                        raise ValueError(f"file '{fname}': ошибка base64: {e}")
                else:
                    # по умолчанию хранить как текст в указанной кодировке
                    content = (text or "").encode(enc, errors="replace")
                d.add(VfsFile(fname, content))
            else:
                pass
        return d

    #Навигация
    def resolve(self, cwd: str, path: str) -> VfsNode | None:
        if not path:
            return None
        # ~ -> корень
        if path.startswith("~"):
            path = "/" + path[1:].lstrip("/")
        # абсолютный
        if path.startswith("/"):
            parts = [p for p in path.split("/") if p]
            node = self.root
        else:
            # относительный: собираем от cwd
            start = cwd if cwd.startswith("/") else "/"
            parts = [p for p in (start + "/" + path).split("/") if p]
            node = self.root

        cur = node
        for part in parts:
            if part == ".":
                continue
            if part == "..":
                pass
        # сворачиваем точки/две точки
        collapsed = []
        for p in parts:
            if p == ".":
                continue
            elif p == "..":
                if collapsed:
                    collapsed.pop()
            else:
                collapsed.append(p)

        cur = self.root
        for part in collapsed:
            if not isinstance(cur, VfsDir):
                return None
            cur = cur.get(part)
            if cur is None:
                return None
        return cur

    def listdir(self, node: VfsNode) -> list[str]:
        if isinstance(node, VfsDir):
            return sorted(node.children.keys())
        return []

class ShellGUI(tk.Tk):
    def __init__(self, config):
        super().__init__()
        self.config_map = config
        self.username = os.getenv("USER") or os.getenv("USERNAME") or "user"
        self.hostname = socket.gethostname() or "host"

        self.title(f"{APP_NAME} - [{self.username}@{self.hostname}]")
        self.output = ScrolledText(self, wrap="word", height=20, width=80, state="disabled")
        self.output.pack(fill="both", expand=True, padx=8, pady=(8, 4))

        self.input = tk.Entry(self)
        self.input.pack(fill="x", padx=8, pady=(0, 8))
        self.input.bind("<Return>", self.on_enter)

        # состояние оболочки
        self.cwd = "/"  # в VFS корень
        self.vfs: Vfs | None = None

        # отладочно печатаем параметры
        self.print_line("Параметры запуска:")
        for k, v in self.config_map.items():
            self.print_line(f"  {k} = {v}")
        self.print_line("")
        self.print_line("Команды: ls, cd, conf-dump, vfs-reload, exit.")
        self.show_prompt()

        # пробуем загрузить VFS
        vpath = self.config_map.get("vfs")
        if vpath:
            self._try_load_vfs(vpath)

        # если дан стартовый скрипт — выполним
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

    #Логирование
    def log_event(self, raw_line, ok=True, error=None):
        log_path = self.config_map.get("log")
        if not log_path:
            return
        ensure_parent_dir(log_path)
        event = {
            "user": self.username,
            "time": datetime.now().isoformat(),
            "host": self.hostname,
            "input": raw_line,
            "ok": bool(ok),
            "error": str(error) if error else None
        }
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(event, ensure_ascii=False) + "\n")
        except OSError as e:
            self.print_line(f"[лог] ошибка записи: {e}")


    def _try_load_vfs(self, xml_path: str):
        try:
            v = Vfs.from_xml_file(xml_path)
            self.vfs = v
            self.cwd = "/"  # при загрузке возвращаемся в корень VFS
            self.print_line(f"[VFS] загружен: {xml_path}")
            return True
        except Exception as e:
            self.vfs = None
            self.print_line(f"[VFS] ошибка загрузки '{xml_path}': {e}")
            return False


    def execute_line(self, line: str, echo: bool = False):
        if echo:
            self.print_line(f"{self.prompt()} {line}")

        try:
            expanded = os.path.expandvars(line).replace("\\", "/")
            args = shlex.split(expanded)
            if not args:
                self.log_event(line, ok=True)
                return True

            cmd, *rest = args

            if cmd == "exit":
                self.print_line("Выход из эмулятора.")
                self.log_event(line, ok=True)
                self.after(100, self.destroy)
                return True

            elif cmd == "conf-dump":
                for k, v in self.config_map.items():
                    self.print_line(f"{k}={v}")
                self.log_event(line, ok=True)
                return True

            elif cmd == "vfs-reload":
                if not rest:
                    self.print_line("Использование: vfs-reload <path.xml>")
                    self.log_event(line, ok=False, error="no path")
                    return False
                ok = self._try_load_vfs(rest[0])
                self.log_event(line, ok=ok, error=None if ok else "load error")
                return ok

            elif cmd == "cd":
                if not rest:
                    self.print_line("cd: укажите путь")
                    self.log_event(line, ok=False, error="no path")
                    return False
                if self.vfs is None:
                    # без VFS — заглушка, как на этапе 1–2
                    self.print_line(f"[ЗАГЛУШКА] cd args={rest}")
                    self.log_event(line, ok=True)
                    return True
                node = self.vfs.resolve(self.cwd, rest[0])
                if node is None or not isinstance(node, VfsDir):
                    self.print_line(f"cd: нет такой директории: {rest[0]}")
                    self.log_event(line, ok=False, error="no such dir")
                    return False
                # обновляем cwd: нормализованный путь
                self.cwd = normalize_path(self.cwd, rest[0])
                if not self.cwd.startswith("/"):
                    self.cwd = "/" + self.cwd.lstrip("/")
                self.log_event(line, ok=True)
                return True

            elif cmd == "ls":
                target = rest[0] if rest else "."
                if self.vfs is None:
                    self.print_line(f"[ЗАГЛУШКА] ls args={rest}")
                    self.log_event(line, ok=True)
                    return True
                node = self.vfs.resolve(self.cwd, target if target != "." else self.cwd)
                if node is None:
                    self.print_line(f"ls: нет такого пути: {target}")
                    self.log_event(line, ok=False, error="no such path")
                    return False
                if isinstance(node, VfsFile):
                    self.print_line(target)
                    self.log_event(line, ok=True)
                    return True
                # директория
                names = self.vfs.listdir(node)
                self.print_line("\n".join(names))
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

    #Ввод
    def on_enter(self, event=None):
        line = self.input.get()
        self.input.delete(0, "end")
        self.execute_line(line, echo=True)
        if self.winfo_exists():
            self.show_prompt()

    #Выполнение стартового скрипта
    def run_script(self, script_path: str):
        try:
            with open(script_path, "r", encoding="utf-8") as f:
                for raw in f:
                    line = raw.strip()
                    if not line:
                        continue
                    ok = self.execute_line(line, echo=True)
                    if not ok:
                        self.print_line("Ошибка в скрипте: выполнение остановлено.")
                        break
        except Exception as e:
            self.print_line(f"Не удалось выполнить скрипт '{script_path}': {e}")

#Утилиты путей для cwd
def normalize_path(cwd: str, path: str) -> str:
    # "~" -> "/"
    if path.startswith("~"):
        path = "/" + path[1:].lstrip("/")
    # абсолютный
    if path.startswith("/"):
        base_parts = []
        parts = [p for p in path.split("/") if p]
    else:
        base = cwd if cwd.startswith("/") else "/"
        base_parts = [p for p in base.split("/") if p]
        parts = [p for p in path.split("/") if p]
    for p in parts:
        if p == ".":
            continue
        elif p == "..":
            if base_parts:
                base_parts.pop()
        else:
            base_parts.append(p)
    return "/" + "/".join(base_parts)

def parse_args():
    p = argparse.ArgumentParser(description="Эмулятор (вариант 8) — Этап 3 (VFS)")
    p.add_argument("--vfs",   required=False, help="Путь к VFS XML (можно не указывать)")
    p.add_argument("--log",   required=True,  help="Путь к лог-файлу JSONL")
    p.add_argument("--script",               help="Путь к стартовому скрипту")
    return p.parse_args()

if __name__ == "__main__":
    args = parse_args()
    config = {"vfs": args.vfs, "log": args.log, "script": args.script}
    app = ShellGUI(config)
    app.mainloop()
