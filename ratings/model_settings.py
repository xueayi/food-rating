from urllib.parse import urlsplit

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables

from .model_client import load_config, save_config


class ModelForm(forms.Form):
    enabled = forms.BooleanField(label="启用每周锐评", required=False)
    url = forms.URLField(
        label="Responses 接口地址",
        max_length=500,
        assume_scheme="https",
        help_text="填写完整地址，包含 /v1/responses。建议使用 HTTPS。",
        widget=forms.URLInput(attrs={"class": "vLargeTextField"}),
    )
    model = forms.CharField(
        label="模型名称",
        max_length=160,
        widget=forms.TextInput(attrs={"class": "vTextField"}),
    )
    key = forms.CharField(
        label="API 密钥",
        required=False,
        max_length=1024,
        widget=forms.PasswordInput(
            attrs={"class": "vTextField", "autocomplete": "new-password"}
        ),
    )

    def clean_url(self):
        url = self.cleaned_data["url"]
        parsed = urlsplit(url)
        if (
            parsed.scheme not in ("http", "https")
            or parsed.username is not None
            or parsed.fragment
            or parsed.query
        ):
            raise forms.ValidationError(
                "请使用不含凭据、查询参数或片段的 HTTP(S) 地址。"
            )
        return url


@sensitive_post_parameters("key")
@sensitive_variables()
def settings_view(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    current = load_config()
    form = ModelForm(
        request.POST if request.method == "POST" else None,
        initial={k: current[k] for k in ("enabled", "model", "url")},
    )
    form.fields["key"].help_text = (
        "已配置，留空保留。更改接口地址时须重新填写。"
        if current["key"]
        else "尚未配置，请填写密钥。"
    )
    if request.method == "POST" and form.is_valid():
        updated = form.cleaned_data
        if not updated["key"] and (
            not current["key"] or updated["url"] != current["url"]
        ):
            form.add_error("key", "请为此接口填写密钥。")
        else:
            updated["key"] = updated["key"] or current["key"]
            save_config(updated)
            messages.success(request, "模型设置已保存，下次检查时生效。")
            return redirect("model_settings")
    return render(
        request,
        "admin/model_settings.html",
        {**admin.site.each_context(request), "title": "AI 模型设置", "form": form},
    )
