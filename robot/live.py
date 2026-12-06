#!/usr/bin/env python3
"""Scores en direct XibaarFoot.

Lancé toutes les 30 minutes par .github/workflows/live.yml :
- s'il n'y a aucun match (Ligue 1 / Ligue 2 SN, Sénégal, CAN) dans l'heure qui vient, il s'arrête tout de suite ;
- sinon il reste allumé pendant les matchs, relit les scores chaque minute et publie live.json
  sur la branche « live » du dépôt. La page d'accueil lit ce fichier toutes les 90 secondes
  et met les tuiles à jour sans recharger la page.

Bibliothèque standard uniquement. Test local sans publier : python robot/live.py --once
"""
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402  (parse_scoresn, fetch, SCORESN…)

ESPN = "https://site.api.espn.com/apis/site/v2/sports/soccer/{lg}/scoreboard?dates={d}"
# CAN : tous les matchs ; autres compétitions : seulement ceux du Sénégal
LEAGUES = {"caf.nations": "CAN", "caf.nations_qual": "Qualif. CAN", "fifa.worldq.caf": "Qualif. Mondial",
           "fifa.friendly": "Amical", "fifa.world": "Coupe du monde"}
FR = {"Senegal": "Sénégal", "Ivory Coast": "Côte d'Ivoire", "Cote d'Ivoire": "Côte d'Ivoire", "Morocco": "Maroc",
      "Algeria": "Algérie", "Tunisia": "Tunisie", "Egypt": "Égypte", "Cameroon": "Cameroun", "Guinea": "Guinée",
      "Guinea-Bissau": "Guinée-Bissau", "Equatorial Guinea": "Guinée équatoriale", "Gambia": "Gambie",
      "The Gambia": "Gambie", "Mauritania": "Mauritanie", "South Africa": "Afrique du Sud", "Nigeria": "Nigeria",
      "Ghana": "Ghana", "Mali": "Mali", "Burkina Faso": "Burkina Faso", "Cape Verde": "Cap-Vert",
      "Cape Verde Islands": "Cap-Vert", "DR Congo": "RD Congo", "Congo DR": "RD Congo", "Congo": "Congo",
      "Zambia": "Zambie", "Uganda": "Ouganda", "Tanzania": "Tanzanie", "Kenya": "Kenya", "Ethiopia": "Éthiopie",
      "Sudan": "Soudan", "Libya": "Libye", "Angola": "Angola", "Mozambique": "Mozambique", "Zimbabwe": "Zimbabwe",
      "Benin": "Bénin", "Togo": "Togo", "Niger": "Niger", "Gabon": "Gabon", "Comoros": "Comores",
      "Madagascar": "Madagascar", "Namibia": "Namibie", "Botswana": "Botswana", "Sierra Leone": "Sierra Leone",
      "Liberia": "Liberia", "France": "France", "Brazil": "Brésil", "Spain": "Espagne", "Germany": "Allemagne",
      "England": "Angleterre", "Portugal": "Portugal", "Belgium": "Belgique", "Netherlands": "Pays-Bas",
      "Italy": "Italie", "Argentina": "Argentine", "United States": "États-Unis", "Mexico": "Mexique",
      "Japan": "Japon", "South Korea": "Corée du Sud", "Saudi Arabia": "Arabie saoudite"}
LIVE_FILE = "live.json"
TICK = 60                       # secondes entre deux lectures
MAX_RUN = 5 * 3600 + 20 * 60    # une tâche GitHub est coupée à 6 h


def now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def state_sn(m):
    st = (m.get("status") or "").lower()
    if st in ("", "scheduled", "postponed", "cancelled"):
        return "pre"
    if st in ("completed", "finished", "ended", "ft"):
        return "post"
    return "in"


def scoresn():
    out = []
    for url, comp in ((build.SCORESN, "Ligue 1 SN"), (build.SCORESN2, "Ligue 2 SN")):
        try:
            data = build.parse_scoresn(build.fetch(url), comp)
        except Exception as ex:  # une source en panne ne bloque pas l'autre
            print("   Score.sn", comp, type(ex).__name__, str(ex)[:100])
            continue
        for m in data["matches"]:
            sc = [x.strip() for x in (m.get("score") or "").split("–")]
            out.append({"src": "sn", "comp": m["comp"].replace(" SN · ", " · "), "home": m["home"], "away": m["away"],
                        "date": m["date"], "state": state_sn(m), "min": m.get("minute", ""),
                        "hs": sc[0] if len(sc) == 2 else "", "as": sc[1] if len(sc) == 2 else ""})
    return out


def espn(day):
    out = []
    for lg, comp in LEAGUES.items():
        try:
            req = urllib.request.Request(ESPN.format(lg=lg, d=day.strftime("%Y%m%d")), headers={"User-Agent": build.UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                evs = json.load(r).get("events") or []
        except Exception as ex:
            print("   ESPN", lg, type(ex).__name__)
            continue
        for ev in evs:
            try:
                c = ev["competitions"][0]
                side = {t["homeAway"]: t for t in c["competitors"]}
                h, a = side["home"]["team"]["displayName"], side["away"]["team"]["displayName"]
            except (KeyError, IndexError, TypeError):
                continue
            if lg != "caf.nations" and "Senegal" not in (h, a):
                continue
            st = ev.get("status", {}).get("type", {})
            state = st.get("state", "pre")
            mn = ""
            if state == "in":
                mn = "MT" if st.get("shortDetail", "").upper() in ("HT", "HALFTIME") else ev["status"].get("displayClock", "")
            out.append({"src": "espn", "comp": comp, "home": FR.get(h, h), "away": FR.get(a, a),
                        "date": (ev.get("date") or "")[:16], "state": state, "min": mn,
                        "hs": side["home"].get("score", "") if state != "pre" else "",
                        "as": side["away"].get("score", "") if state != "pre" else ""})
    return out


def collect():
    t = now()
    ms = scoresn() + espn(t)
    keep = []
    for m in ms:
        try:
            ko = dt.datetime.fromisoformat(m["date"]).replace(tzinfo=dt.timezone.utc)
        except ValueError:
            continue
        m["_ko"] = ko
        if t - dt.timedelta(hours=14) <= ko <= t + dt.timedelta(hours=14):
            keep.append(m)
    return keep


def active(ms, ahead=dt.timedelta(minutes=15)):
    """Un match est en cours, ou commence bientôt, ou devrait être en cours (source en retard)."""
    t = now()
    return [m for m in ms if m["state"] == "in"
            or (m["state"] == "pre" and m["_ko"] - ahead <= t <= m["_ko"] + dt.timedelta(hours=2, minutes=30))]


def payload(ms):
    return {"updated": now().isoformat(),
            "matches": [{k: v for k, v in m.items() if not k.startswith("_")} for m in sorted(ms, key=lambda m: m["date"])]}


def publish(data):
    """Un seul commit, poussé de force sur la branche « live » (pas d'historique qui grossit)."""
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GH_TOKEN")
    if not repo or not token:
        print(json.dumps(data, ensure_ascii=False, indent=1)[:3000])
        return
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, LIVE_FILE), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        git = ["git", "-C", d, "-c", "user.name=xibaarfoot-robot", "-c", "user.email=robot@xibaarfoot.live"]
        for cmd in (["init", "-q", "-b", "live"], ["add", LIVE_FILE], ["commit", "-q", "-m", "Scores en direct [skip ci]"],
                    ["push", "-q", "-f", f"https://x-access-token:{token}@github.com/{repo}.git", "live"]):
            r = subprocess.run(git + cmd, capture_output=True, text=True)
            if r.returncode:
                print("   git", cmd[0], "échec :", (r.stderr or "").replace(token, "***")[:200])
                return


def main():
    start = time.time()
    ms = collect()
    print(f"{len(ms)} match(s) aujourd'hui ; {len(active(ms, dt.timedelta(minutes=60)))} dans l'heure ou en cours")
    if "--once" in sys.argv:
        publish(payload(ms))
        return
    if not active(ms, dt.timedelta(minutes=60)):
        print("Rien à suivre pour l'instant.")
        return
    last, idle, pub = None, 0, 0.0
    while time.time() - start < MAX_RUN:
        # on reste allumé tant qu'un match est en cours ou commence dans l'heure
        idle = 0 if active(ms, dt.timedelta(minutes=60)) else idle + 1
        if idle >= 2:
            break
        sig = json.dumps([(m["home"], m["away"], m["state"], m["min"], m["hs"], m["as"]) for m in ms])
        if sig != last or time.time() - pub > 300:   # au moins toutes les 5 min, pour montrer que c'est frais
            publish(payload(ms))
            last, pub = sig, time.time()
            print(now().strftime("%H:%M"), "publié :", "; ".join(
                f'{m["home"]} {m["hs"]}-{m["as"]} {m["away"]} ({m["state"]} {m["min"]})' for m in (active(ms) or ms))[:400])
        time.sleep(TICK)
        ms = collect()
    publish(payload(ms))
    print("Fin du suivi en direct.")


if __name__ == "__main__":
    main()
