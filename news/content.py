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
            if image:
                crop = text_crop(image_attrs.get("data-crop"))
                route = "/redaktion/medien/" if private else "/medien/"
                tag = f'<img data-media-id="{image.pk}" src="{route}{image.pk}" alt="{escape(image.alt_text, quote=True)}">'
                if render:
                    from .image_variants import image_attributes
                    attrs = image_attributes(image, private=private)
                    tag = f'<img data-media-id="{image.pk}" src="{escape(attrs["src"], quote=True)}" alt="{escape(image.alt_text, quote=True)}">'
                    if attrs["srcset"]:
                        # WebKit can lay out lazy images with sizes="auto" in a 300×150 box.
                        tag = tag[:-1] + f' srcset="{escape(attrs["srcset"], quote=True)}" sizes="(min-width: 808px) 760px, (min-width: 480px) calc(100vw - 48px), calc(100vw - 32px)">'
                    # Inline-safe wrapper: editor images may be inside a paragraph.
                    dimensions = f' width="{image.width}" height="{image.height}" loading="lazy"'
                    tag = tag[:-1] + dimensions + ">"
                if crop:
                    ratio, x, y, zoom = crop
                    tag = tag[:-1] + f' data-crop="{ratio}/{x}/{y}/{zoom}">'
                    if render:
                        ratio_value = TEXT_RATIOS[ratio] or f"{image.width} / {image.height}"
                        tag = f'<span class="text-crop" style="{crop_style(x, y, zoom)};--crop-ratio:{ratio_value}">{tag}</span>'
                caption = (captions or {}).get(str(image.pk)) or image.caption
                if (private or render) and caption:
                    tag = f'<span class="text-image">{tag}<span class="caption">{escape(caption)}</span></span>'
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
