"""Reel « duo » XibaarFoot : les diapos de l'article au centre, Aïda (l'info) et Ibou (notre avis) en petite bulle.

Aïda et Ibou sont des présentateurs VIRTUELS (images générées par IA, personnages inventés) :
la vidéo affiche toujours « Contenu généré par IA ». Activer aussi l'étiquette IA sur TikTok.

  python3 robot/video_duo.py <slug> <script.json>

script.json : {"moods": {"aida": "surprise", "ibou": "confiant"} (UNE expression par personnage pour toute la vidéo, demande de Yann),
               "episode": "FEUILLETON CAMARA · ÉP. 2" (facultatif),
               "scenes": [{"slide": 1, "who": "aida", "text": "…", "sec": 3.5}, {"slide": 4, "who": "ibou", "text": "Notre avis : …"}, …]}
"slide" = numéro de la diapo static/social_special/<slug>-0N.jpg ; "who" = "aida" ou "ibou" ; "sec" facultatif (4 s par défaut) ;
"mood" facultatif = expression de la bulle, fichier robot/personnages/bulles/<who>_<mood>.png
(Aïda : joie, surprise, question, serieux, neutre, maillot, boubou, chic ;
 Ibou : confiant, sceptique, rire, choque, neutre, maillot, sweat).
Sans mood ou si l'image manque : <who>_neutre.png.
Tenue « chic » d'Aïda (robe verte à col montant) : pour les grosses annonces (transfert conclu, liste des Lions, titre).
Sortie : static/social_special/<slug>-reel.mp4 (1080x1920, 30 i/s, H.264, sans son).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = "/usr/share/fonts/opentype/inter/"
Y, BG, W = (253, 239, 66), (19, 32, 26), (255, 255, 255)
W0, H0, BS = 1080, 1920, 200
PEOPLE = {"aida": ("aida.png", (150, 250, 890, 990), "Aïda"),
          "ibou": ("ibou.png", (170, 180, 910, 920), "Ibou"),
          "moussa": ("moussa.png", (170, 150, 910, 890), "Moussa")}


def font(w, s):
    return ImageFont.truetype(FONTS + {"b": "Inter-Black.otf", "x": "Inter-ExtraBold.otf", "s": "Inter-SemiBold.otf"}[w], s)


def wrap(d, t, ft, mw):
    lines, cur = [], ""
    for w in t.split(" "):
        s = (cur + " " + w).strip()
        if d.textlength(s, font=ft) <= mw:
            cur = s
        else:
            lines.append(cur)
            cur = w
    return lines + [cur]


def main(slug, script_path):
    sc = json.load(open(script_path, encoding="utf-8"))
    mask = Image.new("L", (BS, BS), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, BS - 1, BS - 1], fill=255)
    faces = {}
    for k, (fn, box, _) in PEOPLE.items():
        p = os.path.join(ROOT, "robot", "personnages", fn)
        if os.path.exists(p):
            faces[k] = Image.open(p).convert("RGB").resize((941, 1672)).crop(box).resize((BS, BS), Image.LANCZOS)
    bdir = os.path.join(ROOT, "robot", "personnages", "bulles")

    def bubble(who, mood):
        for m in (mood, "neutre"):
            p = os.path.join(bdir, f"{who}_{m}.png")
            if m and os.path.exists(p):
                return Image.open(p).convert("RGB").resize((BS, BS), Image.LANCZOS)
        return faces.get(who)
    tmp = tempfile.mkdtemp()
    n = 0
    for s in sc["scenes"]:
        slide = Image.open(os.path.join(ROOT, "static", "social_special", f"{slug}-{int(s['slide']):02d}.jpg")).convert("RGB")
        who = s.get("who", "aida")
        text = s["text"].replace(" :", "\u00a0:").replace(" ?", "\u00a0?").replace(" !", "\u00a0!").replace(" M€", "\u00a0M€")
        hl = who == "ibou"
        face = bubble(who, sc.get("moods", {}).get(who) or s.get("mood"))   # une expression par personnage pour toute la vidéo
        sl = slide.resize((960, 1200), Image.LANCZOS)
        N = int(float(s.get("sec", 4)) * 30)
        for i in range(N):
            p = i / N
            im = Image.new("RGB", (W0, H0), BG)
            im.paste(sl, (60, 150))                      # diapo entière, jamais rognée
            d = ImageDraw.Draw(im)
            ft = font("s", 26)
            d.rounded_rectangle([30, 34, 30 + d.textlength("Contenu généré par IA", font=ft) + 30, 78], 10, fill=(0, 0, 0))
            d.text((45, 40), "Contenu généré par IA", font=ft, fill=(220, 220, 220))
            if sc.get("episode"):
                ft = font("b", 28)
                tw = d.textlength(sc["episode"], font=ft)
                d.rounded_rectangle([W0 - 30 - tw - 30, 34, W0 - 30, 78], 10, fill=Y)
                d.text((W0 - 30 - tw - 15, 40), sc["episode"], font=ft, fill=BG)
            bx, by = 50, 1395
            pulse = int(4 + 3 * abs(((p * 8) % 2) - 1))
            if face is not None:
                im.paste(face, (bx, by), mask)
            d.ellipse([bx - pulse, by - pulse, bx + BS + pulse, by + BS + pulse], outline=Y, width=6)
            ft = font("x", 30)
            name = PEOPLE[who][2]
            tw = d.textlength(name, font=ft)
            d.rounded_rectangle([bx + BS / 2 - tw / 2 - 14, by + BS + 14, bx + BS / 2 + tw / 2 + 14, by + BS + 58], 10, fill=Y)
            d.text((bx + BS / 2 - tw / 2, by + BS + 18), name, font=ft, fill=BG)
            ft = font("b", 50)
            lines = wrap(d, text, ft, 760)
            if len(lines) > 3:
                ft = font("b", 42)
                lines = wrap(d, text, ft, 760)
            y = 1495 - len(lines) * 34
            for ln in lines:
                d.text((280, y), ln, font=ft, fill=Y if hl else W)
                y += 68 if ft.size == 50 else 58
            im.save(f"{tmp}/f{n:04d}.jpg", quality=88)
            n += 1
    out = os.path.join(ROOT, "static", "social_special", f"{slug}-reel.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "30", "-i", f"{tmp}/f%04d.jpg", "-c:v", "libx264",
                    "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-an", out], check=True)
    shutil.copy(f"{tmp}/f{n // 2:04d}.jpg", os.path.join(tmp, "..", f"{slug}-reel-apercu.jpg"))
    shutil.rmtree(tmp)
    print(out, n / 30, "s")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
