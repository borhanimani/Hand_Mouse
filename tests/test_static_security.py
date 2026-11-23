# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Static privacy and security rules, checked on the source code (not a proof about libraries).

They fail if anyone adds network code, a way to save images or video, unsafe deserialization,
shell execution, dynamic code execution, or logging of image/landmark data.
"""

import ast
import pathlib
import unittest

PACKAGE = pathlib.Path(__file__).resolve().parent.parent / "handmouse"

FORBIDDEN_IMPORTS = {
    "socket": {"offline_guard.py"}, "ssl": set(), "urllib": set(), "http": set(), "requests": set(),
    "ftplib": set(), "smtplib": set(), "telnetlib": set(), "xmlrpc": set(), "webbrowser": set(),
    "websocket": set(), "websockets": set(), "aiohttp": set(), "httpx": set(),
    "pickle": set(), "marshal": set(), "shelve": set(), "subprocess": set(), "tempfile": set(),
    "shutil": set(), "multiprocessing": set(), "ctypes": {"elevation.py"},
}
FORBIDDEN_CALLS = {"eval", "exec", "system", "popen", "imwrite", "imencode", "VideoWriter",
                   "write_text", "write_bytes", "mkdir", "makedirs", "unlink", "remove", "rmtree",
                   "FileHandler", "RotatingFileHandler", "urlopen", "Popen"}
SENSITIVE_NAMES = {"frame", "frames", "pose", "hand", "hands", "landmarks", "image", "rgb", "frame_bgr"}
LOG_METHODS = {"debug", "info", "warning", "error", "exception", "critical"}


def sources():
    for path in sorted(PACKAGE.glob("*.py")):
        yield path, ast.parse(path.read_text(encoding="utf-8"))


class StaticSecurityTests(unittest.TestCase):
    def test_no_network_or_unsafe_modules_are_imported(self):
        problems = []
        for path, tree in sources():
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [alias.name.split(".")[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module.split(".")[0]]
                for name in names:
                    if name in FORBIDDEN_IMPORTS and path.name not in FORBIDDEN_IMPORTS[name]:
                        problems.append(f"{path.name}: imports {name}")
        self.assertEqual(problems, [])

    def test_no_calls_that_save_data_run_programs_or_execute_dynamic_code(self):
        problems = []
        for path, tree in sources():
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    func = node.func
                    name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
                    if name in FORBIDDEN_CALLS:
                        problems.append(f"{path.name}:{node.lineno}: calls {name}()")
        self.assertEqual(problems, [])

    def test_files_are_only_ever_opened_for_reading(self):
        problems = []
        for path, tree in sources():
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) == "open":
                    mode = ""
                    if len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
                        mode = str(node.args[1].value)
                    if len(node.args) == 1 and isinstance(node.args[0], ast.Constant) and node.args[0].value != "r":
                        mode = str(node.args[0].value)
                    for keyword in node.keywords:
                        if keyword.arg == "mode" and isinstance(keyword.value, ast.Constant):
                            mode = str(keyword.value.value)
                    if any(flag in mode for flag in "wax+"):
                        problems.append(f"{path.name}:{node.lineno}: opens a file for writing ({mode})")
        self.assertEqual(problems, [])

    def test_logging_never_receives_images_landmarks_or_hands(self):
        problems = []
        for path, tree in sources():
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and node.func.attr in LOG_METHODS and isinstance(node.func.value, ast.Name)
                        and node.func.value.id in {"logger", "log", "logging"}):
                    for argument in node.args:
                        for inner in ast.walk(argument):
                            if isinstance(inner, ast.Name) and inner.id in SENSITIVE_NAMES:
                                problems.append(f"{path.name}:{node.lineno}: logs '{inner.id}'")
        self.assertEqual(problems, [])

    def test_the_scan_really_looks_at_the_source(self):
        names = {path.name for path, _ in sources()}
        self.assertTrue({"app.py", "camera.py", "offline_guard.py", "input_backend.py"} <= names)


if __name__ == "__main__":
    unittest.main()
