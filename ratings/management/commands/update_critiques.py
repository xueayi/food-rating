from collections import Counter

from django.core.management.base import BaseCommand

from ratings.critics import refresh
from ratings.model_client import ModelError, load_config
from ratings.models import Restaurant


class Command(BaseCommand):
    help = "按上海时间每周检查每家餐厅的俳句锐评"

    def add_arguments(self, parser):
        parser.add_argument("--shop", type=int)

    def handle(self, **options):
        config = load_config()
        if not config["enabled"]:
            return
        shops = Restaurant.objects.all().order_by("pk")
        if options["shop"]:
            shops = shops.filter(pk=options["shop"])
        counts = Counter()
        for shop in shops:
            try:
                counts[refresh(config, shop)] += 1
            except ModelError as exc:
                self.stderr.write(f"店铺 #{shop.pk}：{exc}")
                counts["failed"] += 1
        self.stdout.write(str(dict(counts)))
