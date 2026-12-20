"""Records a finished backup so the status page can show it.

Called by deploy/self-hosted/backup.sh inside the backend container:

    python -m app.core.backup_record --size 123456 --database yes
"""

import argparse
import sys

from app.core.database import SessionLocal
from app.services.instance_status import record_backup


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point.

    Args:
        argv (list[str] | None, optional): Arguments, defaults to the process arguments.

    Returns:
        int: Process exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, required=True, help="Backup size in bytes")
    parser.add_argument(
        "--database", choices=["yes", "no"], required=True, help="Database included"
    )
    args = parser.parse_args(argv)
    with SessionLocal() as db:
        record_backup(db, size=args.size, database=args.database == "yes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
