"""Install a synthetic statement and the configuration consumed by the lab 1 app."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def install_once(path: Path, contents: bytes) -> None:
    # Publish a complete file atomically, retaining data from earlier runs.
    with NamedTemporaryFile(dir=path.parent, delete=False) as pending:
        temporary = Path(pending.name)
    try:
        temporary.write_bytes(contents)
        try:
            os.link(temporary, path)
        except FileExistsError:
            print(f"Preserved {path}")
        else:
            print(f"Created {path}")
    finally:
        temporary.unlink()


if __name__ == "__main__":
    config = Path(os.environ["FINANCE_DASHBOARD_CONFIG"])
    statement = config.with_name("statement.csv")
    fixture = Path(__file__).with_name("statement.csv")
    install_once(statement, fixture.read_bytes())
    settings = {"statement_path": str(statement)}
    install_once(config, (json.dumps(settings, indent=2) + "\n").encode())
