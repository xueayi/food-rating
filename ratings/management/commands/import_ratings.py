import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ratings.models import Dish, Rating, Restaurant


def rows(path):
    if path.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook

        book = load_workbook(path, read_only=True, data_only=True)
        try:
            yield from book.active.values
        finally:
            book.close()
    else:
        with path.open(encoding="utf-8-sig", newline="") as f:
            yield from csv.reader(f)


def parse(path):
    source = iter(rows(path))
    header = list(next(source, []))
    if (
        header[:2] != ["商户", "平均分"]
        or header[-1:] != ["备注"]
        or header[2:-1] != ["菜品", "评价"] * ((len(header) - 3) // 2)
    ):
        raise CommandError("需要商户、平均分、重复的菜品/评价列和备注列")
    avoid = False
    seen = set()
    for line, raw in enumerate(source, 2):
        row = [str(v).strip() if v is not None else "" for v in raw]
        if not any(row):
            continue
        if row[0] == "不推荐" and not any(row[1:]):
            avoid = True
            continue
        if len(row) != len(header) or not row[0]:
            raise CommandError(f"第 {line} 行缺商户或列数不符")
        name, avg, note = row[0], row[1], row[-1]
        ratings = []
        try:
            for dish, score in zip(row[2:-1:2], row[3:-1:2]):
                if not (dish or score):
                    continue
                if not dish and not avoid:
                    raise ValueError
                value = Decimal(score)
                if not 0 <= value <= 10 or value != value.quantize(Decimal("0.1")):
                    raise ValueError
                if (name, dish) in seen:
                    raise CommandError(f"第 {line} 行重复评价 {name} {dish}")
                seen.add((name, dish))
                ratings.append((dish, value))
            if not ratings:
                raise ValueError
            if avg and abs(
                sum(s for _, s in ratings) / len(ratings) - Decimal(avg)
            ) > Decimal("0.000001"):
                raise CommandError(f"第 {line} 行 {name} 平均分校验失败")
        except (InvalidOperation, ValueError):
            raise CommandError(f"第 {line} 行菜品或分数无效") from None
        yield name, ratings, note, avoid, bool(avg)


class Command(BaseCommand):
    help = "从横向主观评分表导入餐厅和评价，默认仅预演"

    def add_arguments(self, parser):
        parser.add_argument("file", type=Path)
        parser.add_argument("--user", required=True)
        parser.add_argument("--apply", action="store_true")

    def handle(self, **options):
        try:
            user = User.objects.get(username=options["user"])
        except User.DoesNotExist:
            raise CommandError("请先创建指定账号") from None
        records = list(parse(options["file"]))
        stores = dishes = added = skipped = checked = 0
        with transaction.atomic():
            for name, items, note, avoid, verified in records:
                checked += verified
                shop, new = Restaurant.objects.get_or_create(
                    name=name, branch="", kind="company", defaults={"creator": user}
                )
                stores += new
                for dish, score in items:
                    food = None
                    if dish:
                        food, new = Dish.objects.get_or_create(
                            restaurant=shop, name=dish
                        )
                        dishes += new
                    values = {
                        "score": score,
                        "comment": note,
                        "recommend": False if avoid else None,
                    }
                    rating, new = Rating.objects.get_or_create(
                        restaurant=shop, dish=food, user=user, defaults=values
                    )
                    added += new
                    if not new:
                        skipped += 1
                        if any(getattr(rating, k) != v for k, v in values.items()):
                            self.stderr.write(f"保留已有修改：{shop} {dish}")
            if not options["apply"]:
                transaction.set_rollback(True)
        mode = "已导入" if options["apply"] else "预演（未保存）"
        self.stdout.write(
            f"{mode}：餐厅 {stores}，菜品 {dishes}，评价 {added}，跳过 {skipped}，均分核对 {checked}"
        )
