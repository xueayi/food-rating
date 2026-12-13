"""Read model for both the restaurant and dish lists."""

from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from statistics import mean

from .models import Rating


def reviews_for(person=None, summary=False):
    qs = Rating.objects.select_related("restaurant", "dish").prefetch_related("photos")
    if summary:
        qs = qs.defer("comment")
    else:
        qs = qs.select_related("user").defer("user__password", "user__email")
    if person:
        qs = qs.filter(user=person)
    return qs


def personal_scores(reviews, is_dish=False):
    """One vote per person, with direct restaurant ratings taking priority."""
    if is_dish:
        return [r.score for r in reviews]
    scores = defaultdict(list)
    direct = {}
    for r in reviews:
        if r.dish_id:
            scores[r.user_id].append(r.score)
        else:
            direct[r.user_id] = [r.score]
    scores.update(direct)
    return [mean(values) for values in scores.values()]


def summarize(target, reviews, is_dish=False):
    direct = [r for r in reviews if is_dish or not r.dish_id]
    scores = personal_scores(reviews, is_dish)
    score = mean(scores) if scores else None
    dishes = list(dict.fromkeys(r.dish.name for r in reviews if r.dish_id))
    images = (p for r in reviews for p in r.photos.all())
    return {
        "target": target,
        "restaurant": reviews[0].restaurant if reviews else None,
        "score": score,
        "display": score.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        if scores
        else None,
        "count": len(scores),
        "dishes": dishes,
        "latest": reviews[0].updated if reviews else None,
        "up": sum(r.recommend is True for r in direct),
        "down": sum(r.recommend is False for r in direct),
        "dish_up": sum(r.recommend is True for r in reviews if r.dish_id),
        "dish_down": sum(r.recommend is False for r in reviews if r.dish_id),
        "icon": next((r.icon for r in direct if r.icon), ""),
        "cover": max(images, key=lambda p: p.created, default=None),
        "color": target.pk % 6,
        "is_dish": is_dish,
    }


def cards(reviews, is_dish=False, search="", vote="", order="high"):
    groups = defaultdict(list)
    for r in reviews:
        target = r.dish if is_dish else r.restaurant
        if target:
            groups[target].append(r)
    result = []
    for target, items in groups.items():
        if search and not any(
            search.casefold() in s.casefold()
            for s in [
                str(items[0].restaurant),
                *("#" + t for r in items for t in r.tags),
                *(r.dish.name for r in items if r.dish_id),
            ]
        ):
            continue
        card = summarize(target, items, is_dish)
        if vote in ("up", "down") and not (card[vote] or card["dish_" + vote]):
            continue
        result.append(card)
    key = {"new": "latest", "count": "count"}.get(order, "score")
    return sorted(
        result,
        key=lambda c: (c[key], c["count"], -c["target"].pk),
        reverse=order != "low",
    )
