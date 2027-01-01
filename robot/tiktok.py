"""Envoi des reels XibaarFoot en BROUILLON dans la boîte de réception TikTok (API officielle, mode « Upload »).

TikTok refuse la publication publique automatique pour un outil qui ne sert qu'à son propre compte :
le robot envoie donc chaque reel en brouillon, Yann ajoute un son tendance et publie depuis l'appli (1 minute).

Secrets GitHub : TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET (clés de la SANDBOX de l'appli « XibaarFoot Publisher »).

  python robot/tiktok.py url          -> affiche le lien d'autorisation (à ouvrir une fois, connecté à @xibaarfoot)
  python robot/tiktok.py auth CODE    -> échange le code contre les jetons (enregistrés chiffrés dans data/tiktok_auth.json)
  python robot/tiktok.py send         -> envoie en brouillon les reels de robot/social_special.json dont l'heure est passée

Les jetons sont chiffrés avec une clé dérivée du secret client : le dépôt ne contient rien d'utilisable sans les secrets.
data/tiktok.json garde la trace des reels déjà envoyés (jamais deux fois le même).
"""
import base64
import datetime as dt
import hashlib
import json
import os
import sys
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUTH = os.path.join(ROOT, "data", "tiktok_auth.json")
STATE = os.path.join(ROOT, "data", "tiktok.json")
SPECIAL = os.path.join(ROOT, "robot", "social_special.json")
REDIRECT = "https://xibaarfoot.live/tiktok-callback.html"
SCOPES = "user.info.basic,user.info.stats,video.list,video.upload"   # stats (cellule croissance) + envoi en brouillon
API = "https://open.tiktokapis.com/v2/"
KEY = os.environ.get("TIKTOK_CLIENT_KEY", "").strip()
SECRET = os.environ.get("TIKTOK_CLIENT_SECRET", "").strip()
MAX_AGE_H = 36          # on n'envoie pas les vieux reels (seulement ceux programmés dans les 36 dernières heures)


def _fernet():
    from cryptography.fernet import Fernet
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("xibaarfoot-tiktok|" + SECRET).encode()).digest()))


def _load(p, d):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return d


def _save(p, v):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(v, f, ensure_ascii=False, indent=1)


def _post(path, data=None, token=None, form=False):
    if form:
        body = urllib.parse.urlencode(data).encode()
        head = {"Content-Type": "application/x-www-form-urlencoded"}
    else:
        body = json.dumps(data or {}).encode()
        head = {"Content-Type": "application/json; charset=UTF-8"}
    if token:
        head["Authorization"] = "Bearer " + token
    req = urllib.request.Request(API + path, data=body, headers=head, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as ex:
        txt = ex.read().decode()[:500]
        raise RuntimeError(f"HTTP {ex.code} {path} : {txt}")


def _store_tokens(t):
    if not t.get("access_token"):
        raise RuntimeError("réponse TikTok sans jeton : " + json.dumps(t)[:300])
    now = dt.datetime.now(dt.timezone.utc)
    rec = {"access_token": t["access_token"], "refresh_token": t["refresh_token"], "open_id": t.get("open_id", ""),
           "scope": t.get("scope", ""), "access_exp": (now + dt.timedelta(seconds=int(t.get("expires_in", 86400)) - 300)).isoformat(),
           "refresh_exp": (now + dt.timedelta(seconds=int(t.get("refresh_expires_in", 31536000)))).isoformat()}
    _save(AUTH, {"_aide": "Jetons TikTok chiffrés (voir robot/tiktok.py). Ne pas modifier à la main.",
                 "enc": _fernet().encrypt(json.dumps(rec).encode()).decode(), "updated": now.isoformat(),
                 "refresh_exp": rec["refresh_exp"]})
    return rec


def url():
    q = {"client_key": KEY, "scope": SCOPES, "response_type": "code", "redirect_uri": REDIRECT, "state": "xibaarfoot"}
    return "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode(q)


def auth(code):
    code = urllib.parse.unquote(code.strip())
    t = _post("oauth/token/", {"client_key": KEY, "client_secret": SECRET, "code": code,
                               "grant_type": "authorization_code", "redirect_uri": REDIRECT}, form=True)
    rec = _store_tokens(t)
    print("TikTok connecté. Autorisations :", rec["scope"], "· renouvellement avant le", rec["refresh_exp"][:10])


def token():
    a = _load(AUTH, {})
    if not a.get("enc"):
        return None
    rec = json.loads(_fernet().decrypt(a["enc"].encode()).decode())
    if dt.datetime.fromisoformat(rec["access_exp"]) > dt.datetime.now(dt.timezone.utc):
        return rec["access_token"]
    t = _post("oauth/token/", {"client_key": KEY, "client_secret": SECRET, "grant_type": "refresh_token",
                               "refresh_token": rec["refresh_token"]}, form=True)
    return _store_tokens(t)["access_token"]


def _live(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, method="HEAD"), timeout=20) as r:
            return r.status == 200
    except Exception:
        return False


def upload_draft(tok, path):
    size = os.path.getsize(path)
    if size > 64 * 1024 * 1024:
        raise RuntimeError("vidéo trop lourde pour un envoi en un bloc")
    r = _post("post/publish/inbox/video/init/", {"source_info": {"source": "FILE_UPLOAD", "video_size": size,
                                                                  "chunk_size": size, "total_chunk_count": 1}}, token=tok)
    if (r.get("error") or {}).get("code") not in (None, "ok"):
        raise RuntimeError("init : " + json.dumps(r["error"])[:300])
    d = r["data"]
    with open(path, "rb") as f:
        body = f.read()
    req = urllib.request.Request(d["upload_url"], data=body, method="PUT", headers={
        "Content-Type": "video/mp4", "Content-Length": str(size), "Content-Range": f"bytes 0-{size - 1}/{size}"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        resp.read()
    return d["publish_id"]


def send():
    if not (KEY and SECRET):
        print("tiktok : secrets absents, rien à faire")
        return
    if not _load(AUTH, {}).get("enc"):
        print("tiktok : compte pas encore autorisé (lancer le workflow « Connexion TikTok »)")
        return
    now = dt.datetime.now(dt.timezone.utc)
    st = _load(STATE, {"_aide": "Reels déjà envoyés en brouillon TikTok : id -> publish_id.", "done": {}})
    done = st.setdefault("done", {})
    tok = None
    for p in _load(SPECIAL, {}).get("posts", []):
        if not p.get("reel") or p["id"] in done:
            continue
        nb = p.get("not_before")
        if not nb:
            continue
        t0 = dt.datetime.fromisoformat(nb)
        if t0 > now or now - t0 > dt.timedelta(hours=MAX_AGE_H):
            continue
        if p.get("wait_url") and not _live(p["wait_url"]):
            continue
        f = os.path.join(ROOT, "static", p["reel"])
        ft = f[:-4] + "-tiktok.mp4" if f.endswith("-reel.mp4") else ""
        if ft and os.path.exists(ft):           # version TikTok sans la mention « Contenu généré par IA » (étiquette activée sur TikTok)
            f = ft
        if not os.path.exists(f):
            continue
        try:
            tok = tok or token()
            pid = upload_draft(tok, f)
            done[p["id"]] = {"publish_id": pid, "sent": now.isoformat()}
            print("tiktok : brouillon envoyé", p["id"], pid)
        except Exception as ex:
            print("::warning::tiktok", p["id"], str(ex)[:300])
    _save(STATE, st)


def status():
    """Affiche l'état de traitement TikTok des derniers brouillons envoyés."""
    tok = token()
    for k, v in list(_load(STATE, {}).get("done", {}).items())[-6:]:
        try:
            r = _post("post/publish/status/fetch/", {"publish_id": v["publish_id"]}, token=tok)
            print("tiktok statut", k, json.dumps(r.get("data", {})), json.dumps(r.get("error", {})))
        except Exception as ex:
            print("tiktok statut", k, str(ex)[:300])


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "send"
    if cmd == "url":
        print(url())
    elif cmd == "status":
        status()
    elif cmd == "auth":
        auth(sys.argv[2])
    else:
        send()
