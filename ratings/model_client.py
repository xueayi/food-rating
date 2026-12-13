"""Server-only Responses API client. Keep credentials outside SQLite and source."""

import json
import os
import tempfile
from http.client import HTTPException
from pathlib import Path
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from django.conf import settings
from django.views.decorators.debug import sensitive_variables


def load_config():
    path = Path(settings.DATA_DIR) / "model.json"
    if not path.exists():
        return {"enabled": False, "url": "", "key": "", "model": ""}
    return json.loads(path.read_text(encoding="utf-8"))


@sensitive_variables()
def save_config(config):
    path = Path(settings.DATA_DIR) / "model.json"
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as f:
        try:
            json.dump(config, f, ensure_ascii=False)
            f.flush()
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)


class ModelError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


@sensitive_variables()
def respond(config, prompt):
    try:
        request = Request(
            config["url"],
            data=json.dumps({"model": config["model"], "input": prompt}).encode(),
            headers={
                "Authorization": "Bearer " + config["key"],
                "Content-Type": "application/json",
            },
        )
        with build_opener(ProxyHandler({}), NoRedirect()).open(
            request, timeout=45
        ) as response:
            result = json.loads(response.read(1024 * 1024))
        if result.get("error") or result.get("status") not in (None, "completed"):
            raise ModelError("模型未完成请求")
        text = "".join(
            part["text"]
            for item in result.get("output", [])
            if item.get("type") == "message"
            for part in item.get("content", [])
            if part.get("type") == "output_text"
        )
        if text.strip() and config["key"] not in text:
            return text.strip()
    except (HTTPException, OSError, ValueError, TypeError, KeyError, AttributeError):
        raise ModelError("模型请求失败，请检查接口和凭据") from None
    raise ModelError("模型未返回有效文本")
