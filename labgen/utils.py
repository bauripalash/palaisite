from pathlib import Path
import shutil


def check_git() -> str:
    git = shutil.which("git")
    if git is None:
        raise RuntimeError(
            "Git executable not found. Please make sure git is available"
        )
    return git


def safepath(base: Path, relative: str | Path) -> Path:
    relative = Path(relative)

    if relative.is_absolute():
        raise ValueError(f"Expected relative path, got '{relative}'")

    base = base.resolve()
    target = (base / relative).resolve()

    if not target.is_relative_to(base):
        raise ValueError(
            f"'{relative}' path escapes the base directory '{base}'"
        )

    return target
