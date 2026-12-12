from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.core.paginator import Paginator
from django.db import transaction
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .catalog import cards, reviews_for, summarize
from .forms import RegisterForm, ReviewForm
from .images import compress, update_photos
from .models import Dish, Rating, RatingImage, Restaurant


def register(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = RegisterForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        login(request, form.save())
        return redirect("home")
    return render(
        request,
        "auth.html",
        {"form": form, "title": "加入食记", "submit": "注册并登录"},
    )


def perspective(request):
    value = request.GET.get("person", request.session.get("person", ""))
    user = (
        User.objects.filter(pk=int(value), is_active=True).first()
        if value.isdecimal() and len(value) < 18
        else None
    )
    value = str(user.pk) if user else ""
    if value != request.session.get("person", ""):
        request.session["person"] = value
    return user


@login_required
def people(request):
    q = request.GET.get("q", "").strip()[:150]
    users = (
        User.objects.filter(is_active=True, username__icontains=q)
        .exclude(pk=request.user.pk)
        .order_by("username")
    )
    return render(
        request,
        "people.html",
        {"people": Paginator(users, 15).get_page(request.GET.get("page")), "q": q},
    )


@login_required
def home(request):
    person = perspective(request)
    reviews = list(reviews_for(person, summary=True))
    is_dish = request.GET.get("tab") == "dish"
    q = request.GET.get("q", "").strip()[:160]
    vote = request.GET.get("vote", "")
    order = request.GET.get("order", "high")
    results = cards(reviews, is_dish, q, vote, order)
    return render(
        request,
        "home.html",
        {
            "person": person,
            "is_dish": is_dish,
            "q": q,
            "vote": vote,
            "order": order,
            "page": Paginator(results, 24).get_page(request.GET.get("page")),
            "stores": len({r.restaurant_id for r in reviews}),
            "dishes": len({r.dish_id for r in reviews if r.dish_id}),
            "count": len(reviews),
        },
    )


@login_required
def detail(request, pk, kind):
    person = perspective(request)
    is_dish = kind == "dish"
    obj = get_object_or_404(Dish if is_dish else Restaurant, pk=pk)
    shop = obj.restaurant if is_dish else obj
    reviews = reviews_for(person).filter(restaurant=shop)
    if is_dish:
        reviews = reviews.filter(dish=obj)
    reviews = list(reviews)
    return render(
        request,
        "detail.html",
        {
            "person": person,
            "shop": shop,
            "card": summarize(obj, reviews, is_dish),
            "dish_cards": [] if is_dish else cards(reviews, True),
            "reviews": reviews,
        },
    )


@login_required
def profile(request):
    reviews = list(reviews_for(request.user))
    return render(
        request,
        "profile.html",
        {
            "reviews": reviews,
            "stores": len({r.restaurant_id for r in reviews}),
            "up": sum(r.recommend is True for r in reviews),
            "down": sum(r.recommend is False for r in reviews),
        },
    )


def shop_map():
    return {str(shop): shop for shop in Restaurant.objects.all().order_by("name")}


@login_required
def options(request):
    shop = shop_map().get(request.GET.get("shop", "").strip())
    dishes = (
        list(shop.dishes.order_by("name").values_list("name", flat=True))
        if shop
        else []
    )
    existing = {}
    if shop:
        for r in (
            Rating.objects.filter(user=request.user, restaurant=shop)
            .select_related("dish")
            .prefetch_related("photos")
        ):
            existing[str(r.dish) if r.dish else ""] = {
                "pk": r.pk,
                "score": str(r.score),
                "comment": r.comment,
                "icon": r.icon,
                "vote": {True: "up", False: "down", None: ""}[r.recommend],
                "photos": [p.pk for p in r.photos.all()],
            }
    return JsonResponse({"dishes": dishes, "existing": existing})


def resolve(values, user, locked):
    name, food = values["restaurant"], values["dish"]
    if locked:
        if name != str(locked.restaurant) or food != (
            str(locked.dish) if locked.dish else ""
        ):
            raise ValidationError("编辑时不能更换评价对象。")
        return locked.restaurant, locked.dish
    shop = shop_map().get(name)
    if not shop:
        if len(name) > 100:
            raise ValidationError("新餐厅名称最多 100 个字。")
        shop = Restaurant.objects.create(name=name, creator=user)
    dish = Dish.objects.get_or_create(restaurant=shop, name=food)[0] if food else None
    return shop, dish


@login_required
def edit(request, pk=None):
    locked = get_object_or_404(Rating, pk=pk, user=request.user) if pk else None
    current = locked
    shop = food = None
    if request.method == "POST":
        key = request.POST.get("current", "")
        if not locked and key.isdecimal() and len(key) < 18:
            current = get_object_or_404(Rating, pk=int(key), user=request.user)
    else:
        if locked:
            shop, food = locked.restaurant, locked.dish
        elif any(
            value and (not value.isdecimal() or len(value) > 18)
            for value in [request.GET.get("shop"), request.GET.get("dish")]
        ):
            raise Http404
        elif request.GET.get("dish"):
            food = get_object_or_404(Dish, pk=request.GET["dish"])
            shop = food.restaurant
        elif request.GET.get("shop"):
            shop = get_object_or_404(Restaurant, pk=request.GET["shop"])
        if shop and not locked:
            current = Rating.objects.filter(
                restaurant=shop, dish=food, user=request.user
            ).first()
    initial = {"restaurant": str(shop or ""), "dish": str(food or ""), "score": 7}
    if current:
        initial.update(
            score=current.score,
            comment=current.comment,
            icon=current.icon,
            vote={True: "up", False: "down", None: ""}[current.recommend],
        )
    form = ReviewForm(
        request.POST if request.method == "POST" else None,
        initial=initial,
        review=current,
    )
    if request.method == "POST" and form.is_valid():
        values = form.cleaned_data
        written = []
        try:
            files = request.FILES.getlist("photos")
            if len(files) > 3:
                raise ValidationError("每条评价最多放 3 张照片。")
            images = [compress(f) for f in files]
            with transaction.atomic():
                shop, food = resolve(values, request.user, locked)
                target = {"user": request.user, "restaurant": shop, "dish": food}
                previous = Rating.objects.filter(**target).first()
                if previous != current:
                    raise ValidationError(
                        "该对象已有评价或已发生变化，请重新选择后编辑。"
                    )
                review = previous or Rating(**target)
                review.score = values["score"]
                review.comment = values["comment"]
                review.icon = values["icon"]
                review.recommend = {"up": True, "down": False}.get(values["vote"])
                review.full_clean()
                review.save()
                update_photos(review, values["remove"], images, written)
        except (ValidationError, OSError) as exc:
            for path in written:
                default_storage.delete(path)
            form.add_error(
                None,
                exc
                if isinstance(exc, ValidationError)
                else "图片保存失败，请重试或移除图片。",
            )
        else:
            request.session["person"] = (
                str(request.user.pk) if request.session.get("person") else ""
            )
            messages.success(request, "评价已保存")
            response = redirect("restaurant", pk=shop.pk)
            if request.headers.get("Accept") == "application/json":
                return JsonResponse({"location": response.url})
            return response
    return render(
        request,
        "edit.html",
        {
            "form": form,
            "shops": list(shop_map()),
            "icons": Rating.ICONS,
            "locked": locked,
            "current": current,
        },
    )


@login_required
@require_POST
def delete(request, pk):
    moderate = request.user.has_perm("ratings.delete_rating")
    reviews = (
        Rating.objects.all() if moderate else Rating.objects.filter(user=request.user)
    )
    review = get_object_or_404(reviews, pk=pk)
    if review.user_id != request.user.pk:
        from django.contrib import admin

        admin.site.get_model_admin(Rating).log_deletions(request, [review])
    shop_id = review.restaurant_id
    review.delete()
    messages.success(request, "评价已删除")
    if request.POST.get("back") == "shop":
        return redirect("restaurant", pk=shop_id)
    return redirect("profile")


@login_required
def photo(request, pk, size):
    if size not in ("thumb", "full"):
        raise Http404
    item = get_object_or_404(RatingImage, pk=pk)
    try:
        response = FileResponse(
            (item.full if size == "full" else item.thumb).open("rb"),
            content_type="image/webp",
        )
    except FileNotFoundError:
        raise Http404
    response["Cache-Control"] = "private, max-age=86400"
    response["Vary"] = "Cookie"
    return response
