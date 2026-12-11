import html
import re
from html.parser import HTMLParser
from urllib.parse import urlparse

from django import template
from django.utils.safestring import mark_safe
from markdown import markdown

from blog.models import strip_markdown_plain

register = template.Library()

ALLOWED_TAGS = {
    "p", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6",
    "strong", "b", "em", "i", "del", "s", "mark", "small", "sub", "sup",
    "blockquote", "ul", "ol", "li", "dl", "dt", "dd",
    "pre", "code", "a", "img",
    "table", "thead", "tbody", "tfoot", "tr", "th", "td",
    "div", "span", "input",
}
VOID_TAGS = {"br", "hr", "img", "input"}
ALLOWED_ATTRS = {
    "a": {"href", "title", "target", "rel"},
    "img": {"src", "alt", "title", "loading"},
    "h1": {"id"}, "h2": {"id"}, "h3": {"id"}, "h4": {"id"}, "h5": {"id"}, "h6": {"id"},
    "code": {"class"}, "pre": {"class"},
    "th": {"style", "align"}, "td": {"style", "align"},
    "div": {"class"}, "span": {"class"}, "li": {"class"}, "ul": {"class"},
    "input": {"type", "checked", "disabled", "class"},
}
SAFE_SCHEMES = {"http", "https", "mailto", ""}


def _is_safe_url(value: str) -> bool:
    v = (value or "").strip()
    if not v:
        return False
    if v.startswith(("/", "#")):
        return True
    parsed = urlparse(v)
    return parsed.scheme.lower() in SAFE_SCHEMES


class _SafeHTMLSanitizer(HTMLParser):
    """پاک‌سازی امن خروجی HTML مارک‌داون در برابر حملات XSS بدون نیاز به پکیج خارجی."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.parts = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in ("script", "style", "iframe", "object", "embed", "svg"):
            self._skip_depth += 1
            return
        if self._skip_depth > 0 or tag not in ALLOWED_TAGS:
            return

        allowed = ALLOWED_ATTRS.get(tag, set())
        clean_attrs = []
        has_rel = False
        is_external = False

        for k, v in attrs:
            k_low = (k or "").lower()
            if k_low not in allowed or k_low.startswith("on"):
                continue
            val = "" if v is None else str(v)
            if k_low in ("href", "src"):
                if not _is_safe_url(val):
                    continue
                if k_low == "href" and val.startswith(("http://", "https://")):
                    is_external = True
            if k_low == "type" and tag == "input" and val.lower() != "checkbox":
                continue
            if k_low == "rel":
                has_rel = True
            if k_low == "style":
                if not re.fullmatch(r"text-align\s*:\s*(left|right|center)\s*;?", val.strip().lower()):
                    continue
            clean_attrs.append((k_low, html.escape(val, quote=True)))

        if tag == "img" and not any(k == "loading" for k, _ in clean_attrs):
            clean_attrs.append(("loading", "lazy"))
        if tag == "a" and is_external:
            if not any(k == "target" for k, _ in clean_attrs):
                clean_attrs.append(("target", "_blank"))
            if not has_rel:
                clean_attrs.append(("rel", "noopener noreferrer nofollow"))

        attr_str = "".join(f' {k}="{v}"' for k, v in clean_attrs)
        if tag in VOID_TAGS:
            self.parts.append(f"<{tag}{attr_str} />")
        else:
            self.parts.append(f"<{tag}{attr_str}>")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in ("script", "style", "iframe", "object", "embed", "svg"):
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if self._skip_depth > 0 or tag not in ALLOWED_TAGS or tag in VOID_TAGS:
            return
        self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        if self._skip_depth == 0:
            self.parts.append(html.escape(data, quote=False))

    def handle_entityref(self, name):
        if self._skip_depth == 0:
            self.parts.append(f"&{name};")

    def handle_charref(self, name):
        if self._skip_depth == 0:
            self.parts.append(f"&#{name};")


def render_safe_markdown(text: str) -> str:
    raw_html = markdown(
        str(text or ""),
        extensions=["extra", "nl2br", "sane_lists", "toc"],
        extension_configs={"toc": {"permalink": False}},
    )
    raw_html = re.sub(
        r"<li>\s*\[\s\]\s*",
        '<li class="wj-md-task"><input type="checkbox" disabled="disabled" class="wj-md-check" /> ',
        raw_html,
    )
    raw_html = re.sub(
        r"<li>\s*\[[xX]\]\s*",
        '<li class="wj-md-task is-done"><input type="checkbox" checked="checked" disabled="disabled" class="wj-md-check" /> ',
        raw_html,
    )
    sanitizer = _SafeHTMLSanitizer()
    sanitizer.feed(raw_html)
    sanitizer.close()
    return "".join(sanitizer.parts)


@register.filter(name="markdown")
def to_markdown(text):
    return mark_safe(render_safe_markdown(text))


@register.filter(name="plain_excerpt")
def plain_excerpt(text, max_chars=160):
    plain = strip_markdown_plain(text)
    try:
        limit = int(max_chars)
    except (TypeError, ValueError):
        limit = 160
    return (plain[:limit].rstrip() + "…") if len(plain) > limit else plain
