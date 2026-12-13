"""Site-wide summaries. Standalone posts never count as ratings."""

from collections import defaultdict
from decimal import Decimal
from statistics import mean, pstdev

from django.db.models import Count, Q

from .catalog import personal_scores
from .models import Rating, Restaurant


def leaderboard():
    rows = list(
        Rating.objects.values("user_id", "user__username")
        .annotate(total=Count("pk"), shops=Count("pk", filter=Q(dish__isnull=True)))
        .order_by("-total", "user__username")
    )
    previous = None
    for index, row in enumerate(rows, 1):
        if row["total"] != previous:
            rank = index
            previous = row["total"]
        row["rank"] = rank
        row["dishes"] = row["total"] - row["shops"]
        row["width"] = 100 * row["total"] / rows[0]["total"]
    return {"members": rows, "total": sum(row["total"] for row in rows)}


PRIOR_WEIGHT = 2


def analysis(is_dish, kind):
    ratings = (
        Rating.objects.select_related("restaurant", "dish")
        .defer("comment", "tags")
        .order_by("pk")
    )
    if kind in dict(Restaurant.TYPES):
        ratings = ratings.filter(restaurant__kind=kind)
    else:
        kind = ""
    if is_dish:
        ratings = ratings.filter(dish__isnull=False)
    groups = defaultdict(list)
    for rating in ratings:
        groups[rating.dish if is_dish else rating.restaurant].append(rating)

    rows = []
    samples = []
    for target, reviews in groups.items():
        values = personal_scores(reviews, is_dish)
        samples.extend(values)
        rows.append(
            {
                "target": target,
                "shop": reviews[0].restaurant,
                "n": len(values),
                "raw": mean(values),
                "spread": pstdev(values) if len(values) > 1 else None,
            }
        )
    baseline = mean(samples) if samples else Decimal(0)
    for row in rows:
        n = row["n"]
        row["adjusted"] = (n * row["raw"] + PRIOR_WEIGHT * baseline) / (
            n + PRIOR_WEIGHT
        )
        row["width"] = row["adjusted"] * 10
        row["marker"] = row["raw"] * 10
    rows.sort(key=lambda row: (row["adjusted"], row["n"]), reverse=True)

    return {
        "rows": rows,
        "baseline": baseline,
        "prior_weight": PRIOR_WEIGHT,
        "sample_count": len(samples),
        "bars": histogram(samples),
        "is_dish": is_dish,
        "unit": "菜品" if is_dish else "餐厅",
        "kind": kind,
        "kinds": Restaurant.TYPES,
    }


def histogram(samples):
    bins = [0] * 10
    for value in samples:
        bins[min(int(value), 9)] += 1
    return [
        {
            "start": i,
            "end": i + 1,
            "count": count,
            "height": count * 100 / (max(bins) or 1),
        }
        for i, count in enumerate(bins)
    ]
