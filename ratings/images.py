from io import BytesIO
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

register_heif_opener(thumbnails=False)


def compress_animation(source):
    start = int(source.info.get("default_image", False))
    count = source.n_frames - start
    if count > 500 or source.width * source.height * count > 50_000_000:
        raise ValidationError("动图过大，请缩短时长或降低分辨率。")

    loop = source.info.get("loop", 1)
    if source.format == "GIF" and loop and "loop" in source.info:
        loop += 1  # GIF counts repeats, WebP counts plays.
    frames, durations = [], []
    for index in range(start, source.n_frames):
        source.seek(index)
        frame = source.convert("RGBA")
        durations.append(max(1, round(source.info.get("duration", 100))))
        ImageOps.exif_transpose(frame, in_place=True)
        frame.info.clear()
        frames.append(frame)

    output = {}
    for key, size, quality in [("full", 1600, 82), ("thumb", 400, 72)]:
        for frame in frames:
            frame.thumbnail((size, size), Image.Resampling.LANCZOS)
        buffer = BytesIO()
        frames[0].save(
            buffer,
            "WEBP",
            save_all=True,
            append_images=frames[1:],
            duration=durations,
            loop=loop,
            quality=quality,
            method=2,
        )
        output[key] = buffer.getvalue()
    return output


def compress(upload):
    if upload.size > 10 * 1024 * 1024:
        raise ValidationError("图片过大，请选择较小的照片。")
    try:
        with Image.open(upload, formats=["JPEG", "PNG", "WEBP", "HEIF", "GIF"]) as source:
            # MPO and HEIF can contain auxiliary images such as HDR gain maps.
            # Keep the decoder-selected primary photo unless this is an animation.
            if source.format in {"GIF", "PNG", "WEBP"} and source.is_animated:
                return compress_animation(source)
            source.draft("RGB", (1600, 1600))
            image = ImageOps.exif_transpose(source)
            image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
            image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
            image.info.clear()
            output = {}
            for key, size, quality in [("full", 1600, 82), ("thumb", 400, 72)]:
                image.thumbnail((size, size), Image.Resampling.LANCZOS)
                buffer = BytesIO()
                image.save(buffer, "WEBP", quality=quality)
                output[key] = buffer.getvalue()
            return output
    except (
        UnidentifiedImageError,
        OSError,
        Image.DecompressionBombError,
        ValueError,
        OverflowError,
        SyntaxError,
        EOFError,
        RuntimeError,
    ):
        raise ValidationError(
            "图片损坏或格式不支持，请选择 JPEG、PNG、GIF、WebP 或 HEIC。"
        ) from None


def update_photos(review, remove, images, written):
    review.photos.filter(pk__in=remove).delete()
    existing = list(review.photos.all())
    if len(existing) + len(images) > 3:
        raise ValidationError("每条评价最多放 3 张照片。")
    start = existing[-1].position + 1 if existing else 0
    for index, pair in enumerate(images, start):
        name = uuid4().hex + ".webp"
        paths = {}
        for kind, content in pair.items():
            paths[kind] = default_storage.save(f"{kind}/{name}", ContentFile(content))
            written.append(paths[kind])
        review.photos.create(position=index, **paths)
