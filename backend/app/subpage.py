import json
from urllib.parse import quote


def is_browser(ua: str) -> bool:
    return "mozilla" in ua.lower()


def detect_platform(ua: str) -> str:
    u = ua.lower()
    if "android" in u or "iphone" in u or "ipad" in u or "ios" in u:
        return "mobile"
    return "desktop"


def build_deeplinks(sub_url: str) -> dict[str, str]:
    enc = quote(sub_url, safe="")
    return {
        "verge": f"verge://import/{enc}",
        "singbox": f"sing-box://import-remote-profile?url={enc}",
        "hiddify": f"hiddify://import/{enc}",
        "karing": f"karing://install-config?url={enc}",
        "copy": sub_url,
    }


_ASSET_JS = "/s/assets/sub.js"
_ASSET_CSS = "/s/assets/sub.css"
_ICON_SVG = "/s/branding/verge-app-icon-dark.svg"
_ICON_PNG = "/s/branding/verge-app-icon-1024.png"
_HEAD_BRANDING = (
    f'<link rel="icon" href="{_ICON_SVG}">\n'
    f'<link rel="apple-touch-icon" href="{_ICON_PNG}">'
)


def render_sub_page(
    label: str, sub_url: str, platform: str, usage: dict, alt_sub_url: str | None = None
) -> str:
    payload = {
        "label": label,
        "sub_url": sub_url,
        "platform": platform,
        "deeplinks": build_deeplinks(sub_url),
        "usage": usage,
    }
    if alt_sub_url:
        payload["alt_sub_url"] = alt_sub_url
    # json.dumps escapes quotes; additionally neutralize "</" so a label can
    # never break out of the inline <script> element.
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Подписка · Verge Panel</title>
{_HEAD_BRANDING}
<link rel="stylesheet" href="{_ASSET_CSS}">
<script>window.__SUB__ = {data};</script>
</head>
<body>
<div id="sub"></div>
<script type="module" src="{_ASSET_JS}"></script>
</body>
</html>"""
