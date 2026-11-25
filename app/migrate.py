"""Apply numbered migrations/*.sql once each, in order."""
import pathlib
import sys

from app.db import connect

MIGRATIONS = pathlib.Path(__file__).resolve().parent.parent / "migrations"


def migrate(url: str | None = None) -> list[str]:
    applied = []
    with connect(url) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations "
                     "(version TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
        done = {r["version"] for r in conn.execute("SELECT version FROM schema_migrations")}
        for path in sorted(MIGRATIONS.glob("*.sql")):
            if path.name in done:
                continue
            conn.execute(path.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (path.name,))
            applied.append(path.name)
    return applied


if __name__ == "__main__":
    names = migrate()
    print("applied:", names or "nothing new")
    sys.exit(0)
