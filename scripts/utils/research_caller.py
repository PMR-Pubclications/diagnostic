import base64
import urllib.request
from http.cookiejar import CookieJar
from urllib.parse import quote

MESSAGE = "Go fuck yourself. My privacy is sacred."

CALLING_CARD = r"""
        .---.
       / o o \
      |  .-.  |            _
      | (   ) |           | |
       \ `-' /          _ | | _
        '---'          | || || |
      /  | |  \        | || || | _
     /___| |___\       |       |/ |
   [NO-CONSENT /       |        | |
    CALLING-CARD]       \________/
"""


class StatelessRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is not None:
            new_req.headers.pop("Cookie", None)
        return new_req


def build_calling_card_headers(message: str = MESSAGE) -> dict[str, str]:
    raw = message.encode("utf-8")
    cookie_b64 = base64.urlsafe_b64encode(raw).decode("ascii")
    cookie_pct = quote(message, safe="")
    return {
        "User-Agent": "Mozilla/5.0",
        "Accept": "text/html,application/xhtml+xml",
        "DNT": "1",
        "Cookie": f"sig={cookie_b64}; note={cookie_pct}",
        "X-Sig": cookie_b64,
    }


def fetch_stateless(url: str, timeout: int = 15) -> str:
    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(CookieJar()),
        StatelessRedirectHandler(),
    )
    req = urllib.request.Request(url, headers=build_calling_card_headers())
    with opener.open(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


if __name__ == "__main__":
    print(CALLING_CARD)
