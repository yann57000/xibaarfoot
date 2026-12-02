"""CV joueurs : mise à jour automatique des stats depuis Tuttocampo (sonde)."""
import json, os, re, urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")
TC = "https://www.tuttocampo.it"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*", "Accept-Language": "it-IT,it;q=0.9"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status, r.read().decode("utf-8", "replace")


def probe(data_dir):
    out = {}
    for k, u in {"marc": "/Puglia/Promozione/GironeB/Marcatori",
                 "rosa": "/Puglia/Promozione/GironeB/Squadra/VirtusErchie/1208142/Rosa",
                 "ung": "/Puglia/Promozione/GironeB/Giocatore/Scheda/7379433/Scheda"}.items():
        try:
            st, h = get(TC + u)
            links = sorted(set(re.findall(r'href="([^"]*Giocatore/Scheda/\d+[^"]*)"[^>]*>([^<]{0,60})', h)))
            i = h.find("Ndoye")
            out[k] = {"st": st, "len": len(h), "ndoye": h[max(0, i - 600):i + 600] if i >= 0 else "",
                      "links": [l for l in links if "doye" in l[0].lower() or "doye" in l[1].lower()][:10] or links[:5]}
            if k == "ung":
                j = h.find("Dati statistici")
                out[k]["stats"] = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h[j:j + 6000]))[:2500]
        except Exception as e:
            out[k] = {"err": repr(e)}
    with open(os.path.join(data_dir, "cv_probe.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
