from functools import wraps
from statistics import mean

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import prefetch_related_objects
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .catalog import cards, reviews_for, summarize
from .forms import PostForm, ReviewForm
from .images import compress, update_photos
from .insights import analysis, histogram, leaderboard
from .models import Dish, Post, Rating, RatingImage, Restaurant


@require_POST
def guest(request):
    if not request.user.is_authenticated:
        request.session["guest"] = True
    return redirect("home")


def member_or_guest(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.user.is_authenticated or request.session.get("guest"):
            return view(request, *args, **kwargs)
        return redirect_to_login(request.get_full_path())

    return wrapped


def register(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = UserCreationForm(request.POST if request.method == "POST" else None)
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


@member_or_guest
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


@member_or_guest
def ranking(request):
    return render(request, "ranking.html", {"section": "ranking", **leaderboard()})


@member_or_guest
def insights(request):
    data = analysis(request.GET.get("target") == "dish", request.GET.get("kind", ""))
    return render(request, "insights.html", {"section": "insights", **data})


@member_or_guest
def home(request):
    timeline = request.GET.get("tab") == "timeline"
    q = request.GET.get("q", "").strip()[:160]
    order = request.GET.get("order", "high")
    if timeline:
        person = perspective(request)
        page = activity_page(request, person, q)
        return render(
            request,
            "home.html",
            {"timeline": True, "person": person, "q": q, "page": page},
        )
    kind = request.GET.get("kind", "")
    reviews = list(reviews_for(summary=True))
    filtered = [r for r in reviews if not kind or r.restaurant.kind == kind]
    results = cards(filtered, search=q, order=order)
    return render(
        request,
        "home.html",
        {
            "kind": kind,
            "kinds": Restaurant.TYPES,
            "q": q,
            "order": order,
            "page": Paginator(results, 24).get_page(request.GET.get("page")),
            "stores": len({r.restaurant_id for r in reviews}),
            "count": len(reviews),
        },
    )


@member_or_guest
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


@member_or_guest
def profile(request, pk=None):
    member = (
        request.user if pk is None else get_object_or_404(User, pk=pk, is_active=True)
    )
    mode = request.GET.get("show", "all")
    if mode not in ("reviews", "posts"):
        mode = "all"
    ratings = list(
        Rating.objects.filter(user=member).values_list(
            "score", "restaurant_id", "dish_id", "recommend"
        )
    )
    scores = [score for score, *_ in ratings]
    return render(
        request,
        "profile.html",
        {
            "member": member,
            "own": member.pk == request.user.pk,
            "stores": len({row[1] for row in ratings}),
            "dishes": sum(row[2] is not None for row in ratings),
            "up": sum(row[3] is True for row in ratings),
            "down": sum(row[3] is False for row in ratings),
            "count": len(scores),
            "average": mean(scores) if scores else None,
            "bars": histogram(scores),
            "mode": mode,
            "page": activity_page(request, member, mode=mode),
        },
    )


def shop_map():
    return {str(shop): shop for shop in Restaurant.objects.all().order_by("name")}


@login_required
def options(request):
    key = request.GET.get("shop_id", "")
    if key:
        if not key.isdecimal() or len(key) > 18:
            raise Http404
        shop = get_object_or_404(Restaurant, pk=int(key))
    else:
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
                "tags": r.tags,
                "icon": r.icon,
                "vote": {True: "up", False: "down", None: ""}[r.recommend],
                "photos": [p.pk for p in r.photos.all()],
            }
    return JsonResponse({"dishes": dishes, "existing": existing})


def resolve(values, user, locked):
    name, food = values["restaurant"], values["dish"]
    if locked:
        if name not in (str(locked.restaurant), locked.restaurant.title) or food != (
            str(locked.dish) if locked.dish else ""
        ):
            raise ValidationError("编辑时不能更换评价对象。")
        return locked.restaurant, locked.dish
    shop_id = values.get("shop_id")
    if shop_id:
        shop = Restaurant.objects.filter(pk=shop_id).first()
        if not shop or shop.title != name:
            raise ValidationError("餐厅信息已变化，请重新选择。")
    else:
        # Older forms may still send the combined display label.
        shop = shop_map().get(name)
    if not shop:
        if len(name) > 100:
            raise ValidationError("新餐厅名称最多 100 个字。")
        shop, _ = Restaurant.objects.get_or_create(
            name=name,
            branch="",
            kind=values["kind"] or "company",
            defaults={"creator": user},
        )
    dish = Dish.objects.get_or_create(restaurant=shop, name=food)[0] if food else None
    return shop, dish


@login_required
def edit(request, pk=None):
    if not pk and request.GET.get("mode") == "post":
        return publish(request)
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
    initial = {
        "restaurant": shop.title if shop else "",
        "shop_id": shop.pk if shop else None,
        "kind": shop.kind if shop else "company",
        "dish": str(food or ""),
        "score": 7,
    }
    if current:
        initial.update(
            score=current.score,
            comment=current.comment,
            tags=" ".join(current.tags),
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
                review.tags = values["tags"] if food else []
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
            "shops": Restaurant.objects.order_by("name", "kind", "branch"),
            "selected_shop": shop or (locked.restaurant if locked else None),
            "kinds": Restaurant.TYPES,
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
        if Restaurant.objects.filter(pk=shop_id).exists():
            return redirect("restaurant", pk=shop_id)
        return redirect("home")
    return redirect("profile")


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
    return response


def activity_page(request, person, q="", mode="all"):
    posts = Post.objects.select_related("user").defer("user__password", "user__email")
    if person:
        posts = posts.filter(user=person)
    entries = []
    if mode != "posts":
        entries.extend(reviews_for(person).prefetch_related(None))
    if mode != "reviews":
        entries.extend(posts)
    if q:
        entries = [
            e
            for e in entries
            if any(
                q.casefold() in str(value).casefold()
                for value in [
                    e.comment,
                    getattr(e, "restaurant", ""),
                    getattr(e, "dish", "") or "",
                    getattr(e, "location", ""),
                    *("#" + t for t in e.tags),
                ]
            )
        ]
    entries.sort(key=lambda e: (e.updated, e.pk), reverse=True)
    page = Paginator(entries, 24).get_page(request.GET.get("page"))
    for model in (Post, Rating):
        prefetch_related_objects(
            [item for item in page if isinstance(item, model)], "photos"
        )
    return page


def publish(request):
    form = PostForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        written = []
        try:
            files = request.FILES.getlist("photos")
            if len(files) > 3:
                raise ValidationError("最多添加 3 张照片。")
            values = form.cleaned_data
            if not files and not any(values[k] for k in ("comment", "tags", "icon")):
                raise ValidationError("请添加文字、图片、标签或图标。")
            images = [compress(f) for f in files]
            with transaction.atomic():
                post = Post.objects.create(user=request.user, **values)
                update_photos(post, [], images, written)
        except (ValidationError, OSError) as exc:
            for path in written:
                default_storage.delete(path)
            form.add_error(
                None,
                exc if isinstance(exc, ValidationError) else "图片保存失败，请重试。",
            )
        else:
            url = "/?tab=timeline&person="
            if request.headers.get("Accept") == "application/json":
                return JsonResponse({"location": url})
            return redirect(url)
    return render(
        request, "edit.html", {"post_mode": True, "form": form, "icons": Rating.ICONS}
    )


@login_required
@require_POST
def delete_post(request, pk):
    posts = (
        Post.objects.all()
        if request.user.has_perm("ratings.delete_post")
        else Post.objects.filter(user=request.user)
    )
    get_object_or_404(posts, pk=pk).delete()
    return redirect("/me/")
