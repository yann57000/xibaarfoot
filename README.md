# XibaarFoot

Tout le foot sénégalais, au même endroit — https://xibaarfoot.live

Le site se met à jour **tout seul toutes les 30 minutes** grâce à GitHub Actions :

1. `robot/build.py` lit les flux RSS listés dans `robot/feeds.json`
2. il garde le foot sénégalais, retire les doublons et range chaque article dans un onglet
3. il génère la page dans `_site/` et GitHub Pages la met en ligne

## Fichiers à modifier à la main

| Fichier | À quoi il sert |
|---|---|
| `robot/manual.json` | Scores, programme et classement de Ligue 1 (en attendant une source automatique) |
| `robot/feeds.json` | Liste des sources. Pour en ajouter une, copier une ligne |
| `robot/template.html` | Apparence de la page |

Après une modification, le site se régénère tout seul en 1 à 2 minutes.

## Scores en direct

`robot/live.py` (lancé toutes les 30 min par `.github/workflows/live.yml`) se réveille seulement quand un match
de Ligue 1 / Ligue 2 SN, du Sénégal ou de la CAN commence dans l'heure. Il relit alors les scores chaque minute
et publie `live.json` sur la branche `live`. La page d'accueil lit ce fichier toutes les 90 s, et interroge
directement ESPN toutes les 45 s pour les matchs du Sénégal et de la CAN : les tuiles se mettent à jour sans recharger.

## Vérifier que le robot marche

Onglet **Actions** du dépôt : chaque passage doit avoir une coche verte.
Le fichier `data/status.json` indique, pour chaque source, si elle a répondu et combien d'articles ont été ajoutés.

Lancer une mise à jour tout de suite : **Actions → Mise à jour XibaarFoot → Run workflow**.
