# Analyseur de rapports CSV

FastAPI + Pandas + LangChain + Groq + SQLite.

L'application reçoit un fichier tabulaire (CSV, TSV, TXT, Excel, JSON, JSONL,
Parquet), calcule un profil statistique, demande à un LLM (via Groq) de rédiger
un rapport de synthèse, puis permet de poser des questions de suivi sur le jeu
de données. Le LLM ne calcule rien lui-même : il appelle des outils Pandas
(`query_rows`, `aggregate`, `histogram`, `value_counts`, `describe_dataset`)
exécutés côté serveur sur les données brutes.

## Architecture
```
report-analyser/
├── app/
│   ├── __init__.py   # déclare le package
│   ├── main.py       # routes API et orchestration
│   ├── config.py     # réglages (.env)
│   ├── schema.py     # formats Pydantic (API + arguments des outils)
│   ├── models.py     # tables SQLite
│   ├── memory.py     # analyses, datasets bruts et historique
│   ├── tools.py      # chargement, profilage et outils Pandas
│   └── llm.py        # prompts, appels Groq et boucle d'outils
├── frontend/         # interface React/Vite
├── .github/workflows/ci-cd.yml
├── .env.example
├── requirements.txt
├── architecture.tex  # documentation détaillée de l'architecture (LaTeX)
└── README.md
```

Flux : fichier → `tools` (chargement + profil + Parquet) → `llm` (rapport) →
`memory` (sauvegarde). Question : `memory` (profil, historique, Parquet) →
`llm` (boucle d'outils appelant `tools`) → `memory` (nouvel échange).

## Outils exposés au LLM
| Outil | Rôle |
|---|---|
| `query_rows` | filtrer les lignes (eq, ne, gt, gte, lt, lte, contains, matches, in, isna, notna) |
| `aggregate` | agrégation numérique ou count/nunique, avec `group_by` ou `bucket` (hour…year) |
| `histogram` | distribution en intervalles (numérique ou dates) |
| `value_counts` | valeurs les plus fréquentes d'une colonne |
| `describe_dataset` | vue d'ensemble : rôles, liste des colonnes, échantillon, sujet probable |

Les arguments sont validés par des modèles Pydantic (`app/schema.py`) et les
résultats renvoyés au LLM sont tronqués (`MAX_TOOL_CHARS`). La boucle d'outils
est limitée à `MAX_STEPS` itérations.

## Réglages principaux
| Variable | Défaut | Effet |
|---|---|---|
| `GROQ_MODEL` | `openai/gpt-oss-120b` | modèle utilisé |
| `DB_PATH` | `reports.db` | fichier SQLite |
| `MAX_STEPS` | `5` | itérations max de la boucle d'outils |
| `MAX_BYTES` | 5 Mo | taille max du fichier |
| `HISTORY_LIMIT` | 10 | messages d'historique relus (5 échanges) |

Les autres limites (`MAX_TOOL_CHARS`, `REPORT_MAX_CHARS`, `ANSWER_MAX_CHARS`)
sont définies dans `app/config.py`.

## Installation
1. `python -m venv .venv` puis activer l'environnement
2. `pip install -r requirements.txt`
3. Copier `.env.example` vers `.env` et ajouter votre clé Groq
4. Frontend : `cd frontend && npm install && npm run build`
5. `uvicorn app.main:app --reload`
6. Ouvrir http://127.0.0.1:8000/docs

## Routes
| Méthode | Route | Rôle |
|---|---|---|
| POST | `/analyses` | envoyer un fichier (multipart `file`) |
| GET | `/analyses/{id}` | relire une analyse |
| POST | `/analyses/{id}/questions` | poser une question |

## Base SQLite
| Table | Contenu |
|---|---|
| `analyses` | nom du fichier, profil JSON, rapport |
| `datasets` | blob Parquet des données (pour les outils) |
| `messages` | historique `human`/`ai` par analyse |

## Confidentialité
Les statistiques (dont les valeurs fréquentes) et les questions sont envoyées à Groq.
L'API n'a pas d'authentification : usage local uniquement.

## Documentation détaillée
Voir `architecture.tex` (compilable avec `pdflatex architecture.tex`) pour le
détail du rôle de chaque module et de la communication LLM ↔ outils ↔ mémoire.
