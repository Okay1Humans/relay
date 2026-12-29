"""python -m relay.report: adoption numbers, with test challenges kept separate."""
from . import db
from .metrics import adoption


def main() -> None:
    pool = db.open_pool(db.database_url())
    try:
        db.migrate(pool)
        with pool.connection() as conn:
            result = adoption(conn)
    finally:
        pool.close()
        db.stop_dev_server()
    print(f"{'':26}{'real':>8}{'test':>8}")
    for key, value in result["real"].items():
        cells = ["-" if v is None else v for v in (value, result["test"][key])]
        print(f"{key:26}{cells[0]:>8}{cells[1]:>8}")


if __name__ == "__main__":
    main()
