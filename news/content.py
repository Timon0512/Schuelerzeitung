"""The only HTML boundary: images are resolved from explicit article grants."""
from html import escape
from html.parser import HTMLParser
from uuid import UUID
import nh3
from .crops import TEXT_RATIOS, crop_style, text_crop


def sanitize_body(value):
    return nh3.clean(value, tags={"p", "h2", "h3", "strong", "em", "ul", "ol", "li", "blockquote", "a", "br", "img"},
                     attributes={"a": {"href", "title"}, "img": {"data-media-id", "data-crop"}},
                     url_schemes={"http", "https", "mailto"})


def body_image_ids(value):
    ids = {}

    class Images(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag == "img":
                image_id = dict(attrs).get("data-media-id") or ""
                try:
                    pk = UUID(image_id)
                except ValueError:
                    return
                if str(pk) == image_id:
                    ids[pk] = None

    parser = Images()
    parser.feed(sanitize_body(value))
    return list(ids)


def render_text_image(image, crop, caption_html, *, private):
    from .image_variants import image_attributes

    ratio = TEXT_RATIOS[crop[0]] if crop else None
    narrow_width = 400
    dimensions = ""
    if image.width and image.height:
        ratio = ratio or (image.width, image.height)
        ratio_width, ratio_height = ratio
        narrow_width = max(1, min(narrow_width, image.width, min(440, image.height) * ratio_width // ratio_height))
        dimensions = f' width="{image.width}" height="{image.height}"'
    wide_width = min(300, narrow_width)

    attrs = image_attributes(image, private=private)
    responsive = ""
    if attrs["srcset"]:
        # Explicit source sizes avoid the 300×150 fallback WebKit can use with sizes="auto".
        sizes = f"(min-width: 768px) {wide_width}px, (min-width: 480px) {narrow_width}px, min(calc(100vw - 32px), {narrow_width}px)"
        responsive = f' srcset="{escape(attrs["srcset"], quote=True)}" sizes="{sizes}"'
    tag = (
        f'<img data-media-id="{image.pk}" src="{escape(attrs["src"], quote=True)}" '
        f'alt="{escape(image.alt_text, quote=True)}"{responsive}{dimensions} loading="lazy"'
    )
    if crop:
        name, x, y, zoom = crop
        ratio_style = f"{ratio[0]} / {ratio[1]}" if ratio else "auto"
        tag = (
            f'<span class="text-crop" style="{crop_style(x, y, zoom)};--crop-ratio:{ratio_style}">'
            f'{tag} data-crop="{name}/{x}/{y}/{zoom}"></span>'
        )
    else:
        tag += ">"

    # A span keeps the markup valid for images stored inside paragraphs.
    return (
        f'<span class="text-image" style="--text-image-narrow:{narrow_width}px;--text-image-wide:{wide_width}px">'
        f'{tag}{caption_html}</span>'
    )


def clean_body(value, images=(), *, private=False, render=False, captions=None):
    allowed = {str(image.pk): image for image in images}

    class Images(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.output = []

        def handle_starttag(self, tag, attrs):
            if tag != "img":
                self.output.append(self.get_starttag_text())
                return
            image_attrs = dict(attrs)
            image = allowed.get(image_attrs.get("data-media-id"))
            if not image:
                return
            crop = text_crop(image_attrs.get("data-crop"))
            caption = (captions or {}).get(str(image.pk)) or image.caption
            caption_html = f'<span class="caption">{escape(caption)}</span>' if caption else ""
            if render:
                self.output.append(render_text_image(image, crop, caption_html, private=private))
                return

            route = "/redaktion/medien/" if private else "/medien/"
            tag = f'<img data-media-id="{image.pk}" src="{route}{image.pk}" alt="{escape(image.alt_text, quote=True)}"'
            if crop:
                name, x, y, zoom = crop
                tag += f' data-crop="{name}/{x}/{y}/{zoom}"'
            tag += ">"
            if private and caption_html:
                tag = f'<span class="text-image">{tag}{caption_html}</span>'
            self.output.append(tag)

        def handle_endtag(self, tag):
            if tag != "img":
                self.output.append(f"</{tag}>")

        def handle_data(self, data):
            self.output.append(data)

        def handle_entityref(self, name):
            self.output.append(f"&{name};")

        def handle_charref(self, name):
            self.output.append(f"&#{name};")

    parser = Images()
    parser.feed(sanitize_body(value))
    return "".join(parser.output)
