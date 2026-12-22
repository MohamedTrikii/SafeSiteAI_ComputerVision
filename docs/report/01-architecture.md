# 1. Architecture

## 1.1 Vue d'ensemble

SafeSiteAI analyse une image de caméra de chantier et renvoie, en un seul appel, toutes les situations dangereuses
détectées. Le système est découpé en **microservices de vision par ordinateur** : chaque modèle vit dans son propre
service FastAPI, et un **orchestrateur** est le seul point d'entrée.

```mermaid
flowchart LR
    U[Dashboard Streamlit :8501] -->|POST /v1/analyze| O[orchestrator :8000]
    O -->|1| P[person-service :8001]
    O -->|2| PPE[ppe-service :8002]
    O -->|2| V[vehicle-service :8003]
    O -.->|2, best effort| F[fire-service :8006]
    O -.->|2, best effort| B[behavior-service :8005]
    O -.->|2, best effort| FI[face-id-service :8004]
    O -->|3| Z[(zones.json<br/>règles de zones)]
```

| Service | Port | Rôle | Type |
|---|---:|---|---|
| `orchestrator` | 8000 | Point d'entrée, appelle les services, applique les règles de zones | cœur |
| `person-service` | 8001 | Détecte les personnes (et les suit en vidéo, `track_id`) | cœur |
| `ppe-service` | 8002 | Détecte casques / gilets portés ou absents, statut par personne | cœur |
| `vehicle-service` | 8003 | Détecte les engins, distance personne-engin | cœur |
| `face-id-service` | 8004 | Identification faciale multi-vues | innovation |
| `behavior-service` | 8005 | Téléphone, cigarette | innovation |
| `fire-service` | 8006 | Feu, fumée | innovation |
| `alert-service` | 8007 | Caméras, règles par zone, alertes confirmées, décisions, indicateurs | console HSE |
| `notifier` | 8008 | Telegram (photo + boutons de décision), e-mail, escalade | console HSE |
| `camera-worker` | 8009 | Analyse en continu de chaque caméra enregistrée | console HSE |
| `dashboard` | 8501 | Console HSE (alertes, caméras et zones, indicateurs, notifications) et analyse ponctuelle | interface |

**Pourquoi des microservices ?** Trois personnes travaillent en parallèle sur trois modèles différents. Chaque service a
ses propres dépendances (versions de torch, poids), se teste seul et se remplace sans toucher aux autres. Le prix à payer
est la latence réseau entre services, négligeable devant le temps d'inférence (quelques millisecondes contre plusieurs
centaines).

## 1.2 Contrats d'API

Les services ne communiquent qu'à travers les modèles **Pydantic v2** de `shared/schemas.py`, documentés avec un
exemple par route dans [`docs/api-contracts.md`](../api-contracts.md). Toute modification demande l'accord des trois
membres (CODEOWNERS).

Conventions communes :

* une boîte est `[xmin, ymin, xmax, ymax]` en **pixels de l'image d'origine** ;
* le **point au sol** d'une personne (`foot_point`) est le milieu du bas de sa boîte : c'est lui qu'on utilise pour les
  zones et la distance aux engins ;
* chaque service expose `GET /health` et une route `POST /v1/...` qui reçoit l'image en `multipart/form-data`.

Les contrats ont été figés dès le sprint 1 : chaque membre a pu développer contre des **stubs** (réponses fixes) des
autres services avant que leurs modèles soient prêts.

## 1.3 Séquence de `POST /v1/analyze`

```mermaid
sequenceDiagram
    participant D as Dashboard
    participant O as orchestrator
    participant P as person-service
    participant E as ppe / vehicle
    participant I as fire / behavior / face-id
    D->>O: image (+ zones optionnelles)
    O->>P: image
    P-->>O: personnes (boîtes, track_id)
    par en parallèle
        O->>E: image + personnes
        E-->>O: statut PPE, engins, proximité
    and best effort
        O->>I: image (+ personnes)
        I-->>O: dangers, comportements, identités
    end
    O->>O: règles de zones (Shapely) sur les points au sol
    O-->>D: AnalyzeResponse (+ warnings)
```

1. **Personnes d'abord** : les modules PPE, véhicules et zones partent tous des personnes détectées.
2. **PPE et véhicules en parallèle** (`asyncio.gather`), avec les services d'innovation.
3. **Zones** : pour chaque zone de `zones.json` (polygone en pixels), l'orchestrateur compte les points au sol à
   l'intérieur. Zone `forbidden` : alerte dès une personne. Zone `capacity` : alerte au-delà de `max`.

**Gestion des pannes.** Un service cœur en panne fait échouer l'analyse avec un message clair (HTTP 502 avec l'URL du
service en cause), affiché tel quel dans le dashboard. Un service d'innovation en panne ou désactivé (URL vide)
n'arrête rien : il ajoute seulement une ligne dans `warnings`.

## 1.4 Images, vidéos et caméras en direct

Le système accepte trois sources, sans aucune route d'API en plus : le dashboard découpe la vidéo ou le flux en
images et appelle `POST /v1/analyze` sur chacune. Tout module qui marche sur une image marche donc aussi sur la vidéo.

| Source | Entrée | Traitement |
|---|---|---|
| Image | fichier, photo prise avec la webcam du navigateur | une analyse |
| Fichier vidéo | mp4, avi, mov, mkv | une image toutes les N secondes de vidéo, journal des événements, export CSV |
| Caméra en direct | flux RTSP ou HTTP d'une caméra IP, webcam (index `0`) | analyse en continu, bouton Start / Stop |

Choix techniques :

* **Toujours l'image la plus récente.** Un thread lit le flux en continu et ne garde que la dernière image. Pendant
  qu'une image est analysée (environ 2,5 s sur CPU), les suivantes sont jetées au lieu de s'accumuler dans le tampon de
  la caméra : l'alerte porte sur ce qui se passe maintenant, pas sur ce qui se passait il y a une minute.
* **Reconnexion automatique** quand le flux est coupé (réseau, redémarrage de la caméra).
* **Événements plutôt qu'images** : une alerte est enregistrée quand elle apparaît, pas à chaque image où elle reste
  visible.
* **Images jamais redimensionnées** avant l'envoi : les polygones des zones sont exprimés en pixels de la caméra.

Limite : sur CPU, le direct tourne à environ une image toutes les 3 secondes, ce qui suffit pour contrôler les EPI et
les zones mais pas pour suivre un engin rapide. Un GPU ramène l'analyse PPE à 0,16 s par image.

## 1.5 Console HSE : surveillance continue et décisions

L'analyse à la demande (sections 1.3 et 1.4) suppose que quelqu'un regarde l'écran. Sur un chantier, personne ne le
fait : la console HSE (sprint 3) surveille les caméras seule, ne dérange le responsable que pour une infraction
confirmée, et enregistre sa décision. C'est la **phase 6 de CRISP-DM** (déploiement, suivi et maintenance, voir
section 2.11).

```mermaid
flowchart LR
    C[Caméras IP<br/>RTSP / HTTP] --> W[camera-worker :8009]
    W -->|image| O[orchestrator :8000]
    O -->|AnalyzeResponse| W
    W -->|Observation + image| A[alert-service :8007<br/>SQLite + preuves]
    A -->|alertes new / escalated| N[notifier :8008]
    N -->|photo + boutons| T[Telegram]
    N -->|photo + lien| M[E-mail]
    T -->|décision| N
    N -->|décision| A
    D[Console Streamlit :8501] <-->|alertes, décisions,<br/>caméras, zones, indicateurs| A
    D <-->|destinataires| N
    A -->|GET /v1/export<br/>alertes jugées, COCO| K[(Réentraînement<br/>Kaggle)]
```

| Étape | Service | Choix |
|---|---|---|
| Analyse continue | `camera-worker` | une boucle par caméra enregistrée, image la plus récente à l'intervalle de la caméra ; caméras ajoutées ou retirées sans redémarrage ; état en ligne / hors ligne |
| Règles | `alert-service` | une règle par zone dessinée sur l'image de la caméra : EPI obligatoires, zone interdite, nombre maximum de personnes, distance aux engins, horaires actifs |
| Confirmation | `alert-service` | infraction vue sur **3 des 5** dernières analyses (même règle, même personne suivie), puis 10 min sans nouvelle alerte pour le même problème |
| Preuve | `alert-service` | capture annotée (zone, personnes, personne en cause) et gros plan |
| Notification | `notifier` | niveau 1 (chef de chantier) selon ses caméras, zones et gravités ; Telegram avec boutons *Vraie infraction* / *Fausse alerte* ; e-mail avec lien |
| Escalade | `alert-service` + `notifier` | alerte sans réaction en 2 min (danger) ou 5 min (avertissement) : niveau 2 (responsable HSE) |
| Décision | console ou Telegram | vraie infraction + action menée, ou fausse alerte + raison ; journal d'audit (qui, quand, quoi) |
| Indicateurs | console | conformité par zone et par jour, précision terrain, temps de réaction |
| Retour aux données | `alert-service` | export COCO des alertes jugées, visages pixellisés, conservation limitée (90 jours) |

Trois principes guident ce découpage :

* **Le modèle propose, le responsable décide.** Aucune alerte n'est close sans décision humaine ; la décision est
  la vérité terrain qui mesure le modèle (précision terrain) et l'améliore (réentraînement).
* **Les fausses alertes coûtent cher.** Un responsable dérangé à tort cesse de lire les alertes : confirmation dans
  le temps, anti-répétition et filtres par destinataire passent avant la vitesse.
* **Données personnelles minimales.** Les URL de caméras ne ressortent jamais avec leurs identifiants, les secrets
  (jeton Telegram, mot de passe SMTP, jeton interne `WORKER_TOKEN`) ne sont que dans `.env`, les images
  d'entraînement ont les visages pixellisés et les preuves sont supprimées après la durée de conservation.

## 1.6 Entraînement et données

Les modèles sont entraînés dans des **notebooks Kaggle** (GPU T4 gratuit) ; le code est versionné sur GitHub dans
`kaggle/<module>/`. Les données préparées sont publiées comme **Kaggle Datasets privés** partagés avec l'équipe, et les
poids sont récupérés avec `kaggle kernels output`. Ni les données, ni les poids, ni les secrets ne sont dans git.

Seules des sources de données **utilisables commercialement** sont retenues (politique dans
[`docs/datasets.md`](../datasets.md)).

## 1.7 Déploiement

Tout le système démarre avec une seule commande :

```bash
docker compose up --build
```

* une image `python:3.11-slim` par service, PyTorch en version CPU (environ 200 Mo au lieu de 2 Go) ;
* un `HEALTHCHECK` par conteneur ; l'orchestrateur attend que les trois services cœur soient `healthy`, et le dashboard
  attend l'orchestrateur ;
* les poids sont montés **en lecture seule** depuis des dossiers ignorés par git (`services/<svc>/weights`) ;
* la configuration (seuils, distances, URL des services) passe par des variables d'environnement ; les secrets
  (`TELEGRAM_BOT_TOKEN`, `SMTP_PASSWORD`, `WORKER_TOKEN`) viennent du fichier `.env`, ignoré par git ;
* la base SQLite et les preuves de la console sont sur un volume (`services/alert-service/data`) : elles survivent à
  un redémarrage.

Test de bout en bout (2026-12-08, PC portable, CPU, poids PPE réels, autres services en stub) : les 8 conteneurs sont
`healthy`, `curl -F image=@site.jpg localhost:8000/v1/analyze` renvoie une `AnalyzeResponse` valide en **2,7 s**,
dont environ 2,5 s d'inférence PPE.

## 1.8 Organisation

* Méthode : **CRISP-DM** pour chaque modèle (compréhension métier, données, préparation, modélisation, évaluation,
  déploiement), **3 sprints** pour le projet (Setup & données, Modèles & services, Innovations & intégration).
* Suivi : *SafeSiteAI Board* (GitHub Project), une issue par tâche, les tâches étant écrites comme fichiers dans
  `.github/backlog/`.
* Git (voir [`docs/git-workflow.md`](../git-workflow.md)) : chaque membre travaille sur ses branches
  `feature/...` ; à la fin de chaque tâche, une pull request vers **`develop`** (branche d'intégration). À la fin
  de chaque module, une pull request `develop` → **`main`** ajoute une **étape numérotée et décrite** (`etape-N`,
  avec sa release) : `main` ne contient que des étapes terminées.
