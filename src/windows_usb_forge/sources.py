"""Official Microsoft download pages. Only microsoft.com hosts are allowed."""
from urllib.parse import urlparse

ALLOWED_HOSTS = ("microsoft.com",)

OFFICIAL_URLS = {
    "11": "https://www.microsoft.com/software-download/windows11",
    "10": "https://www.microsoft.com/software-download/windows10",
}


def is_allowed_url(url):
    """True only for https URLs whose host is microsoft.com or a subdomain."""
    try:
        parts = urlparse(url)
        host = (parts.hostname or "").lower().rstrip(".")
        port = parts.port
    except ValueError:
        return False
    if parts.scheme != "https" or parts.username or parts.password:
        return False
    if port not in (None, 443):
        return False
    return any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS)


def official_url(version):
    url = OFFICIAL_URLS[str(version)]
    assert is_allowed_url(url)
    return url
