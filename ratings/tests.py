import io
import secrets
import sqlite3
import tempfile
from datetime import date
from decimal import Decimal
from pathlib import Path

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from PIL import Image

from .catalog import cards, reviews_for
from .images import compress
from .management.commands.backup import backup
from .models import Dish, Post, Rating, RatingImage, Restaurant


def upload(kind="JPEG", size=(50, 50), orientation=1):
    buf = io.BytesIO()
    exif = Image.Exif()
    exif[274] = orientation
    exif[271] = "My Phone"
    Image.new("RGB", size, "orange").save(buf, kind, exif=exif)
    return SimpleUploadedFile("sample." + kind.lower(), buf.getvalue())


class FoodTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        override = override_settings(MEDIA_ROOT=self.temp.name)
        override.enable()
        self.addCleanup(override.disable)
        self.a = User.objects.create_user("甲")
        self.b = User.objects.create_user("乙")
        self.client.force_login(self.a)
        self.shop = Restaurant.objects.create(name="山居")
        self.d1 = Dish.objects.create(name="豆腐", restaurant=self.shop)
        self.d2 = Dish.objects.create(name="虾", restaurant=self.shop)

    def add(self, user, dish, score, vote=None):
        return Rating.objects.create(
            restaurant=self.shop, user=user, dish=dish, score=score, recommend=vote
        )

    def test_equal_weights_and_override(self):
        self.add(self.a, self.d1, 8, True)
        self.add(self.a, self.d2, 10)
        self.add(self.b, self.d1, 5)
        self.assertEqual(cards(reviews_for())[0]["score"], 7)
        direct = self.add(self.a, None, 0, False)
        card = cards(reviews_for())[0]
        self.assertEqual(card["display"], Decimal("2.5"))
        self.assertEqual((card["up"], card["down"], card["count"]), (0, 1, 2))
        self.assertEqual(cards(reviews_for(self.a))[0]["display"], 0)
        self.assertEqual(
            cards(reviews_for(), True, vote="up")[0]["score"], Decimal("6.5")
        )
        direct.delete()
        self.assertEqual(cards(reviews_for())[0]["score"], 7)

    def test_no_intermediate_rounding(self):
        self.add(self.a, self.d1, "8.0")
        self.add(self.a, self.d2, "8.1")
        self.add(self.b, None, "8.0")
        self.assertEqual(cards(reviews_for(self.a))[0]["display"], Decimal("8.1"))
        self.assertEqual(cards(reviews_for())[0]["display"], Decimal("8.0"))

    def test_unique_and_limits(self):
        for dish in [self.d1, None]:
            self.add(self.a, dish, 0)
            with self.assertRaises(IntegrityError), transaction.atomic():
                self.add(self.a, dish, 2)
        for score in ("-1", "10.1", "3.45", ""):
            response = self.client.post("/new/", {"restaurant": "非法", "score": score})
            self.assertTrue(response.context["form"].errors)
        self.assertFalse(Restaurant.objects.filter(name="非法").exists())

    def test_permissions(self):
        review = self.add(self.b, None, 7)
        self.assertEqual(self.client.get(f"/edit/{review.pk}/").status_code, 404)
        self.assertEqual(self.client.post(f"/delete/{review.pk}/").status_code, 404)
        self.assertEqual(
            self.client.post(
                "/new/", {"restaurant": "山居", "score": "1", "current": review.pk}
            ).status_code,
            404,
        )
        self.assertEqual(Rating.objects.get().score, 7)
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        self.client.logout()
        for url in ["/", "/people/", "/photo/1/full/", "/new/", "/me/", "/options/"]:
            self.assertEqual(self.client.get(url).status_code, 302)

    @override_settings(INVITE_CODE="invite")
    def test_invite(self):
        self.client.logout()
        password = secrets.token_urlsafe(18)
        payload = {
            "username": "试用",
            "password1": password,
            "password2": password,
        }
        self.client.post("/register/", payload)
        self.assertFalse(User.objects.filter(username="试用").exists())
        self.assertEqual(
            self.client.post("/register/", {**payload, "invite": "invite"}).status_code,
            302,
        )
        self.assertTrue(
            User.objects.get(username="试用").check_password(payload["password1"])
        )

    def test_search_and_pagination(self):
        User.objects.bulk_create([User(username=f"伙伴{i:02}") for i in range(22)])
        self.assertContains(self.client.get("/people/"), "加载更多")
        self.assertContains(self.client.get("/people/?page=2"), "伙伴20")
        self.assertNotContains(self.client.get("/people/?q=伙伴20"), "伙伴00")
        self.add(self.a, self.d1, 6)
        self.add(self.b, None, 4, False)
        self.assertContains(self.client.get("/?q=豆腐"), "山居")
        self.assertContains(self.client.get(f"/?person={self.b.pk}&q=豆腐"), "山居")
        self.assertContains(self.client.get("/"), "5.0")
        self.assertContains(self.client.get("/?person=&tab=timeline"), "豆腐")
        self.assertNotContains(
            self.client.get(f"/?person={self.b.pk}&tab=timeline"), "豆腐"
        )
        self.assertContains(self.client.get("/?vote=down"), "山居")

    def test_photo_formats(self):
        for kind in ["JPEG", "PNG", "WEBP", "HEIF"]:
            with self.subTest(fmt=kind):
                pair = compress(upload(kind, (1900, 950)))
                for key, width in [("full", 1600), ("thumb", 400)]:
                    with Image.open(io.BytesIO(pair[key])) as im:
                        self.assertEqual(im.format, "WEBP")
                        self.assertEqual(im.size, (width, width // 2))
                        self.assertFalse(im.getexif())
        rotated = compress(upload("JPEG", (100, 60), 6))
        self.assertEqual(Image.open(io.BytesIO(rotated["full"])).size, (60, 100))

    def test_photo_upload_size(self):
        photo = upload()
        photo.size = 10 * 1024 * 1024
        self.assertIn("full", compress(photo))
        photo.size += 1
        with self.assertRaisesMessage(ValidationError, "图片过大"):
            compress(photo)

    def test_high_resolution_photo(self):
        pair = compress(upload("JPEG", (10000, 5100)))
        for key, size in [("full", (1600, 816)), ("thumb", (400, 204))]:
            with Image.open(io.BytesIO(pair[key])) as result:
                self.assertEqual(result.size, size)

    def test_photo_cleanup(self):
        data = {
            "restaurant": "小店",
            "score": 7,
            "photos": [upload(), upload(), upload()],
        }
        self.assertEqual(self.client.post("/new/", data).status_code, 302)
        r = Rating.objects.get()
        data["restaurant"] = str(r.restaurant)
        self.assertEqual(r.photos.count(), 3)
        photo = r.photos.first()
        self.assertEqual(
            self.client.get(f"/photo/{photo.pk}/thumb/")["Content-Type"], "image/webp"
        )
        self.assertEqual(
            self.client.post(
                f"/edit/{r.pk}/", {**data, "photos": upload()}
            ).status_code,
            200,
        )
        self.assertEqual(r.photos.count(), 3)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(
                f"/edit/{r.pk}/", {**data, "remove": [photo.pk], "photos": upload()}
            )
        self.assertFalse(Path(photo.full.path).exists())
        self.assertEqual(RatingImage.objects.count(), 3)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(f"/delete/{r.pk}/")
        self.assertFalse(list(Path(self.temp.name).rglob("*.webp")))

    def test_bad_upload_no_partial_records(self):
        for files in [
            [SimpleUploadedFile("file.jpg", b"not a photo")],
            [upload() for _ in range(4)],
        ]:
            response = self.client.post(
                "/new/",
                {"restaurant": "未知店", "dish": "测试", "score": 8, "photos": files},
            )
            self.assertTrue(response.context["form"].errors)
        self.assertFalse(Restaurant.objects.filter(name="未知店").exists())

    def test_csv_import(self):
        csv = Path(self.temp.name) / "ratings.csv"
        sample = "商户,平均分,菜品,评价,菜品,评价,备注\n甲店,7.25,面,6.5,饼,8,\n,,,,,,\n不推荐,,,,,,\n乙店,,,0,,,"
        csv.write_text(sample, encoding="utf-8-sig")

        def run(apply):
            call_command(
                "import_ratings",
                str(csv),
                user="甲",
                apply=apply,
                stdout=io.StringIO(),
                stderr=io.StringIO(),
            )

        run(False)
        self.assertFalse(Rating.objects.exists())
        csv.write_text(sample.replace("7.25", "7.5"))
        with self.assertRaises(CommandError):
            run(True)
        csv.write_text(sample)
        run(True)
        direct = Rating.objects.get(dish=None)
        self.assertEqual((direct.recommend, direct.score), (False, 0))
        direct.score = 5
        direct.save()
        run(True)
        self.assertEqual(Rating.objects.count(), 3)
        self.assertEqual(Rating.objects.get(dish=None).score, 5)

    def test_backup_restore(self):
        data = Path(self.temp.name)
        root = data / "backups"
        root.mkdir()
        old = root / "food-2025-12-01.sqlite3"
        old.touch()
        (data / "media").mkdir()
        (data / "media" / "photo.webp").write_bytes(b"image")
        db = sqlite3.connect(data / "db.sqlite3")
        db.execute("create table ratings_ratingimage (full text,thumb text)")
        db.execute("insert into ratings_ratingimage values ('photo.webp','photo.webp')")
        db.commit()
        db.close()
        path = backup(data, root, date(2026, 1, 1))
        self.assertFalse(old.exists())
        restored = sqlite3.connect(path)
        name = restored.execute("select full from ratings_ratingimage").fetchone()[0]
        restored.close()
        self.assertEqual((root / "media" / name).read_bytes(), b"image")

    def test_admin_organizes_data(self):
        review = self.add(self.b, self.d1, 5)
        review.comment = "旧评论"
        review.save()
        self.a.is_staff = self.a.is_superuser = True
        self.a.save()
        store_url = f"/admin/ratings/restaurant/{self.shop.pk}/change/"
        food_url = f"/admin/ratings/dish/{self.d1.pk}/change/"
        self.assertContains(self.client.get(f"/restaurant/{self.shop.pk}/"), store_url)
        self.assertContains(self.client.get(f"/dish/{self.d1.pk}/"), food_url)
        self.assertEqual(
            self.client.post(
                store_url, {"name": "新店", "kind": "company", "creator": self.b.pk}
            ).status_code,
            302,
        )
        self.assertEqual(self.client.post(food_url, {"name": "新菜"}).status_code, 302)
        response = self.client.post(
            "/admin/ratings/rating/",
            {"action": "clear_comments", "_selected_action": review.pk},
        )
        self.assertEqual(response.status_code, 302)
        review.refresh_from_db()
        self.assertEqual(
            (review.restaurant.name, review.dish.name, review.comment, review.score),
            ("新店", "新菜", "", 5),
        )
        self.assertEqual(self.client.post(f"/delete/{review.pk}/").status_code, 302)
        self.assertFalse(Rating.objects.exists())

    def test_manual_icon(self):
        payload = {"restaurant": "山居", "score": "6.5", "icon": "fish"}
        self.assertEqual(self.client.post("/new/", payload).status_code, 302)
        self.assertContains(self.client.get("/"), 'href="#fish"')
        self.assertEqual(
            self.client.get("/options/", {"shop": str(self.shop)}).json()["existing"][
                ""
            ]["icon"],
            "fish",
        )
        review = Rating.objects.get()
        self.assertEqual(
            self.client.post(
                f"/edit/{review.pk}/", {**payload, "icon": "unsafe"}
            ).status_code,
            200,
        )
        review.refresh_from_db()
        self.assertEqual(review.icon, "fish")
        self.client.post(f"/edit/{review.pk}/", {**payload, "icon": ""})
        self.assertFalse(Rating.objects.get().icon)

    @override_settings(
        ALLOWED_HOSTS=["food.example.org", "localhost"],
        SECURE_SSL_REDIRECT=True,
        SECURE_SSL_HOST="food.example.org",
        TLS_PROXY_IPS=("192.0.2.10",),
        SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
    )
    def test_tls_tunnel_scheme(self):
        self.client.logout()
        edge = {
            "REMOTE_ADDR": "192.0.2.10",
            "HTTP_HOST": "food.example.org",
            "HTTP_X_FORWARDED_PROTO": "http",
        }
        self.assertEqual(self.client.get("/login/", **edge).status_code, 200)
        for modified in [
            {"REMOTE_ADDR": "192.0.2.11", "HTTP_X_FORWARDED_PROTO": "https"},
            {"HTTP_HOST": "localhost"},
        ]:
            response = self.client.get("/login/", **{**edge, **modified})
            self.assertEqual(response.status_code, 301)
            self.assertEqual(response.url, "https://food.example.org/login/")

    def test_same_name_different_kind(self):
        self.add(self.a, None, 0)
        data = {
            "restaurant": "山居",
            "kind": "nearby",
            "dish": "豆腐",
            "tags": "#微辣，微辣 午餐",
            "score": "9",
        }
        self.assertEqual(self.client.post("/new/", data).status_code, 302)
        review = Rating.objects.get(restaurant__kind="nearby")
        self.assertEqual(review.tags, ["微辣", "午餐"])
        self.assertNotEqual(review.dish, self.d1)
        self.assertEqual(
            self.client.get("/?kind=company").context["page"][0]["display"], 0
        )
        self.assertEqual(
            self.client.get("/?kind=nearby&q=微辣").context["page"][0]["display"], 9
        )
        self.assertContains(
            self.client.get("/?tab=timeline&q=%23微辣"),
            '<b>山居</b> · 豆腐 <small class="tag kind nearby">周边</small>',
        )

    def test_edit_shop_identity(self):
        shop = Restaurant.objects.create(name="山居", kind="nearby")
        dish = Dish.objects.create(name="豆腐", restaurant=shop)
        review = Rating.objects.create(user=self.a, restaurant=shop, dish=dish, score=8)
        page = self.client.get(f"/edit/{review.pk}/")
        self.assertEqual(page.context["form"]["restaurant"].value(), "山居")
        self.assertEqual(page.context["form"]["shop_id"].value(), shop.pk)
        self.assertContains(page, ">周边</span>")
        payload = dict(
            restaurant="山居", shop_id=shop.pk, current=review.pk, dish="豆腐", score=7
        )
        self.assertEqual(self.client.post("/new/", payload).status_code, 302)
        review.refresh_from_db()
        self.assertEqual((review.restaurant_id, review.score), (shop.pk, 7))
        self.assertEqual(Restaurant.objects.count(), 2)
        self.assertNotContains(self.client.get("/?vote=down"), "全部意向")
        self.assertContains(self.client.get("/?vote=down"), "山居")

    def test_post_visibility_and_cleanup(self):
        self.add(self.b, None, 3)
        self.assertEqual(self.client.post("/new/?mode=post", {}).status_code, 200)
        self.assertFalse(Post.objects.exists())
        self.assertEqual(
            self.client.post(
                "/new/?mode=post",
                {"comment": "雨天", "photos": upload(), "location": "河边"},
            ).status_code,
            302,
        )
        post = Post.objects.get()
        image = post.photos.get()
        self.assertEqual(self.client.get("/?tab=timeline").context["page"][0], post)
        self.assertEqual(
            self.client.get("/?tab=timeline&q=河边").context["page"][0], post
        )
        self.assertNotContains(
            self.client.get(f"/?tab=timeline&person={self.b.pk}"), "雨天"
        )
        self.assertEqual(Rating.objects.count(), 1)
        self.client.force_login(self.b)
        url = f"/post/{post.pk}/delete/"
        self.assertEqual(self.client.post(url).status_code, 404)
        self.client.force_login(self.a)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.post(url).status_code, 302)
        self.assertFalse(Path(image.thumb.path).exists())
        self.assertFalse(Path(image.full.path).exists())

    def test_home_shows_vote_totals_and_short_dish_preview(self):
        self.add(self.a, Dish.objects.create(name="凉粉", restaurant=self.shop), 6)
        self.add(self.a, None, 7, False)
        self.add(self.a, self.d1, 8, True)
        self.add(self.a, self.d2, 9, True)
        self.add(self.b, self.d1, 4, False)
        page = self.client.get("/?vote=up&kind=company")
        self.assertContains(page, "1 人不推荐")
        self.assertContains(page, "2 票推荐")
        self.assertContains(page, "1 票不推荐")
        self.assertContains(page, "豆腐、虾")
        self.assertContains(page, "等 3 道")
        self.assertNotContains(page, "凉粉")
        self.assertContains(self.client.get(f"/?person={self.b.pk}"), "2 票推荐")

    def test_leaderboard_ties_and_edit(self):
        Post.objects.create(user=self.a, comment="独立分享")
        self.add(self.a, None, 0)
        review = self.add(self.b, self.d1, 10)
        review.score = 5
        review.save()
        members = self.client.get("/ranking/").context["members"]
        self.assertEqual([(m["total"], m["rank"]) for m in members], [(1, 1), (1, 1)])
        self.add(self.b, None, 6)
        result = self.client.get("/ranking/").context
        self.assertEqual(result["total"], 3)
        self.assertEqual(result["members"][0]["user_id"], self.b.pk)
        self.assertEqual(result["members"][0]["dishes"], 1)
        self.assertEqual(result["members"][1]["rank"], 2)

    def test_strength_person_weighting_and_bounds(self):
        self.add(self.a, self.d1, 10)
        self.add(self.a, self.d2, 8)
        self.add(self.a, None, 0)
        self.add(self.b, self.d1, 10)
        other = Restaurant.objects.create(name="山居", kind="nearby")
        Rating.objects.create(user=self.b, restaurant=other, score=8)
        data = self.client.get("/insights/").context
        self.assertEqual(data["sample_count"], 3)
        self.assertEqual(data["baseline"], 6)
        self.assertEqual(data["bars"][0]["count"], 1)
        self.assertEqual(data["bars"][9]["count"], 1)
        self.assertEqual(data["rows"][0]["adjusted"], Decimal(20) / 3)
        self.assertEqual(data["rows"][1]["spread"], 5)
        dishes = self.client.get("/insights/?target=dish&kind=company").context
        self.assertEqual(dishes["sample_count"], 3)
        self.assertEqual(dishes["rows"][0]["raw"], 10)
        self.assertAlmostEqual(dishes["rows"][0]["adjusted"], Decimal(29) / 3)
        self.assertEqual(dishes["rows"][0]["spread"], 0)
        self.assertContains(
            self.client.get("/insights/?kind=nearby&target=dish"), "暂无菜品评分"
        )

    def test_private_reports(self):
        self.client.logout()
        for url in ("/ranking/", "/insights/"):
            self.assertEqual(self.client.get(url).status_code, 302)

    def test_member_summary_and_mixed_stream(self):
        self.add(self.a, None, 10)
        self.add(self.b, None, 0)
        self.add(self.b, self.d1, 9)
        post = Post.objects.create(user=self.b, comment="饭后散步")
        url = f"/members/{self.b.pk}/"
        response = self.client.get(url)
        self.assertEqual(response.context["average"], Decimal("4.5"))
        self.assertEqual(response.context["page"][0], post)
        self.assertEqual(response.context["bars"][0]["count"], 1)
        self.assertEqual(response.context["bars"][9]["count"], 1)
        for text in ["退出登录", "修改密码", "删除动态", "删除评价", "编辑"]:
            self.assertNotContains(response, text)
        self.assertContains(self.client.get("/me/"), "删除评价")
        self.assertEqual(len(self.client.get(url + "?show=reviews").context["page"]), 2)
        self.assertEqual(len(self.client.get(url + "?show=posts").context["page"]), 1)
        self.client.get(f"/?tab=timeline&person={self.b.pk}")
        home = self.client.get("/")
        self.assertNotContains(home, 'id="choose"')
        self.assertEqual(home.context["page"][0]["display"], 5)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_member_without_ratings(self):
        Post.objects.create(user=self.a, comment="随手记")
        response = self.client.get("/me/")
        self.assertContains(response, "还没有评分")
        self.assertContains(response, "随手记")
        self.assertContains(response, "删除动态")
