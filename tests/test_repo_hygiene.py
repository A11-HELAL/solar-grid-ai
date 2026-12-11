"""Repository hygiene, encoding, and packaging metadata regression tests."""

from pathlib import Path
import re
import subprocess
import tomllib


HYGIENE_SUFFIXES = {".md", ".py", ".sql", ".yml", ".yaml", ".toml", ".json"}
ALLOWED_CONTROL_BYTES = {9, 10, 13}  # \t, \n, \r


def _repo_checked_files(repo_root: Path) -> list[Path]:
    """Return tracked and non-ignored repository files matching audited extensions."""
    if (repo_root / ".git").exists():
        raw_paths = subprocess.check_output(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=repo_root,
            text=True,
        ).splitlines()
        candidates = [repo_root / rel for rel in raw_paths]
    else:
        candidates = list(repo_root.rglob("*"))

    return sorted(
        path
        for path in candidates
        if path.is_file()
        and (path.suffix.lower() in HYGIENE_SUFFIXES or path.name == ".gitignore")
    )


def test_tracked_text_files_have_no_utf8_bom_or_control_bytes(repo_root: Path) -> None:
    """Assert zero UTF-8 BOMs and zero illegal control characters across repo source/doc files."""
    files = _repo_checked_files(repo_root)
    assert files, "Expected tracked repository files to inspect"

    bom_violations: list[str] = []
    ctrl_violations: list[str] = []
    for path in files:
        data = path.read_bytes()
        rel = path.relative_to(repo_root).as_posix()
        if data.startswith(b"\xef\xbb\xbf"):
            bom_violations.append(rel)
        bad_bytes = [
            f"offset={idx}:0x{byte:02x}"
            for idx, byte in enumerate(data)
            if byte < 0x20 and byte not in ALLOWED_CONTROL_BYTES
        ]
        if bad_bytes:
            ctrl_violations.append(f"{rel} ({', '.join(bad_bytes[:5])})")

    assert not bom_violations, f"UTF-8 BOM detected in: {bom_violations}"
    assert not ctrl_violations, f"Illegal control bytes detected in: {ctrl_violations}"


def test_solar_core_pyproject_declares_required_runtime_dependencies(repo_root: Path) -> None:
    """Assert packages/solar_core/pyproject.toml declares pyyaml, numpy, pandas, and pvlib."""
    pyproject_path = repo_root / "packages" / "solar_core" / "pyproject.toml"
    manifest = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    deps = manifest.get("project", {}).get("dependencies", [])
    declared = {
        re.split(r"[<>=\s\[;!~]", str(dep).strip(), maxsplit=1)[0].lower().replace("_", "-")
        for dep in deps
    }
    required = {"pyyaml", "numpy", "pandas", "pvlib"}
    assert required <= declared, f"Missing dependencies in solar_core pyproject.toml: {required - declared}"
