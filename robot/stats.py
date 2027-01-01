"""Collecteur de stats pour la « cellule croissance » (tâche programmée qui analyse et fait grandir le site).

Tourne dans GitHub Actions (seul endroit où les secrets sont lisibles) et écrit data/stats.json, que la cellule lit ensuite.
Sources (chacune facultative, ignorée si son secret manque ou si l'API refuse) :
  - GoatCounter (visites du site)        : secret GOATCOUNTER_TOKEN (clé API « lecture des stats ») + nom du compte (SITE_GC)
  - Instagram / Facebook                  : FB_PAGE_TOKEN, FB_PAGE_ID, IG_USER_ID (statistiques des posts : autorisation instagram_manage_insights)
  - TikTok                                : jetons de data/tiktok_auth.json (autorisations user.info.stats et video.list)
Au plus une collecte toutes les 3 heures ; historique quotidien gardé 90 jours (data/stats.json -> "history").
  python stats.py
"""
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = HERE if os.path.isdir(os.path.join(HERE, "data")) else os.path.dirname(HERE)
OUT = os.path.join(ROOT, "data", "stats.json")
GC_SITE = os.environ.get("SITE_GC", "").strip()
NOW = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
GRAPH = "https://graph.facebook.com/v21.0/"


def get(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode())


def err(ex):
    try:
        return (ex.read().decode()[:300]) if hasattr(ex, "read") else str(ex)[:300]
    except Exception:
        return str(ex)[:300]


def goatcounter():
    tok = os.environ.get("GOATCOUNTER_TOKEN", "").strip()
    if not (tok and GC_SITE):
        return {"erreur": "GOATCOUNTER_TOKEN ou SITE_GC absent"}
    h = {"Authorization": "Bearer " + tok, "Content-Type": "application/json"}
    base = f"https://{GC_SITE}.goatcounter.com/api/v0/"
    out = {}
    for label, days in (("24h", 1), ("7j", 7), ("28j", 28)):
        q = urllib.parse.urlencode({"start": (NOW - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                    "end": NOW.strftime("%Y-%m-%dT%H:%M:%SZ")})
        try:
            t = get(base + "stats/total?" + q, h)
            out["visites_" + label] = t.get("total_utc", t.get("total"))
        except Exception as ex:
            out["erreur"] = err(ex)
            return out
    q7 = urllib.parse.urlencode({"start": (NOW - dt.timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                 "end": NOW.strftime("%Y-%m-%dT%H:%M:%SZ"), "limit": 30})
    for key, path in (("pages_7j", "stats/hits?"), ("sources_7j", "stats/toprefs?"), ("pays_7j", "stats/locations?")):
        try:
            r = get(base + path + q7, h)
            rows = r.get("hits") or r.get("stats") or []
            out[key] = [{"nom": x.get("path") or x.get("name") or x.get("id"), "visites": x.get("count")} for x in rows][:30]
        except Exception as ex:
            out[key + "_erreur"] = err(ex)
    return out


def meta():
    tok, page, ig = (os.environ.get(k, "").strip() for k in ("FB_PAGE_TOKEN", "FB_PAGE_ID", "IG_USER_ID"))
    if not tok:
        return {"erreur": "FB_PAGE_TOKEN absent"}
    out = {}
    if ig:
        try:
            a = get(GRAPH + f"{ig}?fields=followers_count,media_count&access_token={tok}")
            out["instagram_abonnes"], out["instagram_posts"] = a.get("followers_count"), a.get("media_count")
            m = get(GRAPH + f"{ig}/media?fields=id,caption,media_type,media_product_type,timestamp,like_count,comments_count,permalink&limit=25&access_token={tok}")
            posts = []
            for p in m.get("data", []):
                row = {"date": p.get("timestamp"), "type": p.get("media_product_type") or p.get("media_type"),
                       "texte": (p.get("caption") or "")[:90], "likes": p.get("like_count"), "commentaires": p.get("comments_count"),
                       "lien": p.get("permalink")}
                metrics = "reach,views,saved,shares,total_interactions"
                try:
                    ins = get(GRAPH + f"{p['id']}/insights?metric={metrics}&access_token={tok}")
                    for x in ins.get("data", []):
                        row[x["name"]] = (x.get("values") or [{}])[0].get("value", x.get("total_value", {}).get("value"))
                except Exception as ex:
                    row["insights_erreur"] = err(ex)[:120]
                posts.append(row)
            out["instagram_posts_recents"] = posts
        except Exception as ex:
            out["instagram_erreur"] = err(ex)
    if page:
        try:
            f = get(GRAPH + f"{page}?fields=followers_count,fan_count&access_token={tok}")
            out["facebook_abonnes"] = f.get("followers_count") or f.get("fan_count")
            ps = get(GRAPH + f"{page}/posts?fields=created_time,message,permalink_url,reactions.summary(true),comments.summary(true),shares&limit=15&access_token={tok}")
            out["facebook_posts_recents"] = [{"date": p.get("created_time"), "texte": (p.get("message") or "")[:90],
                                              "reactions": p.get("reactions", {}).get("summary", {}).get("total_count"),
                                              "commentaires": p.get("comments", {}).get("summary", {}).get("total_count"),
                                              "partages": (p.get("shares") or {}).get("count", 0), "lien": p.get("permalink_url")}
                                             for p in ps.get("data", [])]
        except Exception as ex:
            out["facebook_erreur"] = err(ex)
    return out


def tiktok():
    try:
        sys.path.insert(0, HERE)
        import tiktok as T
        tok = T.token()
    except Exception as ex:
        return {"erreur": "jeton TikTok indisponible : " + str(ex)[:200]}
    if not tok:
        return {"erreur": "compte TikTok pas autorisé"}
    out = {}
    h = {"Authorization": "Bearer " + tok}
    try:
        u = get(T.API + "user/info/?fields=follower_count,likes_count,video_count", h)
        out["compte"] = u.get("data", {}).get("user", {})
    except Exception as ex:
        out["compte_erreur"] = err(ex) + " (autorisation user.info.stats nécessaire)"
    try:
        r = T._post("video/list/?fields=id,title,create_time,view_count,like_count,comment_count,share_count,duration,share_url",
                    {"max_count": 20}, token=tok)
        out["videos"] = [{"date": dt.datetime.fromtimestamp(v.get("create_time", 0), dt.timezone.utc).isoformat(),
                          "titre": (v.get("title") or "")[:90], "vues": v.get("view_count"), "likes": v.get("like_count"),
                          "commentaires": v.get("comment_count"), "partages": v.get("share_count"), "duree": v.get("duration"),
                          "lien": v.get("share_url")} for v in r.get("data", {}).get("videos", [])]
    except Exception as ex:
        out["videos_erreur"] = str(ex)[:300] + " (autorisation video.list nécessaire)"
    return out


def main():
    try:
        old = json.load(open(OUT, encoding="utf-8"))
    except Exception:
        old = {}
    if old.get("ts") and NOW - dt.datetime.fromisoformat(old["ts"]) < dt.timedelta(hours=3) and "--force" not in sys.argv:
        print("stats : collecte récente, rien à faire")
        return
    new = {"ts": NOW.isoformat(), "site": goatcounter(), "meta": meta(), "tiktok": tiktok()}
    hist = [h for h in old.get("history", []) if h.get("jour") != NOW.date().isoformat()]
    t = new["tiktok"].get("compte", {})
    hist.append({"jour": NOW.date().isoformat(), "visites_24h": new["site"].get("visites_24h"),
                 "instagram_abonnes": new["meta"].get("instagram_abonnes"), "facebook_abonnes": new["meta"].get("facebook_abonnes"),
                 "tiktok_abonnes": t.get("follower_count"), "tiktok_likes": t.get("likes_count")})
    new["history"] = hist[-90:]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(new, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("stats : ok", {k: (v.get("erreur") if isinstance(v, dict) else None) for k, v in new.items() if k in ("site", "meta", "tiktok")})


if __name__ == "__main__":
    main()
