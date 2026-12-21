"""Spotify: OAuth + musica tocando. Tudo salvo no registro do Windows."""
import base64
import json
import webbrowser
import winreg
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import requests

API = "https://api.spotify.com/v1"
AUTH = "https://accounts.spotify.com"
SCOPES = "user-read-currently-playing user-read-playback-state"
REDIRECT = "http://127.0.0.1:8080/callback"
REG_KEY = r"Software\Spomierfy"
OLD_REG_KEY = r"Software\WomierSpotifyLCD"


def _migrate():
    """Traz as configuracoes do nome antigo para o novo (sem perder nada)."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY) as k:
            winreg.QueryValueEx(k, "client_id")
        return
    except FileNotFoundError:
        pass
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, OLD_REG_KEY) as old:
            i = 0
            while True:
                try:
                    name, value, _ = winreg.EnumValue(old, i)
                    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_KEY) as new:
                        winreg.SetValueEx(new, name, 0, winreg.REG_SZ, str(value))
                    i += 1
                except OSError:
                    break
    except FileNotFoundError:
        pass


_migrate()


def reg_get(name, default=None):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY) as k:
            v, _ = winreg.QueryValueEx(k, name)
            return v
    except FileNotFoundError:
        return default


def reg_set(name, value):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_KEY) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_SZ, str(value))


def reg_delete(name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, name)
    except FileNotFoundError:
        pass


def has_config():
    return bool(reg_get("client_id") and reg_get("client_secret"))


def has_token():
    return bool(reg_get("token_json"))


def get_config():
    return {
        "client_id": reg_get("client_id", ""),
        "client_secret": reg_get("client_secret", ""),
    }


def save_config(client_id, client_secret):
    reg_set("client_id", client_id.strip())
    reg_set("client_secret", client_secret.strip())


def load_tokens():
    raw = reg_get("token_json")
    return json.loads(raw) if raw else None


def save_tokens(data):
    reg_set("token_json", json.dumps(data))


class _CallbackHandler(BaseHTTPRequestHandler):
    code = None

    def do_GET(self):
        q = parse_qs(urlparse(self.path).query)
        _CallbackHandler.code = q.get("code", [None])[0]
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(
            "<h1>OK! Voce pode fechar esta aba e voltar ao app.</h1>".encode("utf-8")
        )

    def log_message(self, *_):
        pass


def authorize():
    if not has_config():
        raise RuntimeError("Configure o Client ID e o Client Secret no menu Configuracoes")

    cfg = get_config()
    url = AUTH + "/authorize?" + urlencode({
        "client_id": cfg["client_id"],
        "response_type": "code",
        "redirect_uri": REDIRECT,
        "scope": SCOPES,
        "state": "womier-lcd",
    })
    print("Abrindo o navegador para autorizar o Spotify...")
    webbrowser.open(url)
    server = HTTPServer(("127.0.0.1", 8080), _CallbackHandler)
    server.timeout = 120
    while _CallbackHandler.code is None:
        server.handle_request()
    code = _CallbackHandler.code

    basic = base64.b64encode(
        f"{cfg['client_id']}:{cfg['client_secret']}".encode()
    ).decode()
    r = requests.post(AUTH + "/api/token", data={
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT,
    }, headers={"Authorization": f"Basic {basic}"}, timeout=20)
    r.raise_for_status()
    save_tokens(r.json())
    print("Token salvo no registro do Windows")
    return r.json()


def get_access_token():
    tokens = load_tokens()
    if not tokens:
        return authorize()["access_token"]
    cfg = get_config()
    basic = base64.b64encode(
        f"{cfg['client_id']}:{cfg['client_secret']}".encode()
    ).decode()
    r = requests.post(AUTH + "/api/token", data={
        "grant_type": "refresh_token",
        "refresh_token": tokens["refresh_token"],
    }, headers={"Authorization": f"Basic {basic}"}, timeout=20)
    if r.status_code != 200:
        return authorize()["access_token"]
    data = r.json()
    data.setdefault("refresh_token", tokens["refresh_token"])
    save_tokens(data)
    return data["access_token"]


class RateLimited(Exception):
    """Spotify devolveu 429; `retry_after` em segundos."""

    def __init__(self, retry_after):
        self.retry_after = retry_after
        super().__init__(f"rate limit: {retry_after}s")


def currently_playing():
    """Retorna (cover_url, track_id, titulo, artista, album, progress_ms, duration_ms)."""
    token = get_access_token()
    r = requests.get(API + "/me/player/currently-playing", headers={
        "Authorization": f"Bearer {token}"
    }, timeout=20)
    if r.status_code == 429:
        try:
            retry = int(r.headers.get("Retry-After", "30"))
        except (TypeError, ValueError):
            retry = 30
        # limita a 5 min por tentativa (mesmo que o Spotify peça mais)
        raise RateLimited(min(300, max(5, retry)))
    if r.status_code in (204, 404) or not r.content:
        return None
    r.raise_for_status()
    j = r.json()
    item = j.get("item")
    if not item or j.get("is_playing") is False:
        return None
    images = item["album"].get("images") or []
    if not images:
        return None
    artist = ", ".join(a["name"] for a in item["artists"])
    return (images[0]["url"], item["id"], item["name"], artist,
            item["album"]["name"], j.get("progress_ms", 0), item["duration_ms"])


def download_cover(url):
    return requests.get(url, timeout=20).content
