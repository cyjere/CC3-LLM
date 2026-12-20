# Vidéo de démo DECODE - storyboard (5 min, SANS SON)

Contraintes du CC3 : ≤ 5 min, **aucun son**, tout passe par sous-titres / animations / surlignages,
vidéo **publique** (YouTube, « non répertoriée » suffit si elle reste accessible par lien), lien déposé sur **TOMUSS**,
et la vidéo **commence** par : nom du projet, date, nom du cours, noms des étudiants.

Sous-titres prêts à importer : `video/decode_demo_en.srt` (anglais, comme le cours).
Dans l'éditeur (iMovie, CapCut, DaVinci Resolve, Shotcut…) : importer le .srt, ou recopier chaque ligne en titre texte.
Astuce : enregistrer l'écran avec **QuickTime** (`Cmd+Shift+5`) en 1920×1080, navigateur zoomé à 125 %,
puis couper les temps d'attente du LLM (garder ~1 s de spinner pour montrer que c'est réel).

| Temps | Section | À l'écran | Effets visuels |
|---|---|---|---|
| 0:00–0:10 | **Carton titre** | « DECODE - Democratizing Economic Concepts via Open Dialogue Engines » · December 2026 · *Theory and Practical Applications of Large Language Models* · Yennipena Jérémie Coulibaly, Antoine Salazar (image prête : `video/card_title.png`) | fond uni, fondu |
| 0:10–0:40 | **Introduction** | Titres de presse sur l'inflation / la BCE (captures génériques), puis un chatbot qui donne un chiffre faux | surligner en rouge le chiffre faux |
| 0:40–1:05 | **Aim** | Phrase objectif + public cible (lycéens, citoyens, enseignants) | 3 icônes qui apparaissent |
| 1:05–2:00 | **Main features** | 4 cartes successives : 1) graphe construit par LLM 2) stats INSEE + calculatrice 3) réponses vulgarisées sous contraintes 4) vérification automatique des chiffres | une carte toutes les ~12 s ; 4) marquée « innovation » |
| 2:00–3:00 | **Development** | Onglet *How it works* (schéma), puis extrait de `decode/agent.py` (boucle d'outils) et `decode/verify.py` | zoom sur le schéma, encadrer chaque bloc en le décrivant |
| 3:00–3:35 | **Demo 1 – concept + multi-hop** | *Ask DECODE* → exemple « Why does the ECB raise interest rates… » → ouvrir *How DECODE reasoned* : sous-graphe, relations | flèche sur les concepts surlignés du sous-graphe |
| 3:35–4:10 | **Demo 2 – statistiques** | Exemple « By how much did consumer prices rise… 2021–2023 » → étape INSEE (graphique + résultat exact) → badge vert | zoom sur le résultat et le badge |
| 4:10–4:35 | **Demo 3 – comparaison** | *Compare systems* : LLM only vs DECODE sur la même question | entourer le badge orange du LLM seul et le vert de DECODE |
| 4:35–4:50 | **Résultats** | Onglet *Evaluation* (tableau + graphiques) | surligner la ligne DECODE |
| 4:50–5:00 | **Fin** | Limites (1 ligne) + lien du dépôt + « Thank you » (image : `video/card_end.png`, ajouter le lien du dépôt) | fondu |

Avant d'enregistrer :
1. `python scripts/build_graph.py` puis `python eval/run_eval.py` (pour remplir les onglets *Knowledge graph* et *Evaluation*) ;
2. `streamlit run app.py`, système = *DECODE*, « Show reasoning trace » activé ;
3. faire une prise d'essai de chaque question (les réponses varient un peu) et garder la meilleure ;
4. vérifier que la vidéo dure **≤ 5:00** et qu'elle se lit dans QuickTime (export H.264 .mp4).
