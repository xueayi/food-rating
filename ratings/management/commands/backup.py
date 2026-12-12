"""Daily SQLite snapshots with a shared store of immutable, UUID-named photos."""

import os
import shutil
import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils.timezone import localdate


def snapshot(source, dest):
    with (
        closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as live,
        closing(sqlite3.connect(dest)) as out,
    ):
        live.backup(out, pages=256)
        if out.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise CommandError("数据库完整性检查失败")
        return {
            name
            for row in out.execute("SELECT full, thumb FROM ratings_ratingimage")
            for name in row
        }


def backup(data, root, today):
    root.mkdir(exist_ok=True, parents=True)
    temp = root / ".pending.sqlite3"
    files = snapshot(data / "db.sqlite3", temp)
    for name in files:
        dest = root / "media" / name
        if not dest.exists():
            dest.parent.mkdir(exist_ok=True, parents=True)
            partial = dest.with_suffix(".partial")
            shutil.copyfile(data / "media" / name, partial)
            partial.replace(dest)
    target = root / f"food-{today.isoformat()}.sqlite3"
    temp.replace(target)
    cutoff = (today - timedelta(days=29)).isoformat()
    for old in root.glob("food-????-??-??.sqlite3"):
        if old.name[5:15] < cutoff:
            old.unlink()
    return target


class Command(BaseCommand):
    help = "备份 SQLite 并增量保存配图"

    def handle(self, **options):
        root = Path(os.environ.get("BACKUP_DIR", settings.DATA_DIR / "backups"))
        path = backup(settings.DATA_DIR, root, localdate())
        self.stdout.write(f"备份完成：{path}")
