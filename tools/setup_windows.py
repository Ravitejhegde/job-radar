"""One-time Windows setup: desktop + Start menu icon, unblock files, fix the .env name, check AI.

Run by double-clicking "Setup Job Radar (run once).bat", or:
    uv run python -m tools.setup_windows
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ICON = ROOT / "webapp" / "icon.ico"
NAME = "Job Radar"


def desktop_dir() -> Path:
    """The real Desktop, also when OneDrive moved it."""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion"
                            r"\Explorer\User Shell Folders") as k:
            p = Path(os.path.expandvars(winreg.QueryValueEx(k, "Desktop")[0]))
            if p.is_dir():
                return p
    except OSError:
        pass
    for p in (Path.home() / "OneDrive" / "Desktop", Path.home() / "Desktop"):
        if p.is_dir():
            return p
    return Path.home() / "Desktop"


def start_menu_dir() -> Path:
    return Path(os.environ.get("APPDATA", Path.home())) / "Microsoft/Windows/Start Menu/Programs"


def launcher() -> tuple[str, str]:
    """Target and arguments. uv.exe already runs on this PC, so start through it."""
    uv = shutil.which("uv") or str(Path.home() / ".local" / "bin" / "uv.exe")
    if Path(uv).exists():
        return uv, "run python -m webapp"
    comspec = os.environ.get("COMSPEC", r"C:\Windows\System32\cmd.exe")
    return comspec, f'/c ""{ROOT / "Start Job Radar.bat"}""'


def _ps_quote(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def make_lnk(where: Path) -> bool:
    target, args = launcher()
    where.parent.mkdir(parents=True, exist_ok=True)
    script = (
        f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({_ps_quote(str(where))});"
        f"$s.TargetPath={_ps_quote(target)};$s.Arguments={_ps_quote(args)};"
        f"$s.WorkingDirectory={_ps_quote(str(ROOT))};$s.IconLocation={_ps_quote(str(ICON))};"
        f"$s.WindowStyle=7;$s.Description='Open Job Radar';$s.Save()"
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                       check=True, capture_output=True, timeout=60)
        return where.exists()
    except (OSError, subprocess.SubprocessError):
        return False


def make_url_shortcut(where: Path) -> None:
    """Fallback when PowerShell may not create .lnk files: an internet shortcut to the .bat."""
    bat = (ROOT / "Start Job Radar.bat").as_uri()
    where.write_text(f"[InternetShortcut]\nURL={bat}\nIconFile={ICON}\nIconIndex=0\n",
                     encoding="utf-8")


def unblock(root: Path) -> int:
    """Remove the 'downloaded from the internet' mark so Windows does not warn on every start."""
    n = 0
    for p in root.rglob("*"):
        if ".venv" in p.parts or not p.is_file():
            continue
        try:
            os.remove(f"{p}:Zone.Identifier")
            n += 1
        except OSError:
            pass
    return n


def fix_env(root: Path) -> str:
    env = root / ".env"
    if env.exists():
        return "found .env"
    for alt in (".env.txt", "env", "env.txt", ".env.env"):
        if (root / alt).exists():
            (root / alt).rename(env)
            return f"renamed {alt} to .env"
    for old in (root.parent / ".env", root.parent.parent / "job-radar-v3" / "job-radar" / ".env"):
        if old.exists():
            shutil.copy2(old, env)
            return f"copied .env from {old.parent}"
    shutil.copy2(root / ".env.example", env)
    return "created .env from .env.example: open it and add OPENROUTER_API_KEY=your-key"


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")  # old consoles cannot print Kannada
    if os.name != "nt":
        print("This setup is for Windows.")
        sys.exit(1)
    print("Job Radar setup")
    print(f"  folder: {ROOT}")
    print(f"  unblocked {unblock(ROOT)} files")
    print(f"  .env: {fix_env(ROOT)}")

    from radar import envfile

    d = envfile.diagnose(ROOT)
    print(f"  AI key: {'found ' + d['key_hint'] if d['key_found'] else 'NOT found'}")
    for p in d["problems"]:
        print(f"    - {p}")

    for folder in (desktop_dir(), start_menu_dir()):
        lnk = folder / f"{NAME}.lnk"
        if make_lnk(lnk):
            print(f"  icon created: {lnk}")
        else:
            url = folder / f"{NAME}.url"
            make_url_shortcut(url)
            print(f"  icon created (simple shortcut): {url}")
    print()
    print("Done. Double-click 'Job Radar' on your Desktop to open the app.")
    print("ಮುಗಿಯಿತು. ಡೆಸ್ಕ್‌ಟಾಪ್‌ನಲ್ಲಿರುವ 'Job Radar' ಐಕಾನ್ ಮೇಲೆ ಡಬಲ್-ಕ್ಲಿಕ್ ಮಾಡಿ.")


if __name__ == "__main__":
    main()
