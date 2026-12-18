import re

from django import forms

from .models import Rating, Restaurant


class ContentForm(forms.Form):
    tags = forms.CharField(required=False, max_length=200, label="标签")
    comment = forms.CharField(label="内容", required=False, max_length=2000)
    icon = forms.ChoiceField(choices=Rating.ICONS, required=False)

    def clean_tags(self):
        tags = list(
            dict.fromkeys(
                t for t in re.split(r"[，,、#＃\s]+", self.cleaned_data["tags"]) if t
            )
        )
        if len(tags) > 8 or any(len(t) > 20 for t in tags):
            raise forms.ValidationError("最多 8 个标签，每个不超过 20 字。")
        return tags


class PostForm(ContentForm):
    location = forms.CharField(label="地点", required=False, max_length=80)


class ReviewForm(ContentForm):
    comment_pattern = (
        r"(?:^|[，,。！？!?\s])(?:打|给|只能给)?\s*"
        r"(?:[0-9０-９]+(?:[.．][0-9０-９]+)?|零|负)\s*分(?!钟)"
        r"|值得给|不推荐|[。！？!?]"
    )
    confirm_dish = forms.BooleanField(required=False)
    shop_id = forms.IntegerField(required=False, min_value=1, max_value=2**63 - 1)
    kind = forms.ChoiceField(choices=Restaurant.TYPES, required=False)
    restaurant = forms.CharField(max_length=180, label="餐厅")
    dish = forms.CharField(required=False, max_length=120, label="菜品")
    score = Rating._meta.get_field("score").formfield(
        min_value=0, max_value=10, label="评分"
    )
    vote = forms.ChoiceField(
        choices=[("up", "推荐"), ("down", "不推荐")], required=False
    )
    remove = forms.TypedMultipleChoiceField(required=False, coerce=int)

    def __init__(self, *args, review=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.review = review
        self.fields["remove"].choices = (
            [(p.pk, str(p.pk)) for p in review.photos.all()] if review else []
        )

    def clean_dish(self):
        name = self.cleaned_data["dish"]
        if (
            not self.review
            and not self.cleaned_data.get("confirm_dish")
            and re.search(self.comment_pattern, name)
        ):
            raise forms.ValidationError("菜品栏里像是评论，请移到评论栏或确认这是菜名。")
        return name
