"""The examples as the tests find them: each example a directory of its own (examples/GROUP/NAME/),
its main program named after it (NAME/NAME.lp, else .pl), its helpers beside it."""
from pathlib import Path


def _ok(p: Path, folder: Path) -> bool:
    return not any(part.startswith(".") or part == "__pycache__" for part in p.relative_to(folder).parts)


def mains(folder: Path, suffixes=(".lp", ".pl")) -> list[str]:
    """The examples' main programs in a group, as DIR/FILE (relative to the group's folder)."""
    out = []
    for d in sorted(p for p in folder.iterdir() if p.is_dir() and _ok(p, folder)):
        for ext in suffixes:
            if (d / (d.name + ext)).is_file():
                out.append(f"{d.name}/{d.name}{ext}")
                break
    return out


def programs(folder: Path, suffixes=(".lp", ".pl")) -> list[str]:
    """Every program file of a group's examples (helpers too), as DIR/FILE."""
    return sorted(p.relative_to(folder).as_posix() for p in folder.glob("*/*")
                  if p.is_file() and p.suffix in suffixes and _ok(p, folder))
