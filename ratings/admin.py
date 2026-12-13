from django.contrib import admin

from .models import Critique, Dish, Post, Rating, Restaurant


@admin.register(Restaurant)
class RestaurantAdmin(admin.ModelAdmin):
    list_filter = ("kind",)
    search_fields = (
        "name",
        "branch",
    )
    list_display = (
        "name",
        "branch",
        "kind",
        "address",
        "category",
    )


@admin.register(Dish)
class DishAdmin(admin.ModelAdmin):
    search_fields = (
        "name",
        "restaurant__name",
    )
    list_display = (
        "name",
        "restaurant",
        "price",
    )
    autocomplete_fields = ("restaurant",)

    def get_readonly_fields(self, request, obj=None):
        return ("shop_title", "shop_kind") if obj else ()

    def get_exclude(self, request, obj=None):
        return ("restaurant",) if obj else ()

    @admin.display(description="餐厅")
    def shop_title(self, obj):
        return obj.restaurant.title

    @admin.display(description="店铺类型")
    def shop_kind(self, obj):
        return obj.restaurant.get_kind_display()


@admin.register(Rating)
class RatingAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "restaurant",
        "dish",
        "score",
        "recommend",
        "comment",
        "updated",
    )
    list_filter = ("recommend", "updated")
    search_fields = ("user__username", "restaurant__name", "dish__name", "comment")
    list_select_related = ("user", "restaurant", "dish")
    actions = ("clear_comments",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @admin.action(
        description="仅清除选中的文字评论，保留评分与配图", permissions=["delete"]
    )
    def clear_comments(self, request, queryset):
        for review in queryset.exclude(comment=""):
            self.log_change(request, review, "清除文字评论")
        count = queryset.exclude(comment="").update(comment="")
        self.message_user(request, f"已清除 {count} 条文字评论")


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ("user", "comment", "updated")
    search_fields = ("user__username", "comment")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Critique)
class CritiqueAdmin(admin.ModelAdmin):
    list_display = ("restaurant", "poem", "published", "checked", "retry_after")
    list_select_related = ("restaurant",)
    search_fields = ("restaurant__name",)
    change_list_template = "admin/critique_list.html"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
