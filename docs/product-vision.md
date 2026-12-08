# SafeSiteAI : vision produit

Statut : **proposition, à valider par l'équipe** (Mohamed, Ibrahim, Skandar) et l'encadrant.
Date : 2026-12-08. Auteur : Mohamed Triki.

## 1. En une phrase

SafeSiteAI est une **console de prévention HSE** : elle se branche sur les caméras d'une usine ou d'un chantier,
détecte en temps réel les situations dangereuses (EPI manquant, personne en zone interdite, personne trop près d'un
engin), envoie au responsable une **notification avec la capture**, et c'est **le responsable qui décide** s'il s'agit
d'une vraie infraction ou d'une fausse alerte. Chaque décision sert ensuite à rendre le modèle plus fiable.

## 2. Problème

* Un responsable HSE ou un chef de chantier ne peut pas surveiller toutes les zones en permanence. Les infractions
  (casque retiré, gilet oublié, passage sous une charge) se voient trop tard, souvent après un accident.
* Les caméras existent souvent déjà, mais personne ne regarde les écrans.
* Un système 100 % automatique n'est pas acceptable : les modèles se trompent (aujourd'hui environ 1 alerte No-PPE sur
  3 est fausse), et une sanction ne peut pas reposer sur une machine.

**Notre réponse : la machine trie, l'humain décide.**

## 3. Utilisateurs

| Rôle | Ce qu'il fait dans SafeSiteAI |
|---|---|
| **Responsable HSE** (usine, entreprise de BTP) | reçoit les alertes, décide, suit les indicateurs, exporte les rapports d'audit |
| **Chef de chantier / chef d'équipe** | reçoit les alertes de ses zones sur son téléphone, agit sur place (rappel, arrêt de tâche) |
| **Administrateur** | ajoute les caméras, dessine les zones, règle les règles et les seuils, gère les comptes |
| **Direction** | consulte le rapport hebdomadaire |

## 4. Parcours principal

```mermaid
flowchart LR
    C[Caméras IP<br/>RTSP] --> W[camera-worker<br/>analyse 24/7]
    W --> E[Moteur d'alertes<br/>confirmation dans le temps]
    E --> A[(Alerte + capture)]
    A --> N[Notification<br/>app · Telegram · e-mail]
    N --> R{Responsable}
    R -->|Vraie infraction<br/>+ action| T[Traçabilité<br/>rapports HSE]
    R -->|Fausse alerte<br/>+ raison| D[(Images annotées)]
    T --> D
    D --> M[Réentraînement<br/>du modèle]
    M --> W
```

1. Une caméra filme une zone où le casque est obligatoire.
2. Un ouvrier sans casque est vu sur 3 des 5 dernières analyses : l'alerte est **confirmée**.
3. Le chef de chantier reçoit sur Telegram : la capture annotée, un gros plan sur la personne, la caméra, la zone,
   l'heure, la règle enfreinte, et deux boutons **Vraie infraction** / **Fausse alerte**.
4. Il clique *Vraie infraction*, choisit l'action (« rappel oral »). L'alerte est clôturée et comptée dans les
   indicateurs.
5. S'il clique *Fausse alerte* (« casque bien porté »), l'image part dans le lot de réentraînement.
6. Sans réaction en 5 minutes, le responsable HSE est prévenu (escalade).

## 5. Fonctionnalités

### 5.1 Sources d'images (déjà en place, gardées)

La console garde les quatre façons de fournir des images :

| Source | Usage |
|---|---|
| **Importer une image** | contrôle ponctuel, démonstration |
| **Importer une vidéo** | analyse d'un enregistrement après un incident, export des événements en CSV |
| **Live** | suivre un flux en direct dans la console (RTSP, HTTP, webcam) |
| **Caméras connectées** | caméras enregistrées une fois, surveillées en continu par le serveur, même console fermée |

### 5.2 Caméras et zones

* Ajouter une caméra : nom, URL RTSP, site, emplacement. État affiché : en ligne, hors ligne, dernière image reçue.
* Dessiner les zones sur l'image de la caméra.
* Une **règle par zone** :

| Règle | Exemple |
|---|---|
| Casque obligatoire | zone de levage |
| Gilet obligatoire | zone de circulation des engins |
| Zone interdite | sous une charge suspendue, périmètre d'une machine |
| Nombre maximum de personnes | nacelle, local technique |
| Distance minimale aux engins | aire de chargement |
| Horaires actifs | règle valable de 7 h à 18 h seulement |

### 5.3 Moteur d'alertes

* **Confirmation dans le temps** : une infraction déclenche une alerte seulement si elle est vue sur *k* des *n*
  dernières analyses (par défaut 3 sur 5). C'est le premier filtre contre les fausses alertes du modèle.
* **Anti-répétition** : un même problème (même caméra, même règle, même personne suivie) ne renvoie pas de
  notification avant X minutes.
* **Gravité** : `danger` (zone interdite, personne près d'un engin en mouvement, feu) ou `warning` (EPI manquant,
  capacité dépassée). Les canaux et l'escalade dépendent de la gravité.
* **Preuve** : capture annotée, gros plan sur la personne, et plus tard un clip de 10 s (5 s avant, 5 s après).

### 5.4 Notifications

| Canal | Contenu | Version |
|---|---|---|
| **Dans l'application** | alerte en temps réel dans la file, son | V1 |
| **Telegram** | photo annotée + boutons *Vraie infraction* / *Fausse alerte* dans le message | V1 |
| **E-mail** | capture en pièce jointe, lien vers l'alerte ; résumé quotidien | V1 |
| **WhatsApp / SMS** | message court + lien (service payant : API WhatsApp Business ou opérateur SMS) | V2 |

Chaque utilisateur choisit ses canaux et ses zones. Escalade au niveau au-dessus si personne ne réagit dans le délai.

### 5.5 Décision et traçabilité

Cycle de vie d'une alerte :

```mermaid
stateDiagram-v2
    [*] --> Nouvelle
    Nouvelle --> Vue: ouverte
    Nouvelle --> Escaladée: délai dépassé
    Escaladée --> Vue
    Vue --> Confirmée: Vraie infraction
    Vue --> Rejetée: Fausse alerte
    Confirmée --> Clôturée: action enregistrée
    Rejetée --> [*]
    Clôturée --> [*]
```

* **Vraie infraction** : action menée (rappel oral, arrêt de la tâche, EPI fourni, formation), commentaire.
* **Fausse alerte** : raison (EPI bien porté, pas une personne, hors zone, image floue, autre).
* Qui a décidé, quand, avec quoi : tout est conservé (journal d'audit, utile pour l'ISO 45001).

Le vocabulaire est celui de la **prévention** (« infraction constatée, action corrective »), pas de la sanction
individuelle : c'est mieux accepté par les équipes et plus solide juridiquement.

### 5.6 Indicateurs et rapports

* Taux de conformité par zone, par caméra, par équipe (horaire), par jour ; tendance sur 4 semaines.
* Zones et caméras les plus à risque ; heures les plus à risque.
* **Précision terrain** : part des alertes confirmées par les responsables, par caméra. C'est l'indicateur de qualité
  du modèle qui compte pour le client.
* Délai moyen de réaction aux alertes.
* Rapport PDF hebdomadaire (direction, audit).

## 6. Fiabilité du modèle

État actuel (test, 1 566 images) : rappel No-PPE **0,878**, précision No-PPE **0,672**, plus faible sur les ouvriers
lointains (0,83), sombres (0,77) et sur des images différentes des données d'entraînement (0,39 sur une source).
Détails : [`docs/ppe-model.md`](ppe-model.md).

| Action | Effet attendu | Effort |
|---|---|---|
| Confirmation sur plusieurs images (5.3) | forte baisse des fausses alertes sans toucher au modèle | faible |
| **4 classes** : `helmet`, `vest`, `no_helmet`, `no_vest` | exiger casque **et** gilet selon la zone ; 3 des 4 sources ont déjà ces classes | moyen |
| Entrée 800 px, plus d'epochs | meilleure détection des têtes lointaines | faible |
| Seuil réglable par caméra | adaptation à l'éclairage et à la distance | faible |
| Jeu de test « caméras réelles » | mesure honnête sur des images de site, pas seulement des photos | moyen |
| **Boucle de retour** : décisions des responsables → images annotées → réentraînement | le modèle s'adapte à chaque site client | inclus dans le produit |

Règle de mise à jour : un nouveau modèle n'est déployé que s'il fait mieux que l'actuel sur le jeu de test du site.

**Objectifs pour un pilote** (à valider) : après confirmation dans le temps, au moins 80 % d'alertes confirmées
(précision terrain) et moins de 1 infraction réelle ratée sur 10 sur un échantillon vérifié à la main.

## 7. Architecture cible

```mermaid
flowchart TB
    subgraph Site[Serveur sur site, PC avec GPU]
        CW[camera-worker<br/>1 boucle par caméra] -->|image| O[orchestrator]
        O --> P[person] & PPE[ppe] & V[vehicle]
        CW --> AL[alert-service<br/>règles, confirmation, preuves]
        AL --> DB[(Base de données<br/>caméras, zones, alertes, décisions)]
        AL --> NO[notifier<br/>Telegram, e-mail, WhatsApp/SMS]
        UI[Console<br/>Streamlit en V1] --> AL
        UI --> O
    end
    Cam[Caméras IP] -->|RTSP| CW
    NO --> Tel[Téléphones des responsables]
```

* **Services existants inchangés** : person, ppe, vehicle, orchestrator, contrats actuels.
* **Nouveaux services** :
  * `camera-worker` : lit les caméras enregistrées en continu (toujours l'image la plus récente, reconnexion
    automatique), envoie les images à l'orchestrateur, transmet les résultats au moteur d'alertes.
  * `alert-service` : règles par zone, confirmation dans le temps, anti-répétition, captures, cycle de vie des alertes,
    API pour la console. Base SQLite en V1, PostgreSQL ensuite.
  * `notifier` : envoi par canal, boutons Telegram, escalade.
* **Sur site** : les vidéos ne quittent pas l'usine (confidentialité), et un GPU donne environ 6 images/s par caméra
  au lieu d'une toutes les 3 s sur CPU.
* **Nouveaux contrats** dans `shared/schemas.py` : `Camera`, `ZoneRule`, `Alert`, `Decision`. **Ils demandent
  l'accord des 3 membres** (règle du projet).

## 8. Interface : étapes

| Version | Interface | Contenu |
|---|---|---|
| **V1** (soutenance) | **Streamlit amélioré**, plusieurs pages | Sources (image, vidéo, live, caméras), File des alertes + décision, Caméras et zones, Indicateurs |
| **V2** | **Application web + mobile** (backend FastAPI existant, frontend web, application mobile avec notifications push) | tout V1, comptes et rôles, WhatsApp / SMS, rapports PDF |
| **V3** | produit multi-sites | plusieurs usines ou chantiers, réentraînement automatique, clips vidéo |

L'API (`alert-service`, orchestrateur) est conçue dès la V1 pour servir la future application web et mobile : la
migration remplace l'interface, pas le système.

## 9. Cadre légal et éthique

* **Données personnelles** : en Tunisie, loi organique 2004-63 et INPDP (la vidéosurveillance a ses propres règles,
  avec une autorisation préalable) ; RGPD pour un client européen. **À faire vérifier par un juriste avant tout
  pilote.**
* **Par défaut** :
  * information des salariés et panneau « zone vidéo-surveillée » ;
  * captures conservées une durée limitée (par exemple 30 jours, réglable) ;
  * visages floutés sur les captures envoyées ;
  * **pas de reconnaissance faciale** : le module face-id est retiré ou n'est activé qu'avec un consentement écrit.
* **Finalité** : prévention des accidents. Le système signale, l'humain décide, aucune décision automatique sur une
  personne.

## 10. Risques

| Risque | Parade |
|---|---|
| Trop de fausses alertes, les responsables ignorent les notifications | confirmation dans le temps, seuils par caméra, suivi de la précision terrain |
| Caméras mal placées (trop loin, contre-jour) | guide d'installation, test de chaque caméra à l'ajout |
| Pas de GPU chez le client | analyse plus espacée (une image toutes les quelques secondes), suffisante pour les EPI |
| Refus des salariés | prévention plutôt que sanction, floutage, transparence |
| Licences des données et modèles pour la vente | sources commerciales seulement (déjà en place), revue juridique (`THIRD_PARTY_NOTICES.md`) |

## 11. Plan V1 (sprint 3)

| Clé | Tâche | Dépend de |
|---|---|---|
| P10 | Contrats `Camera`, `ZoneRule`, `Alert`, `Decision` (accord des 3 membres) | |
| P11 | `camera-worker` : caméras enregistrées, analyse continue, état en ligne / hors ligne | P10 |
| P12 | `alert-service` : règles par zone, confirmation k sur n, anti-répétition, captures, cycle de vie, SQLite | P10 |
| P13 | `notifier` : dans l'application, Telegram (photo + boutons), e-mail, escalade | P12 |
| P14 | Console Streamlit multi-pages : Sources, File des alertes + décision, Caméras et zones, Indicateurs | P12 |
| P15 | Export des décisions en images annotées (COCO) pour le réentraînement | P12 |
| P16 | Modèle PPE v2 : 4 classes, entrée 800 px, comparaison avec v1 | |

Les tâches sont dans `.github/backlog/` avec le statut `draft` : elles ne sont créées sur GitHub qu'après validation.

## 12. Décisions à prendre en équipe

1. Valider la vision et le découpage V1 / V2 / V3.
2. Valider les nouveaux contrats (P10).
3. Face-id : retirer, ou garder en option avec consentement ?
4. Objectifs du pilote (section 6) et site pilote possible (usine ou chantier d'un contact).
