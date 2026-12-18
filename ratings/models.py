from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import Q
from django.db.models.signals import post_delete
from django.dispatch import receiver


class Restaurant(models.Model):
    TYPES = (("company", "加班餐"), ("nearby", "周边"))
    kind = models.CharField("店铺类型", choices=TYPES, max_length=10, default="company")
    name = models.CharField("店名", max_length=100)
    branch = models.CharField("分店", max_length=60, blank=True)
    address = models.CharField("地址", max_length=200, blank=True)
    category = models.CharField("分类", max_length=40, blank=True)
    creator = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True
    )

    class Meta:
        verbose_name = verbose_name_plural = "餐厅"
        constraints = (
            models.UniqueConstraint(
                fields=["name", "branch", "kind"], name="unique_shop_kind"
            ),
        )

    @property
    def title(self):
        return f"{self.name}（{self.branch}）" if self.branch else self.name

    def __str__(self):
        return f"{self.title} · {self.get_kind_display()}"


class Dish(models.Model):
    restaurant = models.ForeignKey(
        Restaurant, on_delete=models.CASCADE, related_name="dishes"
    )
    name = models.CharField("菜名", max_length=120)
    price = models.DecimalField(
        "价格", max_digits=8, decimal_places=2, null=True, blank=True
    )

    class Meta:
        verbose_name = verbose_name_plural = "菜品"
        constraints = (
            models.UniqueConstraint(fields=["restaurant", "name"], name="unique_dish"),
        )

    def __str__(self):
        return self.name


class Rating(models.Model):
    ICONS = (
        ("rice", "米饭"),
        ("noodles", "面条"),
        ("chicken", "鸡腿"),
        ("bun", "包子"),
        ("toast", "三明治"),
        ("fish", "鱼"),
    )
    icon = models.CharField("无图图标", max_length=12, choices=ICONS, blank=True)

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    restaurant = models.ForeignKey(
        Restaurant, on_delete=models.CASCADE, related_name="ratings"
    )
    dish = models.ForeignKey(
        Dish, null=True, blank=True, on_delete=models.CASCADE, related_name="ratings"
    )
    tags = models.JSONField(default=list, blank=True)
    score = models.DecimalField(
        max_digits=3,
        decimal_places=1,
        validators=[MinValueValidator(0), MaxValueValidator(10)],
    )
    recommend = models.BooleanField(null=True, blank=True)
    comment = models.TextField(blank=True, max_length=2000)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = verbose_name_plural = "评价"
        ordering = ("-updated", "-id")
        constraints = (
            models.UniqueConstraint(
                fields=["user", "restaurant"],
                condition=Q(dish__isnull=True),
                name="one_direct",
            ),
            models.UniqueConstraint(
                fields=["user", "dish"],
                condition=Q(dish__isnull=False),
                name="one_dish",
            ),
            models.CheckConstraint(
                condition=Q(score__gte=0, score__lte=10), name="valid_score"
            ),
        )

    def __str__(self):
        return f"{self.user} · {self.restaurant} · {self.dish or '餐厅整体'} · {self.score}"

    def clean(self):
        if self.dish_id and self.dish.restaurant_id != self.restaurant_id:
            raise ValidationError("菜品不属于这家餐厅。")


@receiver(post_delete, sender=Rating)
def remove_unused_targets(sender, instance, origin, using, **kwargs):
    # A restaurant or dish cascade already owns its deletion.
    if getattr(origin, "model", type(origin)) in (Restaurant, Dish):
        return
    if instance.dish_id:
        Dish.objects.using(using).filter(
            pk=instance.dish_id, ratings__isnull=True, price__isnull=True
        ).delete()
    # Preserve independently curated entries and any remaining dishes.
    Restaurant.objects.using(using).filter(
        pk=instance.restaurant_id,
        creator__isnull=False,
        ratings__isnull=True,
        dishes__isnull=True,
        address="",
        category="",
        branch="",
    ).delete()


class Post(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    comment = models.TextField(blank=True, max_length=2000)
    icon = models.CharField(max_length=12, choices=Rating.ICONS, blank=True)
    tags = models.JSONField(default=list, blank=True)
    location = models.CharField(max_length=80, blank=True)
    updated = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = verbose_name_plural = "动态"
        ordering = ("-updated", "-pk")


class RatingImage(models.Model):
    post = models.ForeignKey(
        Post, null=True, on_delete=models.CASCADE, related_name="photos"
    )
    rating = models.ForeignKey(
        Rating, null=True, on_delete=models.CASCADE, related_name="photos"
    )
    full = models.FileField()
    thumb = models.FileField()
    position = models.PositiveSmallIntegerField()
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("position", "id")
        constraints = (
            models.CheckConstraint(
                condition=Q(post__isnull=True, rating__isnull=False)
                | Q(post__isnull=False, rating__isnull=True),
                name="one_photo_parent",
            ),
        )


@receiver(post_delete, sender=RatingImage)
def cleanup(sender, instance, **kwargs):
    for image in (instance.full, instance.thumb):
        transaction.on_commit(
            lambda file=image: file.storage.delete(file.name), robust=True
        )


class Critique(models.Model):
    restaurant = models.OneToOneField(
        Restaurant,
        on_delete=models.CASCADE,
        related_name="critique",
        verbose_name="餐厅",
    )
    poem = models.TextField("锐评", blank=True)
    published = models.DateTimeField("上次更新", null=True)
    checked = models.DateTimeField("上次检查", null=True)
    retry_after = models.DateTimeField("下次重试", null=True)

    class Meta:
        verbose_name = verbose_name_plural = "俳句锐评"

    def __str__(self):
        return str(self.restaurant)
