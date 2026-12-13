import json
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from .critics import refresh
from .model_client import ModelError, load_config, respond
from .models import Critique, Rating, Restaurant

POEM = "葱油拌面香\n筋道把葱香留住\n午餐很嚣张"


class CritiqueTests(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(self.settings(DATA_DIR=Path(temp.name)))
        self.config = {
            "url": "https://model.example.org/v1/responses",
            "model": "example",
            "key": "test-only-secret",
            "enabled": True,
        }
        self.user = User.objects.create_user("tester")
        self.shop = Restaurant.objects.create(name="小馆")
        Rating.objects.create(
            user=self.user, restaurant=self.shop, score=9, comment="好吃"
        )
        self.client.force_login(self.user)

    @patch("ratings.critics.respond")
    def test_check_once_and_keep(self, model):
        model.side_effect = [POEM, "KEEP"]
        self.assertEqual(refresh(self.config, self.shop), "updated")
        first = Critique.objects.get()
        self.assertEqual(refresh(self.config, self.shop), "skipped")
        self.assertEqual(model.call_count, 1)
        self.assertNotIn("tester", model.call_args.args[1])
        Critique.objects.update(checked=timezone.now() - timedelta(days=7))
        self.assertEqual(refresh(self.config, self.shop), "kept")
        self.assertEqual(Critique.objects.get().published, first.published)
        self.assertIn("午餐很嚣张", model.call_args.args[1])
        home = self.client.get("/")
        self.assertNotContains(home, POEM)
        self.assertNotContains(home, "俳句锐评")
        self.assertNotContains(home, "verse-hero")
        self.assertContains(home, "feast.svg")
        self.assertNotContains(home, "AI 锐评")
        self.assertContains(self.client.get(f"/restaurant/{self.shop.pk}/"), POEM)
        self.assertNotContains(self.client.get("/?kind=nearby"), POEM)
        self.assertNotContains(self.client.get("/?tab=timeline"), POEM)

    @patch("ratings.critics.respond")
    def test_validation_and_retry(self, model):
        Critique.objects.create(restaurant=self.shop, poem=POEM)
        model.return_value = "格式错了"
        with self.assertRaises(ModelError):
            refresh(self.config, self.shop)
        self.assertEqual(model.call_count, 2)
        self.assertEqual(Critique.objects.get().poem, POEM)
        self.assertEqual(refresh(self.config, self.shop), "skipped")
        Critique.objects.update(retry_after=None)
        model.return_value = "葱油拌面香，\n筋道把葱香留住。\n午餐好嚣张！"
        self.assertEqual(refresh(self.config, self.shop), "updated")
        self.assertEqual(Critique.objects.get().poem.splitlines()[-1], "午餐好嚣张")

    def test_config_permissions(self):
        url = "/admin/ai-model/"
        self.user.is_staff = True
        self.user.save()
        self.assertEqual(self.client.get(url).status_code, 403)
        self.user.is_superuser = True
        self.user.save()
        self.assertFalse(load_config()["enabled"])
        self.assertEqual(self.client.post(url, self.config).status_code, 302)
        self.assertNotContains(self.client.get(url), self.config["key"])
        self.assertEqual(
            self.client.post(
                url, {**self.config, "key": "", "model": "new"}
            ).status_code,
            302,
        )
        self.assertEqual(load_config()["model"], "new")
        self.assertEqual(load_config()["key"], self.config["key"])
        response = self.client.post(
            url,
            {**self.config, "key": "", "url": "https://other.example.org/v1/responses"},
        )
        self.assertContains(response, "请为此接口填写密钥")
        self.assertEqual(load_config()["url"], self.config["url"])

    @patch("ratings.model_client.build_opener")
    def test_response(self, opener):
        response = opener.return_value.open.return_value.__enter__.return_value
        response.read.return_value = json.dumps(
            {
                "output": [
                    {"type": "reasoning"},
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": POEM}],
                    },
                ]
            }
        ).encode()
        self.assertEqual(respond(self.config, "abc"), POEM)
        response.read.return_value = b"{}"
        with self.assertRaises(ModelError):
            respond(self.config, "abc")
