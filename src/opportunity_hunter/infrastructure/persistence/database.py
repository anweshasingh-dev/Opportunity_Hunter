"""Connection lifecycle and ordered schema migration management."""

import sqlite3
from contextlib import contextmanager
from importlib.resources import files
from pathlib import Path
from collections.abc import Generator, Iterator


class Database:
    """Each transaction owns one connection; repositories share that transaction."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if str(path) == ":memory:":
            raise ValueError("use a temporary SQLite file; connections are transaction-scoped")

    @contextmanager  # ty: ignore[deprecated]
    def transaction(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        migrations = files("opportunity_hunter.infrastructure.persistence").joinpath("migrations")
        scripts = sorted(
            (item for item in migrations.iterdir() if item.name.endswith(".sql")),
            key=lambda item: item.name,
        )
        with self.transaction() as connection:
            current = connection.execute("PRAGMA user_version").fetchone()[0]
            latest = max((int(item.name.split("_", 1)[0]) for item in scripts), default=0)
            if current > latest:
                raise RuntimeError("database schema is newer than this application")
            for script in scripts:
                version = int(script.name.split("_", 1)[0])
                if version > current:
                    connection.executescript(
                        f"BEGIN IMMEDIATE;\n{script.read_text(encoding='utf-8')}\n"
                        f"PRAGMA user_version = {version};\nCOMMIT;"
                    )

    @contextmanager
    def readonly(self) -> Generator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
        finally:
            connection.close()
