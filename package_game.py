"""Build the private Windows edition. Never publish the generated EXE."""
import os
import subprocess
import tempfile
from pathlib import Path

import PyInstaller.__main__
from dotenv import dotenv_values

root = Path(__file__).resolve().parent
os.chdir(root)
settings = dotenv_values(root / ".env")
keys = ("DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL", "DEEPSEEK_MODEL")
if not all(settings.get(k) for k in keys):
    raise SystemExit("Missing DeepSeek configuration in .env")
if settings["DEEPSEEK_BASE_URL"].rstrip("/") != "https://maas.whu.edu.cn/v1":
    raise SystemExit("Unexpected model endpoint")
subprocess.run(["npm.cmd", "--prefix", "frontend", "run", "build"], check=True)
with tempfile.TemporaryDirectory() as folder:
    config = {k: settings[k] for k in keys}
    Path(folder, "bundled_settings.py").write_text("SETTINGS = " + repr(config), encoding="utf-8")
    PyInstaller.__main__.run([
        "--onefile", "--clean", "--noconfirm", "--name", "弈境五子棋",
        "--distpath", "release", "--workpath", str(Path(folder, "work")),
        "--specpath", folder, "--paths", folder,
        "--add-data", str(root / "frontend/dist") + ";frontend/dist",
        "--collect-submodules", "uvicorn", "--log-level", "WARN",
        str(root / "desktop.py"),
    ])
