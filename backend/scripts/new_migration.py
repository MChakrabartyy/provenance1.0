"""Write a migration for changes in tables.py. Run from backend/:  python -m scripts.new_migration "what changed" """

import sys

from alembic import command
from alembic.config import Config

from unsum import db

if __name__ == "__main__":
    engine = db.connect("sqlite://")
    config = Config()
    config.set_main_option("script_location", str(db.MIGRATIONS))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        if any((db.MIGRATIONS / "versions").glob("*.py")):
            command.upgrade(config, "head")
        command.revision(config, sys.argv[1], autogenerate=True, rev_id=sys.argv[2] if len(sys.argv) > 2 else None)
