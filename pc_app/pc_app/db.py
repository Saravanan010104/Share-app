from __future__ import annotations

from datetime import datetime
from pathlib import Path

from peewee import (
    Model,
    SqliteDatabase,
    AutoField,
    CharField,
    IntegerField,
    DateTimeField,
)

from .config import DATA_DIR

DB_PATH = Path(DATA_DIR) / "history.sqlite3"
db = SqliteDatabase(DB_PATH)


class BaseModel(Model):
    class Meta:
        database = db


class TransferHistory(BaseModel):
    id = AutoField()
    device_name = CharField()
    device_os = CharField()
    direction = CharField()  # "send" or "receive"
    file_name = CharField()
    file_size = IntegerField()
    status = CharField()  # pending, in_progress, completed, failed
    started_at = DateTimeField(default=datetime.utcnow)
    finished_at = DateTimeField(null=True)
    speed_mbps = CharField(null=True)


def init_db() -> None:
    db.connect(reuse_if_open=True)
    db.create_tables([TransferHistory])
