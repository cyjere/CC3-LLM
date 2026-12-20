# DECODE

Projet de CC3 du cours de LLMs (UCL1). DECODE est un agent qui explique des notions d'économie simplement, en essayant de ne pas inventer de chiffres.

L'idée de départ : un LLM seul explique plutôt bien les concepts, mais il se trompe souvent dès qu'il faut citer une statistique ou faire un calcul. On a donc séparé les deux :

- les connaissances viennent d'un graphe construit par un LLM à partir de textes de cours (dans l'esprit de GraphRAG) ;
- les chiffres viennent de séries officielles (INSEE, Eurostat, BCE), interrogées par des outils, et les calculs passent par une calculatrice ;
- avant de renvoyer la réponse, on vérifie que chaque nombre apparaît soit dans la question, soit dans une sortie d'outil. Si ce n'est pas le cas, l'agent a droit à une seconde tentative.

## Fonctionnement

```
textes de cours -> chunks -> extraction entités/relations (LLM) -> graphe + communautés

question -> agent (Claude, tool use)
              |- search_knowledge_graph
              |- query_statistics (INSEE, Eurostat, BCE)
              '- calculator
         -> vérification des chiffres -> réponse
```

## Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Il faut une clé API Anthropic dans un fichier `.env` (non versionné) :

```
ANTHROPIC_API_KEY=...
```

## Lancer le projet

```bash
python database/build_kb.py         # construit database/graph.json
python scripts/chat.py --trace     # agent en ligne de commande
streamlit run app.py               # interface web
python eval/run_eval.py --workers 6   # évaluation complète
```

Sans clé API, on peut tester le code en mode simulé avec `DECODE_MOCK=1` devant les commandes, ou lancer les tests avec `pytest -q`.

Pour la vidéo, `scripts/record_demo.py` enregistre de vraies réponses dans `database/results/demo_runs.jsonl`, et `DECODE_REPLAY=database/results/demo_runs.jsonl streamlit run app.py` les rejoue sans connexion.

## Évaluation

On compare cinq systèmes. Ils utilisent tous le même modèle et le même prompt, seule la source d'information change :

| Système | Connaissances | Chiffres |
|---|---|---|
| `llm_only` | mémoire du modèle | calculés par le LLM |
| `rag` | BM25 sur les chunks | tableau INSEE en texte |
| `graphrag` | contexte tiré du graphe | tableau INSEE en texte |
| `decode_nocheck` | agent + graphe | outils, sans vérification |
| `decode` | agent + graphe | outils + vérification |

Le jeu de test compte 54 questions (`eval/questions.json`) : 24 rédigées par nous (8 sur des concepts, 8 de raisonnement en plusieurs étapes et 8 avec des chiffres calculés à la main à partir des données INSEE) et 30 questions de révision du manuel OpenStax, une par chapitre, avec le corrigé officiel comme référence. Un LLM juge (Sonnet) note la justesse, la couverture et les hallucinations. Les mesures sur les chiffres et la lisibilité sont calculées automatiquement. Les résultats sont dans `database/results/`.

| Système | Justesse (0-2) | Chiffres attendus trouvés | Réponses aux chiffres tous sourcés |
|---|---|---|---|
| `llm_only` | 1,28 | 31 % | 81 % |
| `rag` | 0,98 | 38 % | 85 % |
| `graphrag` | 0,91 | 88 % | 85 % |
| `decode_nocheck` | 1,52 | 100 % | 87 % |
| `decode` | 1,44 | 100 % | 100 % |

## Données

Toutes les connaissances sont dans `database/` :

```
database/
  sources/     fichiers téléchargés tels quels (PDF, pages HTML, CSV et Excel Eurostat/BCE)
  corpus/      textes du graphe, un fichier par document, préfixé par sa source
  stats/       macro.csv (table utilisée par l'agent) et france_macro_insee.csv (relevés INSEE)
  questions/   1 251 questions de fin de section d'OpenStax (325 avec corrigé)
  licenses/    licence d'OpenStax
  graph.json   graphe de connaissances
  build_corpus.py   sources/ (PDF, HTML) -> corpus/
  build_stats.py    sources/ (Eurostat, BCE) + relevés INSEE -> stats/macro.csv
  build_kb.py       corpus/ -> graph.json (appels au LLM en parallèle, reprend là où il s'est arrêté)
```

Le corpus compte 63 documents, environ 410 000 mots :

| Préfixe | Source | Contenu |
|---|---|---|
| `decode_` | fiches du projet | 10 fiches courtes rédigées pour le projet |
| `openstax_` | OpenStax, *Principles of Economics 3e* (CC BY-NC-SA 4.0) | les 34 chapitres du manuel, en anglais |
| `bdf_` | Banque de France, ABC de l'économie | politique monétaire, inflation, dette publique, pouvoir d'achat |
| `bce_` | BCE | livret « La stabilité des prix », explainers |
| `insee_` | INSEE | définitions (IPC, chômage BIT, PIB), l'essentiel sur l'inflation |
| `viepublique_` | vie-publique.fr | politique budgétaire, dette publique |

Les textes de la Banque de France, de la BCE, de l'INSEE et de vie-publique ne sont pas sous licence libre : ils restent en local (voir `.gitignore`), seuls les fichiers `decode_` et `openstax_` sont versionnés.

`stats/macro.csv` (colonnes indicator, country, year, value, unit, source) :

| Indicateur | Couverture | Source |
|---|---|---|
| `inflation` | France, 2015-2025 | INSEE (IPC) |
| `inflation_hicp` | 27 pays de l'UE, zone euro (`EA20`), UE (`EU27`), Norvège, Suisse, Islande, 2016-2025 | Eurostat |
| `gdp_growth`, `unemployment` | mêmes pays (INSEE pour la France) | Eurostat |
| `public_balance` | déficit (-) ou excédent (+) public en % du PIB | Eurostat |
| `ecb_deposit_rate`, `ecb_mro_rate` (+ `_avg`) | zone euro, 1999-2026, fin d'année et moyenne | BCE |

Pour la France, le PIB INSEE mélange la base 2014 et la base 2020, et il manque le chômage de 2016-2017. L'outil `query_statistics` lit la liste des indicateurs directement dans `macro.csv`.

Pour ajouter des documents ou mettre à jour les séries :

```bash
python database/build_corpus.py          # après avoir déposé des PDF ou des pages dans database/sources/
python database/build_stats.py           # après avoir retéléchargé des séries Eurostat ou BCE
python database/build_kb.py --limit 20   # test rapide du graphe
python database/build_kb.py --workers 8  # graphe complet (environ 1 400 chunks)
```

`database/graph.json` est le graphe de tout le corpus (6 307 entités, 15 418 relations, 188 communautés). Les modèles utilisés se règlent dans `decode/config.py`.

## Organisation

```
decode/   code de l'agent, du graphe, de la recherche et de la vérification
database/ base de connaissances : textes, statistiques, graphe
scripts/  chat en ligne de commande, enregistrement de la démo
eval/     questions et script d'évaluation
tests/    tests hors ligne
report/   rapport (demo paper ECAI)
app.py    interface Streamlit
```

## Limites

Le jeu de test est petit (54 questions) : des écarts de l'ordre de 0,1 point restent dans le bruit. Le juge LLM peut être biaisé, et il conteste parfois des chiffres pourtant conformes à la table INSEE ; les mesures automatiques compensent en partie. Sur les questions de manuel, DECODE ne fait guère mieux que le LLM seul, qui connaît déjà bien l'économie de manuel : l'apport principal concerne les chiffres et les sources. Le score de Flesch convient ici parce que l'agent répond en anglais, mais il faudrait une autre formule pour des réponses en français.

Pistes :

- agrandir le jeu de test avec les 1 251 questions de révision d'OpenStax (`database/questions/`) ;
- noter une partie des réponses à la main pour mesurer le biais du juge.
