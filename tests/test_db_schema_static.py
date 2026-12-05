from __future__ import annotations

import re
from pathlib import Path

import yaml


EXPECTED_TABLES = {
    "plants",
    "measurements",
    "weather_forecast",
    "predictions",
    "plant_health_daily",
    "alerts",
}


def _uncomment(sql: str) -> str:
    return re.sub(r"--[^\n]*|/\*[\s\S]*?\*/", "", sql)


def test_database_files_and_initialization_order(repo_root: Path) -> None:
    init_dir = repo_root / "db" / "init"
    schema = init_dir / "01_schema.sql"
    seed = init_dir / "02_seed.sql"
    assert schema.is_file()
    assert seed.is_file()
    assert sorted(path.name for path in init_dir.iterdir()).index("01_schema.sql") < sorted(
        path.name for path in init_dir.iterdir()
    ).index("02_seed.sql")
    assert not schema.read_bytes().startswith(b"\xef\xbb\xbf")
    assert not seed.read_bytes().startswith(b"\xef\xbb\xbf")


def test_schema_ddl_invariants(repo_root: Path) -> None:
    init_dir = repo_root / "db" / "init"
    sql_files = sorted(init_dir.glob("*.sql"))
    all_sql = "\n".join(path.read_text(encoding="utf-8") for path in sql_files)
    clean = _uncomment(all_sql)
    tables = re.findall(r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+(\w+)", clean, re.I)
    assert set(tables) == EXPECTED_TABLES
    assert len(re.findall(r"CREATE\s+TABLE\b", clean, re.I)) == 6
    assert not re.search(r"\bmodel_forecast\b", clean, re.I)
    indexes = re.findall(r"CREATE\s+INDEX\s+(.*?);", clean, re.I | re.S)
    assert len(indexes) == 6
    assert all(re.match(r"\s*IF\s+NOT\s+EXISTS\b", index, re.I) for index in indexes)
    assert not re.search(r"\b(?:NOW\s*\(\s*\)|CURRENT_TIMESTAMP|CURRENT_DATE|CURRENT_TIME|LOCALTIMESTAMP)\b", clean, re.I)
    assert not re.search(r"\bDROP\b", clean, re.I)
    assert not re.search(r"\bTIMESTAMP\b(?!TZ)", clean, re.I)
    assert not re.search(r"\bTIMESTAMP\s+WITHOUT\s+TIME\s+ZONE\b", clean, re.I)
    for flag in ("ok", "interpolated", "missing", "fault_suspect", "out_of_range"):
        assert f"'{flag}'" in clean
    assert "'night'" not in clean


def test_compose_and_environment_contract(repo_root: Path) -> None:
    compose = yaml.safe_load((repo_root / "docker-compose.yml").read_text(encoding="utf-8"))
    assert "db" in compose["services"]
    assert compose["services"]["db"]["image"].startswith("postgres:16")
    assert any(
        isinstance(volume, str)
        and volume.startswith("./db/init:/docker-entrypoint-initdb.d")
        for volume in compose["services"]["db"]["volumes"]
    )
    env_text = (repo_root / ".env.example").read_text(encoding="utf-8")
    assert re.search(r"^DATABASE_URL=", env_text, re.M)
