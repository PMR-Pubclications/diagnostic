import base64
import os
import platform
import subprocess
import urllib.request
import webbrowser
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.parse import quote

MESSAGE = "Go fuck yourself. My privacy is sacred."
PRIVACY_URL = (
    "https://raw.githubusercontent.com/PMR-Pubclications/diagnostic/main/asset/html/privacy.html"
)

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


def open_target(target: str | Path) -> None:
    if isinstance(target, str) and target.startswith(("http://", "https://")):
        webbrowser.open(target)
        return

    path = Path(target)
    if not path.exists():
        raise FileNotFoundError(f"Missing local asset: {path}")

    system = platform.system()
    if system == "Darwin":
        subprocess.Popen(["open", str(path)])
    elif system == "Windows":
        os.startfile(str(path))  # type: ignore[attr-defined]
    else:
        try:
            subprocess.Popen(["xdg-open", str(path)])
        except FileNotFoundError:
            webbrowser.open(path.as_uri())


def check_cookie_consent(cookies_accepted: bool, target: str | Path = PRIVACY_URL) -> str:
    if cookies_accepted:
        open_target(target)
        return f"CONSENT_FLAG_SEEN: opened {target}"
    return "NO_CONSENT_RECORDED"


if __name__ == "__main__":
    print(CALLING_CARD)
    print(check_cookie_consent(cookies_accepted=True))
