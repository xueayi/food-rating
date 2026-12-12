from django import forms
from django.conf import settings
from django.contrib.auth.forms import UserCreationForm
from django.utils.crypto import constant_time_compare

from .models import Rating


class RegisterForm(UserCreationForm):
    invite = forms.CharField(label="邀请码", max_length=128, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not settings.INVITE_CODE:
            del self.fields["invite"]

    def clean_invite(self):
        if not constant_time_compare(self.cleaned_data["invite"], settings.INVITE_CODE):
            raise forms.ValidationError("邀请码不正确，请联系管理员。")
        return self.cleaned_data["invite"]


class ReviewForm(forms.Form):
    restaurant = forms.CharField(max_length=162, label="餐厅")
    dish = forms.CharField(required=False, max_length=120, label="菜品")
    score = Rating._meta.get_field("score").formfield(
        min_value=0, max_value=10, label="评分"
    )
    icon = forms.ChoiceField(choices=Rating.ICONS, required=False)
    vote = forms.ChoiceField(
        choices=[("up", "推荐"), ("down", "不推荐")], required=False
    )
    comment = forms.CharField(label="评论", required=False, max_length=2000)
    remove = forms.TypedMultipleChoiceField(required=False, coerce=int)

    def __init__(self, *args, review=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["remove"].choices = (
            [(p.pk, str(p.pk)) for p in review.photos.all()] if review else []
        )
