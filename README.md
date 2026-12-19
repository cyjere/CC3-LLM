# DECODE

Projet de CC3 du cours de LLMs (UCL1). DECODE est un agent qui explique des notions d'économie simplement, en essayant de ne pas inventer de chiffres.

L'idée de départ : un LLM seul explique plutôt bien les concepts, mais il se trompe souvent dès qu'il faut citer une statistique ou faire un calcul. On a donc séparé les deux :

- les connaissances viennent d'un graphe construit par un LLM à partir de 10 fiches de cours (dans l'esprit de GraphRAG) ;
- les chiffres viennent d'un petit fichier de données INSEE, interrogé par des outils, et les calculs passent par une calculatrice ;
- avant de renvoyer la réponse, on vérifie que chaque nombre apparaît soit dans la question, soit dans une sortie d'outil. Si ce n'est pas le cas, l'agent a droit à une seconde tentative.

## Fonctionnement

```
fiches de cours -> chunks -> extraction entités/relations (LLM) -> graphe + communautés

question -> agent (Claude, tool use)
              |- search_knowledge_graph
              |- query_statistics (INSEE)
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
python scripts/build_graph.py      # construit data/graph.json
python scripts/chat.py --trace     # agent en ligne de commande
streamlit run app.py               # interface web
python eval/run_eval.py            # évaluation complète
```

Sans clé API, on peut tester le code en mode simulé avec `DECODE_MOCK=1` devant les commandes, ou lancer les tests avec `pytest -q`.

Pour la vidéo, `scripts/record_demo.py` enregistre de vraies réponses dans `results/demo_runs.jsonl`, et `DECODE_REPLAY=results/demo_runs.jsonl streamlit run app.py` les rejoue sans connexion.

## Évaluation

On compare cinq systèmes. Ils utilisent tous le même modèle et le même prompt, seule la source d'information change :

| Système | Connaissances | Chiffres |
|---|---|---|
| `llm_only` | mémoire du modèle | calculés par le LLM |
| `rag` | BM25 sur les chunks | tableau INSEE en texte |
| `graphrag` | contexte tiré du graphe | tableau INSEE en texte |
| `decode_nocheck` | agent + graphe | outils, sans vérification |
| `decode` | agent + graphe | outils + vérification |

Le jeu de test compte 24 questions (`eval/questions.json`) : 8 sur des concepts, 8 de raisonnement en plusieurs étapes et 8 avec des chiffres. Un LLM juge (Sonnet) note la justesse, la couverture et les hallucinations. Les mesures sur les chiffres et la lisibilité sont calculées automatiquement. Les résultats sont dans `results/`.

## Données

- `data/corpus/` : 10 fiches courtes (offre et demande, élasticité, inflation, politique monétaire et budgétaire, chômage, PIB, structures de marché, externalités, commerce international).
- `data/stats/france_macro.csv` : inflation, croissance du PIB et chômage en France de 2015 à 2025, relevés sur insee.fr. Attention : le PIB mélange la base 2014 et la base 2020, et il manque le chômage de 2016-2017.

Pour ajouter des fiches, il suffit de les déposer dans `data/corpus/` puis de reconstruire le graphe. Les modèles utilisés se règlent dans `decode/config.py`.

## Organisation

```
decode/   code de l'agent, du graphe, de la recherche et de la vérification
scripts/  construction du graphe, chat, enregistrement de la démo
eval/     questions et script d'évaluation
tests/    tests hors ligne
report/   rapport (demo paper ECAI)
video/    storyboard et sous-titres
app.py    interface Streamlit
```

## Limites

Le corpus et le jeu de test sont petits. Le juge LLM peut être biaisé. Le score de Flesch est conçu pour l'anglais. Les statistiques ne couvrent que la France et trois indicateurs.
