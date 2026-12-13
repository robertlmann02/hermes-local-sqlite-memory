"""Explicit, atomic installation of the complete Hermes Local Mann Memory plugin package.

This module never changes provider configuration or starts/restarts Hermes.
"""
from __future__ import annotations

import argparse
import ast
import fcntl
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import uuid


def _package_files(source: Path) -> list[Path]:
    files = []
    for path in source.rglob("*"):
        if "__pycache__" in path.parts:
            continue
        if path.is_symlink():
            raise ValueError("Plugin source must not contain symbolic links")
        if path.is_file() and (path.suffix in {".py", ".yaml"} or path.name == "LICENSE"):
            if path.suffix == ".py":
                ast.parse(path.read_text(encoding="utf-8"), filename=path.name)
            files.append(path.relative_to(source))
    if not {Path("__init__.py"), Path("cli.py"), Path("plugin.yaml"), Path("LICENSE")}.issubset(files):
        raise ValueError("Plugin package is incomplete")
    return sorted(files)


def _validate_stage(stage: Path) -> None:
    script = '''import importlib.util,sys
from pathlib import Path
root=Path(sys.argv[1]); name="_mann_memory_install_check"
spec=importlib.util.spec_from_file_location(name,root/"__init__.py",submodule_search_locations=[str(root)])
module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module)
provider=module.LocalSQLiteMemoryProvider()
assert provider.name=="mann_memory"
assert len(provider.get_tool_schemas())==9
assert not getattr(provider,"_initialized",False)
'''
    with tempfile.TemporaryDirectory(prefix=".mann-memory-check-", dir=stage.parent) as home:
        env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": home,
               "HERMES_HOME": str(Path(home) / "hermes"), "TMPDIR": home,
               "PYTHONDONTWRITEBYTECODE": "1", "HERMES_DISABLE_LAZY_INSTALLS": "1"}
        result = subprocess.run([sys.executable, "-B", "-c", script, str(stage)],
                                env=env, cwd=home, capture_output=True, timeout=30)
        if result.returncode:
            raise ValueError("Staged plugin import or schema validation failed")


def install_plugin(home: Path, *, apply: bool = False, source: Path | None = None) -> dict:
    """Install code only; preserve the previous plugin as a private rollback copy."""
    home = Path(home).expanduser().resolve()
    source = Path(source or Path(__file__).parent).resolve()
    files = _package_files(source)
    plugins = home / "plugins"
    target = plugins / "mann_memory"
    if plugins.is_symlink() or target.is_symlink():
        raise ValueError("Plugin destination must not be a symbolic link")
    result = {"applied": False, "target": str(target), "files": [str(p) for p in files],
              "configuration_changed": False, "services_restarted": False}
    if not apply:
        return result
    plugins.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock_path = plugins / ".mann-memory-install.lock"
    flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
    lock_fd = os.open(lock_path, flags, 0o600)
    stage = None
    backup = None
    promoted = False
    try:
        info = os.fstat(lock_fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
            raise ValueError("Unsafe installation lock")
        os.fchmod(lock_fd, 0o600)
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("Another plugin installation is active") from error
        if target.is_symlink() or (target.exists() and not target.is_dir()):
            raise ValueError("Unsafe existing plugin destination")
        stage = Path(tempfile.mkdtemp(prefix=".mann-memory-stage-", dir=plugins))
        for relative in files:
            output = stage / relative
            output.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            shutil.copyfile(source / relative, output)
            output.chmod(0o600)
        _validate_stage(stage)
        if target.exists():
            backup = plugins / (".mann_memory.backup-" + uuid.uuid4().hex)
            os.replace(target, backup)
            backup.chmod(0o700)
        try:
            os.replace(stage, target)
            promoted = True
        except BaseException:
            if backup is not None and not target.exists():
                os.replace(backup, target)
            raise
        result.update(applied=True, backup=str(backup) if backup is not None else None)
        return result
    finally:
        if stage is not None and not promoted and stage.exists():
            shutil.rmtree(stage)
        os.close(lock_fd)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Install the complete Hermes Local Mann Memory plugin without changing configuration or restarting services")
    parser.add_argument("--home", type=Path, default=Path(os.environ.get("HERMES_HOME", str(Path.home() / ".hermes"))),
                        help="Explicit target Hermes home")
    parser.add_argument("--apply", action="store_true", help="Apply the code update after reviewing the dry-run; arrange restart separately")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(install_plugin(args.home, apply=args.apply), indent=2))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError):
        print("Plugin installation failed validation or could not be completed safely.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
