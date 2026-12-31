"""Backup and restore of both stores together (BR11.10).

The service must be stopped: this program takes the same lock, so nothing changes meanwhile.
The file holds private data. It stays on this PC, outside Git.

    python -m fairshare.record_store.backup backup /backups/today.json
    python -m fairshare.record_store.backup restore /backups/today.json
"""

import json
import os
import sys
from pathlib import Path
from typing import Any

from fairshare.model import ENTITIES, MAY_BE_MISSING, SCHEMA_VERSION, Charge
from fairshare.record_store import RecordStore, StoreError, open_record_store
from fairshare.record_store.base import from_row, to_row
from fairshare.settings import SettingMissing, load_store_settings


class BackupProblem(Exception):
    """The backup or restore stopped. The message holds no stored value."""


def summary(store: RecordStore) -> dict[str, Any]:
    """What is compared after a restore: records per table, and the total of the charges."""
    return {
        "records": {entity.__name__: len(store.find(entity)) for entity in ENTITIES},
        "chargeTotal": sum(charge.amount for charge in store.find(Charge)),
    }


def backup(store: RecordStore, path: Path) -> dict[str, Any]:
    if path.exists():
        raise BackupProblem("This backup file already exists; choose another name.")
    with store.one_change():
        content = {
            "schemaVersion": SCHEMA_VERSION,
            "summary": summary(store),
            "tables": {e.__name__: [to_row(r) for r in store.find(e)] for e in ENTITIES},
        }
    unfinished = path.with_name(path.name + ".unfinished")
    with unfinished.open("w", encoding="utf-8") as file:
        json.dump(content, file, ensure_ascii=False)
        file.flush()
        os.fsync(file.fileno())
    unfinished.replace(path)
    return content["summary"]


def restore(store: RecordStore, path: Path) -> dict[str, Any]:
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
        version = content["schemaVersion"]
        # Before the tables: a backup of piece 1 is complete, but it belongs to other tables.
        if version != SCHEMA_VERSION:
            raise BackupProblem(
                "This backup was made by another version of FairShare and cannot be restored here. "
                "A backup of piece 1 fits only piece 1 (see docs/running-fairshare.md)."
            )
        # Only the five tables of the full version may be missing; they start empty (BR20.1, before BR16.3).
        tables = {entity.__name__: [] for entity in MAY_BE_MISSING} | content["tables"]
        counts = {entity.__name__: 0 for entity in MAY_BE_MISSING} | content["summary"]["records"]
        rows = {entity: tables[entity.__name__] for entity in ENTITIES}
        expected = {**content["summary"], "records": counts}
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise BackupProblem("This file is not a complete backup.") from error
    records = [from_row(entity, row) for entity in ENTITIES for row in rows[entity]]
    with store.one_change():
        filled = [name for name, count in summary(store)["records"].items() if count]
        if filled:
            raise BackupProblem(f"This copy is not empty ({', '.join(filled)}). Nothing was changed.")
        for record in records:
            store.insert_once(record)
        restored = summary(store)
        same = all([to_row(r) for r in store.find(entity)] == rows[entity] for entity in ENTITIES)
    if restored != expected or not same:
        raise BackupProblem("The restored copy differs from the backup. Do not use it; start with a new empty copy.")
    return restored


def main(arguments: list[str]) -> int:
    actions = {"backup": backup, "restore": restore}
    if len(arguments) != 2 or arguments[0] not in actions:
        print("Usage: backup FILE | restore FILE")
        return 2
    try:
        with open_record_store(load_store_settings(os.environ)) as store:
            result = actions[arguments[0]](store, Path(arguments[1]))
    except (BackupProblem, StoreError, SettingMissing, OSError) as error:
        print(f"The {arguments[0]} stopped: {error}")
        return 1
    print(f"The {arguments[0]} is complete: {json.dumps(result)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
