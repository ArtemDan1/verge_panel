from unittest.mock import patch, MagicMock

from app.reloader import AdminApiReloader


def test_admin_reloader_posts_caddyfile_to_load():
    r = AdminApiReloader(admin_url="http://caddy:2019")
    with patch("app.reloader.urllib.request.urlopen") as urlopen, \
         patch("app.reloader.urllib.request.Request") as Request:
        Request.return_value = MagicMock()
        r.reload("CONFIG-TEXT")
    args, kwargs = Request.call_args
    assert args[0] == "http://caddy:2019/load"
    assert kwargs["data"] == b"CONFIG-TEXT"
    assert kwargs["headers"]["Content-Type"] == "text/caddyfile"
    assert kwargs["method"] == "POST"
    urlopen.assert_called_once()
