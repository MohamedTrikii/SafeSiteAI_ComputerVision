# Guide de l'équipe SafeSiteAI

Tout ce qu'un membre doit savoir pour travailler sur le projet. À lire une fois en entier le premier jour,
puis à garder sous la main.

| | |
|---|---|
| Dépôt (privé) | https://github.com/MohamedTrikii/safesiteai |
| Tableau des tâches | https://github.com/users/MohamedTrikii/projects/10 (*SafeSiteAI Board*) |
| Contrats d'API | [docs/api-contracts.md](api-contracts.md) |
| Workflow git (détail) | [docs/git-workflow.md](git-workflow.md) |
| Données | [docs/datasets.md](datasets.md) |

## 1. Qui fait quoi

| Membre | GitHub | Module principal | Branche | Dossiers |
|---|---|---|---|---|
| Mohamed Triki (lead) | `MohamedTrikii` | PPE (casque / gilet) | `feature/ppe` | `services/ppe-service/`, `kaggle/ppe/` |
| Ibrahim Ben Abdallah | `Ibrahim5501` | Véhicules + proximité | `feature/vehicle` | `services/vehicle-service/`, `kaggle/vehicle/` |
| Skandar Souissi | `skandarsouissi` | Personnes + tracking | `feature/person` | `services/person-service/`, `kaggle/person/` |

Partagé, revue par un autre membre : `services/orchestrator/`, `dashboard/`, `docker-compose.yml`, `docs/`.
**`shared/schemas.py` (les contrats) : accord des 3 membres obligatoire.**

Innovations (libres, à prendre sur le tableau) : feu / fumée (`fire-service`), téléphone / cigarette
(`behavior-service`), reconnaissance faciale multi-vues (`face-id-service`). Orchestrateur zones / capacité : libre aussi.

Planning (3 sprints) :

| Sprint | Jours | Objectif |
|---|---|---|
| 1 | J1–J4 | Setup et données : datasets préparés et publiés sur Kaggle |
| 2 | J5–J9 | Modèles entraînés, services branchés sur les vrais modèles |
| 3 | J10–J14 | Innovations, intégration, dashboard, rapport |

## 2. Premier jour (checklist)

- [ ] Accepter l'invitation GitHub (e-mail, ou https://github.com/MohamedTrikii/safesiteai/invitations)
- [ ] Installer : Git, VS Code, Docker Desktop, GitHub CLI (`gh`), Python 3.11+
- [ ] `gh auth login`
- [ ] Cloner et lancer :
  ```bash
  git clone https://github.com/MohamedTrikii/safesiteai.git
  cd safesiteai
  git checkout feature/vehicle          # ou feature/person : TA branche
  docker compose up --build
  ```
- [ ] Ouvrir http://localhost:8501 (dashboard) et http://localhost:8000/docs (Swagger), cliquer *Analyze*
- [ ] Lire le README de ton service : `services/<ton-service>/README.md`
- [ ] Configurer Kaggle (section 6)
- [ ] Relire et valider ton epic (section 3.3)

Tous les services renvoient pour l'instant des **données factices valides**. Ton travail : remplacer le stub
de ton service par le vrai modèle, **sans changer le format des réponses**.

## 3. Les tâches : tableau, issues, backlog

### 3.1 Le tableau

Colonnes : **Backlog → Todo → In Progress → In Review → Done**.

| Quand | Tu fais |
|---|---|
| Tu commences une tâche | carte en **In Progress**, tu es assigné |
| Tu ouvres la PR | carte en **In Review** |
| La PR est fusionnée avec `Closes #N` | la carte passe en **Done** toute seule |
| Tu es bloqué | label `blocked` + un commentaire qui dit pourquoi / par qui |

Une issue = une tâche vérifiable en 1–2 jours max. Plus gros : découpe.

### 3.2 Le backlog en fichiers

Les tâches planifiées sont des fichiers dans [`.github/backlog/`](../.github/backlog/README.md) :
un fichier Markdown = une issue GitHub. Le script `scripts/setup_github.sh` les crée sur GitHub et les ajoute au tableau.

```markdown
---
key: V1
title: [Vehicle][Data] Télécharger et inspecter les datasets chariots élévateurs
labels: area:vehicle, type:data, priority:high
milestone: 1
assignee: IBRAHIM
status: draft
---
### Context
Pourquoi cette tâche.

### Acceptance criteria
- [ ] critère vérifiable 1
- [ ] critère vérifiable 2

{{DOD}}
```

| Champ | Règle |
|---|---|
| `key` | unique, **ne jamais changer ni réutiliser** : c'est le lien fichier ↔ issue |
| `title` | libre, modifiable |
| `labels` | noms de [`_labels.txt`](../.github/backlog/_labels.txt), séparés par des virgules |
| `milestone` | 1, 2 ou 3 (= sprint, ligne de [`_milestones.txt`](../.github/backlog/_milestones.txt)) |
| `assignee` | `MOHAMED`, `IBRAHIM`, `SKANDAR`, un pseudo GitHub, ou vide |
| `status` | `draft` = pas encore sur GitHub ; `ready` = créée au prochain lancement |
| `{{DOD}}` | remplacé par la *definition of done* commune |

Préfixes de `key` : `S` setup, `P` PPE, `V` véhicules, `H` personnes (humains), `O` orchestrateur,
`I` innovation, `E` epic. Le nom de fichier commence par un numéro qui fixe l'ordre de création
(`11-S1-...`, `21-P1-...`, `51-V1-...`, `61-H1-...`).

### 3.3 Ton epic (Ibrahim, Skandar)

Ton epic est en `draft` : rien n'est créé sur GitHub tant que tu ne l'as pas validé.

1. Lis ton fichier : `.github/backlog/31-E1-...` (Ibrahim) ou `32-E2-...` (Skandar).
2. Modifie ce qui ne te convient pas (périmètre, critères, sprint).
3. Découpe-le en tâches : un fichier par tâche (`51-V1-...`, `52-V2-...` ou `61-H1-...`), en `status: draft` aussi.
4. Ouvre une PR avec ces fichiers. Quand on est d'accord, passe les `status` à `ready`, fusionne, puis
   le lead (ou toi) lance la synchronisation (3.4).

Inspire-toi des tâches PPE (`21-P1` à `28-P8`) : même découpage data → modèle → éval → service → tests → doc.

### 3.4 Synchroniser avec GitHub

```bash
bash scripts/setup_github.sh --dry-run                 # vérifie les fichiers, n'envoie rien
bash scripts/setup_github.sh --issues-only             # crée les nouvelles issues "ready"
bash scripts/setup_github.sh --issues-only --update    # pousse aussi les modifs des issues existantes
```

Relancer ne crée jamais de doublon. **Attention à `--update`** : le fichier écrase le titre et le texte de
l'issue, donc aussi les cases cochées sur GitHub. Pour une tâche en cours, coche les cases sur GitHub et
n'utilise pas `--update` (ou coche aussi dans le fichier).

### 3.5 Petites tâches et bugs

Pas besoin de fichier : sur GitHub, *New issue* → modèle **Task** ou **Bug**, mets les labels et le sprint,
ajoute-la au tableau. Le backlog en fichiers sert aux tâches planifiées. Le reste peut passer directement par GitHub.

## 4. Git au quotidien

```bash
git checkout feature/vehicle
git pull origin main                      # chaque matin : récupérer main
# ... travail ...
git add services/vehicle-service kaggle/vehicle
git commit -m "feat(vehicle): proximity in meters, closes #23"
git push origin feature/vehicle
```

**Commits** : `type(scope): message`, avec le numéro d'issue.
Types : `feat`, `fix`, `docs`, `test`, `refactor`, `chore`. Scopes : `ppe`, `vehicle`, `person`, `orchestrator`,
`dashboard`, `infra`, `fire`, `behavior`, `face-id`.

**Pull request** (`feature/...` → `main`) :
- [ ] la description contient `Closes #N` (une ligne par issue) : c'est ce qui ferme l'issue et bouge la carte
- [ ] le modèle de PR est rempli : ce qui change, comment c'est testé, métriques / captures pour un modèle
- [ ] `docker compose up --build` marche, tous les `/health` répondent
- [ ] 1 approbation d'un autre membre (`main` est protégée : pas de push direct)

**Ne jamais committer** : poids (`*.pt`, `*.pth`, `weights/`), données (`data/`, `datasets/`, images),
secrets (`.env`, `kaggle.json`, tokens, clés Roboflow), photos de l'équipe. Vérifie avec `git status --ignored`.

Conflit : résous-le sur ta branche (`git pull origin main`), jamais sur `main`.

## 5. Les contrats (ne pas casser les autres)

Les services ne se parlent qu'avec les modèles de `shared/schemas.py` (Pydantic v2). Boîte = `[xmin, ymin, xmax, ymax]`
en pixels de l'image d'origine. Exemples complets : [api-contracts.md](api-contracts.md).

- Ton service doit renvoyer **exactement** son modèle de réponse (`VehicleDetectResponse`, `PersonDetectResponse`…).
- Besoin d'un nouveau champ ? Propose-le dans une issue, PR qui modifie `schemas.py` **et** `api-contracts.md`,
  approuvée par les 3 membres.
- Tester ton service seul :
  ```bash
  pip install -r services/vehicle-service/requirements.txt
  PYTHONPATH=. uvicorn main:app --app-dir services/vehicle-service --port 8003 --reload
  ```

## 5 bis. Données et modèles : uniquement commercialisables

SafeSiteAI doit pouvoir être vendu plus tard. **Toute donnée et tout modèle pré-entraîné doivent autoriser l'usage
commercial.** Détail et liste à jour : [docs/datasets.md](datasets.md).

| Autorisé | Interdit |
|---|---|
| CC0, domaine public, CC BY (citer la source), MIT, Apache 2.0, BSD | CC BY-NC / NC-SA, « research only », pas de licence, images aspirées sur Google, YOLO d'Ultralytics (AGPL) sans licence payée |

Avant d'utiliser un dataset : lire la licence **sur sa page** (Roboflow : *Cite this Project → License* ;
GitHub : fichier `LICENSE` + README pour l'origine des images), puis l'ajouter au tableau de `docs/datasets.md`
dans ta PR. Déjà exclus : SHWD, SH17, VGGFace2, Construction-Hazard-Detection.

## 6. Kaggle (entraînement GPU)

On entraîne sur Kaggle (GPU gratuit, environ 30 h / semaine par compte). Le code reste dans GitHub, les notebooks
sont envoyés depuis VS Code avec `scripts/kaggle.sh`, sous **ton** compte Kaggle.

### 6.1 Configuration (une fois)

```bash
pip install --user kaggle
py -m kaggle auth login                              # ouvre le navigateur, connexion Kaggle
git config safesiteai.kaggleUser <ton-pseudo-kaggle>  # dans le dossier du dépôt
bash scripts/kaggle.sh whoami
```

Sur kaggle.com : vérifie ton numéro de téléphone (obligatoire pour avoir Internet dans les notebooks).

### 6.2 Cycle de travail

```bash
bash scripts/kaggle.sh push   vehicle      # envoie kaggle/vehicle/ et lance l'exécution
bash scripts/kaggle.sh status vehicle      # queued / running / complete / error
bash scripts/kaggle.sh output vehicle services/vehicle-service/weights   # récupère les poids (git-ignorés)
```

Modules : `ppe`, `ppe/train`, `vehicle`, `person`, `fire`, `behavior`. Le notebook tourne en entier sur Kaggle ;
les logs sont sur la page du notebook.

### 6.3 Règles

| Règle | Pourquoi |
|---|---|
| Licence de chaque source vérifiée et notée dans `docs/datasets.md` | Le produit doit rester commercialisable |
| Clés API (Roboflow…) dans **Kaggle Secrets**, jamais dans le code | Notebook éditeur → *Add-ons → Secrets*, cocher le notebook |
| Chaque dataset préparé est publié **une fois** en **Dataset Kaggle privé** partagé avec l'équipe | Tout le monde entraîne sur les mêmes données |
| Publier : `bash scripts/kaggle.sh publish <dossier>` | Privé par défaut ; puis *Settings → Sharing* : ajouter les 2 autres |
| Un notebook de préparation (`prepare_*.ipynb`) et un d'entraînement (`train_*.ipynb`) | La préparation ne consomme pas de GPU |
| Les métriques (`metrics.json`) et le numéro de version Kaggle vont dans la PR | Traçabilité des résultats |

Modèle à suivre : `kaggle/ppe/` (préparation des données : [README](../kaggle/ppe/README.md)).

## 7. Definition of done (toute tâche)

- [ ] Fusionnée dans `main` par une PR avec `Closes #N`
- [ ] `docker compose up` marche, `/health` OK partout
- [ ] Tests ajoutés si pertinent (`pytest`)
- [ ] Docs / README à jour (`api-contracts.md` si un contrat change)
- [ ] Aucun poids, donnée ou secret commité
- [ ] Pour un modèle : métriques et captures dans la PR

## 8. Problèmes fréquents

| Problème | Solution |
|---|---|
| `git push` sur `main` refusé | Normal : passe par une PR depuis ta branche |
| Je ne peux pas être assigné | Accepte l'invitation au dépôt |
| Je ne vois pas le tableau | Demande au lead de t'ajouter (*Project → Settings → Manage access*) |
| Un service est `unhealthy` | `docker compose logs <service>` |
| `502` sur `/v1/analyze` | Un service obligatoire (person / ppe / vehicle) est tombé ou ne respecte pas le contrat : le message dit lequel |
| Kaggle : `Secret ... not found` | Le secret n'est pas coché pour ce notebook (*Add-ons → Secrets*) |
| Kaggle : pas d'Internet | Téléphone non vérifié sur le compte Kaggle |
| Kaggle : `Kaggle username unknown` | `git config safesiteai.kaggleUser <pseudo>` |
| Mon issue n'apparaît pas | `status: ready` ? puis `bash scripts/setup_github.sh --issues-only` |
