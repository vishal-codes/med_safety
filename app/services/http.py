# app/services/http.py
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from app.config import HTTP_TIMEOUT

# One shared session with keep-alive and retries
_session = requests.Session()
_session.headers.update({
    "User-Agent": "med-safety-checker/0.1",
    "Accept-Encoding": "gzip, deflate",
})

retries = Retry(
    total=3,                 # overall retries
    connect=3,               # handshake/connect retries
    read=3,                  # read retries
    backoff_factor=0.5,      # 0.5s, 1s, 2s...
    status_forcelist=[429, 500, 502, 503, 504],
    allowed_methods={"GET"},
    raise_on_status=False,
)
adapter = HTTPAdapter(max_retries=retries, pool_connections=8, pool_maxsize=8)
_session.mount("https://", adapter)
_session.mount("http://", adapter)

def get_json(url, params=None, headers=None):
    try:
        r = _session.get(url, params=params or {}, headers=headers or {}, timeout=HTTP_TIMEOUT)
        r.raise_for_status()
        return r.json()
    except requests.RequestException:
        # Return None so callers can gracefully skip/continue
        return None

def get_xml_text(url, params=None):
    try:
        r = _session.get(url, params=params or {}, timeout=HTTP_TIMEOUT)
        r.raise_for_status()
        return r.text
    except requests.RequestException:
        return ""  # empty string = "no label text available"
