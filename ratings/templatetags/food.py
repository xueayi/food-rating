from django import template

register = template.Library()


@register.filter
def symbol(card):
    if card.get("icon"):
        return card["icon"]
    text = str(card["target"]) + " " + " ".join(card["dishes"])
    for tags, name in [
        ("面 粉 粥 粉丝 麻辣香锅", "noodles"),
        ("三明治 帕尼尼 汉堡", "toast"),
        ("饺 包 火烧 小笼", "bun"),
        ("鱼 鲈 鳗", "fish"),
        ("回锅肉 牛肉 排骨 小排", "rice"),
        ("鸡 鸭", "chicken"),
        ("饭 肉 拌饭", "rice"),
    ]:
        if any(word in text for word in tags.split()):
            return name
    return ["noodles", "rice", "chicken", "toast", "fish", "bun"][card["color"]]
