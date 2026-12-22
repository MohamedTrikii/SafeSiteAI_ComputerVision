# 2. Module PPE (équipements de protection individuelle)

Responsable : Mohamed Triki. Le module suit les six phases de **CRISP-DM** ; chaque phase correspond à une ou plusieurs
issues du board (P1 à P6).

Détails complets : [`docs/datasets.md`](../datasets.md#ppe) (données), [`docs/ppe-model.md`](../ppe-model.md)
(modèle, métriques, analyse d'erreurs), [`services/ppe-service/README.md`](../../services/ppe-service/README.md)
(service).

## 2.1 Compréhension métier

**Objectif** : pour chaque personne visible sur une image de chantier, dire si elle porte ses équipements (casque,
gilet). Le service renvoie un statut par personne :

| Statut | Règle |
|---|---|
| `non_compliant` | au moins un équipement manquant détecté sur la personne |
| `compliant` | au moins un équipement porté détecté, aucun manquant |
| `to_verify` | rien de détecté sur la personne (trop loin, de dos, masquée...) : un humain doit regarder |

**Critère de succès** : en sécurité, **rater un ouvrier sans casque coûte plus cher qu'une fausse alerte**. La
métrique principale est donc le **rappel de la classe No-PPE**, avec un objectif de 0,90 sur la validation. La
précision et le mAP sont suivis mais passent après.

## 2.2 Compréhension des données

Contrainte de départ : n'utiliser que des sources **utilisables commercialement** (licence vérifiée et notée pour
chaque source). Une quinzaine de jeux de données ont été examinés ; ceux sous licence non commerciale ou sans licence ont été
écartés (liste dans `docs/datasets.md`).

| Source retenue | Licence | Images gardées |
|---|---|---:|
| Hard Hat Workers v10 | Domaine public | 6 883 |
| PPE-Unified v1.1 | CC BY 4.0 | 6 087 |
| Ultralytics Construction-PPE | CC BY 4.0 | 990 |
| Construction Site Safety v30 (Roboflow) | CC BY 4.0 | 472 |

Chaque source a ses propres classes (`Hardhat`, `helmet`, `head`, `no_helmet`, `NO-Safety Vest`...) et ses propres
formats (COCO, VOC, YOLO). Une inspection visuelle de chaque source a précédé la fusion.

## 2.3 Préparation des données

Notebook Kaggle `kaggle/ppe/prepare_ppe_data.ipynb`, résultat publié comme Kaggle Dataset privé
`mtrikii/safesiteai-ppe-data` (version 2).

* **Deux classes** : tous les équipements portés (casque, gilet) → `PPE` ; tous les équipements manquants
  (`head`, `no_helmet`, `no_vest`...) → `No-PPE`. Les personnes sont gardées à part (`persons.json`), les autres
  classes (gants, lunettes, engins...) sont retirées.
* **Nettoyage** : 9 410 images sans aucune boîte PPE / No-PPE retirées, 2 861 doublons retirés (même contenu ou même
  hash perceptuel, y compris entre sources), 5 boîtes dégénérées.
* **Découpage** train / val / test sans fuite : les splits d'origine sont gardés quand ils existent, sinon 70 / 15 / 15
  par groupe d'images ; aucun hash n'apparaît dans deux splits.

| Split | Images | PPE | No-PPE | Part No-PPE |
|---|---:|---:|---:|---:|
| train | 9 998 | 25 434 | 10 166 | 28,6 % |
| val | 2 868 | 6 964 | 2 722 | 28,1 % |
| test | 1 566 | 4 417 | 1 634 | 27,0 % |
| **total** | **14 432** | **36 815** | **14 522** | **28,3 %** |

## 2.4 Modélisation

| | |
|---|---|
| Modèle | **Faster R-CNN ResNet50-FPN v2** (torchvision), pré-entraîné COCO, nouvelle tête à 3 sorties (fond, PPE, No-PPE) |
| Pourquoi | détecteur à deux étages, bon sur les petits objets (têtes lointaines) ; code BSD-3, compatible usage commercial |
| Entraînement | Kaggle, GPU Tesla T4, 10 epochs (3,7 h), SGD lr 0,01, warmup + cosine, précision mixte |
| Augmentation | retournement horizontal, couleur, échelle ; images redimensionnées à 640 px (max 1 024) |
| Sélection | meilleur checkpoint sur la validation : epoch 8 (score = 0,5 · mAP@50 + 0,5 · AP50 No-PPE) |
| Seuil de décision | **0,30**, choisi sur la validation : le seuil le plus haut qui garde un rappel No-PPE ≥ 0,90 |

![mAP de validation par epoch](../img/ppe/v3-map-curves.png)

## 2.5 Évaluation

Sur le **jeu de test** (1 566 images jamais utilisées pour entraîner ni pour choisir quoi que ce soit), IoU 0,5,
score ≥ 0,30 :

| Classe | AP50 | AP50:95 | Précision | Rappel |
|---|---:|---:|---:|---:|
| PPE | 0,930 | 0,553 | 0,796 | 0,948 |
| **No-PPE** | 0,850 | 0,490 | 0,672 | **0,878** |
| **Global** | mAP@50 **0,890** | mAP@50:95 **0,522** | | |

En pratique : sur 10 ouvriers sans équipement, 9 sont signalés et 1 est raté (environ 1 sur 8) ; environ 1 alerte
No-PPE sur 3 est fausse. Le rappel passe de 0,902 en validation à 0,878 en test : écart normal entre les deux jeux.

**Analyse d'erreurs** (199 No-PPE ratés, 699 fausses alertes) :

* le modèle est fiable sur les ouvriers **de taille moyenne et bien éclairés** (rappel 0,91 à 0,92) et plus faible sur
  les ouvriers **petits (lointains)** (0,83), **sombres** (0,77), **coupés par le bord** (0,76) ou en **foule** (0,81) ;
* il baisse sur les images **différentes des données d'entraînement** : la source Construction Site Safety (images
  416 px très retouchées, 3 % de l'entraînement) tombe à 0,39 de rappel. Le même risque existe sur les caméras d'un
  nouveau chantier ;
* 65 % des fausses alertes tombent sur le « fond », mais l'examen visuel montre que beaucoup sont de **vrais ouvriers
  sans casque ou sans gilet non annotés** dans les données : la précision réelle est supérieure à 0,67.

**Décision** : le modèle est assez bon pour alimenter le service, à condition de ne pas être le seul garde-fou pour
les cas faibles (ouvriers lointains, sombres) : le statut `to_verify` et le placement des caméras couvrent une partie de
ces cas.

## 2.6 Déploiement : `ppe-service`

Service FastAPI, port 8002, route `POST /v1/ppe/detect` (image + liste des personnes).

1. **Détection** : le modèle tourne une seule fois sur l'image entière. Les poids sont chargés au démarrage depuis un
   volume en lecture seule (`torch.load(weights_only=True)`).
2. **Association à une personne** : chaque boîte PPE / No-PPE va à la personne dont la boîte la couvre le plus
   (au moins 50 % de sa surface, *IoA ≥ 0,5*) ; en cas d'égalité, à la personne qui contient son centre, puis à la plus
   petite boîte (la personne la plus proche). Les boîtes hors de toute personne sont ignorées.
3. **Statut** par personne selon la règle de la section 2.1.

**Robustesse** : si les poids manquent ou sont illisibles, le service démarre quand même en **mode dégradé** (log
`DEGRADED MODE`) et répond `to_verify` pour tout le monde, au lieu de faire tomber toute l'analyse. Les seuils, le
périphérique (CPU / GPU) et la taille d'entrée se règlent par variables d'environnement.

**Tests** : 23 tests pytest, dont les cas de la règle d'association (équipement dans une personne, hors de toute
personne, à cheval sur deux personnes, PPE et No-PPE sur la même personne, aucune détection) et le mode dégradé. Ils
tournent sans GPU et sans poids ; un test de plus charge le vrai modèle quand les poids sont présents.

**Performance** : 0,16 s par image sur GPU T4 ; environ 2,5 s sur le CPU d'un PC portable (3,4 s sur 4 cœurs Kaggle).
Suffisant pour une analyse image par image, trop lent pour de la vidéo en direct sans GPU.

## 2.7 Limites et suite

* **Casque et gilet sont une seule classe.** Le service ne peut pas exiger *les deux* : un ouvrier avec casque mais
  sans gilet est `compliant` si le modèle ne voit pas le gilet manquant. Correction prévue : quatre classes (`helmet`,
  `vest`, `no_helmet`, `no_vest`) dans la prochaine version des données.
* **Dépendance à person-service** : une alerte n'existe que si la personne est détectée.
* **Données** : ajouter des images sombres et lointaines, réannoter un échantillon des fausses alertes pour mesurer la
  vraie précision.
* **Modèle** : taille d'entrée plus grande (800 px) pour les petites têtes, quelques epochs de plus (le mAP@50:95
  montait encore à l'epoch 10).
* **Suivi en production** : enregistrer la part de `to_verify` et de `non_compliant` par caméra ; une hausse brutale
  signale une caméra déplacée, un éclairage changé ou des images trop différentes des données d'entraînement. Dans ce
  cas, annoter quelques centaines d'images de ce chantier et réentraîner (retour à la phase 3 de CRISP-DM).

## 2.8 Deuxième itération CRISP-DM : modèle v2

L'évaluation de la v1 (section 2.5) a renvoyé à la phase de **préparation des données** et de **modélisation**, comme le
prévoit le cycle CRISP-DM :

| Constat de la v1 | Changement dans la v2 |
|---|---|
| Casque et gilet dans une seule classe : impossible d'exiger les deux | **4 classes** : casque, gilet, sans casque, sans gilet. Le service applique la règle de la zone (`PPE_REQUIRED`) |
| Ouvriers lointains moins bien détectés (rappel 0,83) | entrée à **800 px** au lieu de 640, entraînement **multi-échelle** (640 à 960 px) |
| Images sombres (rappel 0,77) | augmentation de luminosité et de contraste plus forte |
| Gilets et « sans gilet » rares dans les données | **suréchantillonnage** des images qui en contiennent (méthode LVIS) |
| Temps CPU de 2,5 à 3,4 s par image | évaluation et chronométrage aussi à 640 px, pour choisir la taille d'inférence sur des chiffres |

Les images et le découpage train / val / test sont **identiques** à ceux de la v1 (vérifié boîte par boîte) : les deux
modèles sont comparés sur les mêmes images de test, avec les mêmes métriques regroupées en PPE / No-PPE.
**Règle de déploiement** : la v2 ne remplace la v1 que si son rappel No-PPE est au moins égal (0,878) sans perte de
précision. Cette règle a été fixée **avant** l'entraînement.

**Résultats** (entraînement Kaggle sur T4 : 11 époques en 7 h, meilleure époque 10, seuil 0,40 choisi sur la validation ;
détail dans [docs/ppe-model.md](../ppe-model.md#model-v2-results)) :

| Test, 1 566 images, classes regroupées | v1 | v2 |
|---|---:|---:|
| **Rappel No-PPE** | 0,878 | **0,883** |
| **Précision No-PPE** | 0,672 | **0,698** |
| No-PPE manqués / fausses alertes | 199 / 699 | **191 / 623** |
| mAP@50 / mAP@50:95 | 0,890 / 0,522 | **0,893 / 0,531** |

La règle est respectée : **la v2 devient le modèle de ppe-service**. Le gain sur les classes regroupées est faible ;
le vrai gain est que la v2 dit **quel équipement manque**. Les groupes visés progressent un peu (petites boîtes
0,83 → 0,84, boîtes sombres 0,77 → 0,79) mais restent les cas difficiles.

Limite : l'absence de casque est bien détectée (rappel 0,94), l'absence de gilet ne l'est pas encore (rappel 0,67,
précision 0,43). La source Hard Hat Workers (environ la moitié des images) n'annote jamais les gilets : le modèle a
appris des gilets et des torses visibles comme du fond. La correction relève des données (annoter les gilets sur un
échantillon de ces images), pas du modèle : c'est le point de départ d'une troisième itération.

## 2.9 Troisième itération CRISP-DM : modèle v3

La v2 a laissé deux constats. Ils renvoient aux phases de **compréhension métier**, de **préparation des données** et
de **modélisation** :

| Constat de la v2 | Changement dans la v3 |
|---|---|
| Un chantier exige aussi des gants, des lunettes, des bottes ou un masque | **12 classes** : six équipements (casque, gilet, gants, lunettes, bottes, masque), chacun porté ou absent. Le service accepte les six dans `PPE_REQUIRED` |
| Absence de gilet mal détectée : Hard Hat Workers n'annote jamais les gilets, et le modèle les apprend comme du fond | **loss fédérée** : pour chaque image, les classes que sa source n'annote pas sont retirées du calcul de la perte. Un gilet non annoté n'est plus appris comme du fond |
| Les sources n'annotent pas les mêmes équipements | la préparation enregistre, pour chaque image, **les classes que sa source annote** (une classe compte si la source en a au moins 10 boîtes) |
| Étiquettes bruitées | **nettoyage des images d'entraînement** : boîtes trop petites pour être vues (moins de 8 px à la taille d'entraînement), doublons, et étiquettes contradictoires (« casque » et « sans casque » sur la même personne). Environ 2 % des boîtes sont retirées |

**Évaluation fédérée** : l'AP, le rappel et la précision de chaque classe sont calculés **seulement sur les images dont
la source annote cette classe**. Sinon, un gilet correctement détecté sur une image Hard Hat Workers compterait comme une
fausse alerte.

**Comparaison avec la v2** :
- Le découpage de validation est identique à celui de la v2, et celui de test l'est aussi à une image près (vérifié par
  fichier d'origine) : le test v3 a une image de plus, qui ne contient que des masques.
- Le nettoyage ne touche que les images d'entraînement.
- Les résultats sont comparés avec les mêmes métriques regroupées PPE / No-PPE (casque et gilet seulement) que pour la
  v1 et la v2.
- La **règle de déploiement** reste la même, fixée avant l'entraînement : la v3 ne remplace la v2 que si son rappel
  No-PPE est au moins égal (0,883) sans perte de précision (0,698).

**Premier entraînement (run 1)** : 6 époques sur 12 seulement, la limite de 12 h d'une session Kaggle étant atteinte
(78 min par époque). Son **évaluation** a surtout révélé une erreur de données, ce qui renvoie à la phase de
**préparation** : la source C de PPE-Unified est elle-même une fusion de jeux d'un seul équipement (familles de fichiers
casque, masque, gants...). La préparation la déclarait comme annotant tous ses équipements partout, si bien que des têtes
nues et des mains non annotées étaient apprises comme du fond. Correction : un groupe d'annotation par famille de
fichiers, et 3 180 images de lunettes inutilisables retirées.

**Deuxième entraînement (run 2)**, sur les données corrigées : 12 époques en deux sessions Kaggle (15,1 h de T4), la
seconde reprenant le point de sauvegarde de la première. Comparaison avec la v2 sur les **1 565 mêmes images de test**,
chaque classe comptée seulement sur les images dont la source l'annote (d'où une précision de la v2 plus haute qu'en
2.8 : 0,765 au lieu de 0,698, les gilets non annotés de Hard Hat Workers ne comptant plus comme fausses alertes) :

| Test, 1 565 images | v2 | v3 run 2 |
|---|---:|---:|
| Équipement manquant (casque ou gilet), rappel | 0,883 | **0,889** |
| Équipement manquant, précision | 0,765 | 0,765 |
| **Tête nue (`no_helmet`), rappel** | **0,939** (80 manquées) | 0,910 (117 manquées) |
| Gilet absent (`no_vest`), rappel | 0,665 | **0,804** |
| mAP@50, toutes les classes du modèle | 0,824 (4 classes) | 0,759 (12 classes) |

Les quatre nouveaux équipements, rappel / précision : bottes 0,70 / 0,85 et gants 0,76 / 0,64 (utilisables),
lunettes 0,80 / 0,44 et masque 0,57 / 0,16 (une alerte sur deux, puis cinq sur six, serait fausse : inutilisables).

**Décision (20/12/2026) : la v2 reste le modèle de ppe-service.** La v3 respecte la règle globale (à 0,001 près en
précision), mais elle rate 37 têtes nues de plus, l'infraction la plus fréquente : les têtes nues sont 80 % des
équipements manquants du test. La v3 est gardée comme démonstrateur six équipements (bottes et gants activables, masque
et lunettes désactivés dans `PPE_REQUIRED`).

**Analyse de la perte sur les têtes nues** : ppe102, source ajoutée pour la v3, porte 56 % des boîtes `no_helmet`
d'entraînement, mais ses boîtes ne couvrent que les cheveux, sur des photos de bureau et des selfies. La v3 a donc appris
une autre définition de « tête nue » que celle des chantiers. Seul un entraînement sans ppe102 peut le confirmer : c'est
la quatrième itération.

## 2.10 Quatrième itération CRISP-DM : modèle v4

L'évaluation de la v3 renvoie à la **préparation des données** (retirer ppe102) et à la **modélisation** (garder ce qui a
amélioré les gilets). Objectif : le rappel sur les têtes nues de la v2 et le rappel sur les gilets de la v3, dans un seul
modèle.

| Constat de la v3 | Changement dans la v4 |
|---|---|
| ppe102 enseigne une autre définition de « tête nue » | ppe102 et siabar retirés de l'entraînement : mêmes **4 sources** que la v2 |
| Masque et lunettes inutilisables, et 12 classes coûtent en rappel sur le casque | retour aux **4 classes** de la v2 |
| La loss fédérée et les étiquettes corrigées ont fait gagner 14 points de rappel sur les gilets | **gardées** |
| Ancres de 16 px utiles pour les petits équipements (lunettes, masque), pas pour le casque | ancres par défaut, comme la v2 |

Les données de la v4 sont celles de la v2 à une image près (9 997 images d'entraînement contre 9 998), avec les
étiquettes corrigées de la v3. **Règle de déploiement**, fixée avant l'entraînement : rappel et précision sur les
équipements manquants au moins égaux à ceux de la v2 (0,883 / 0,765), **et** rappel `no_helmet` au moins égal à celui
de la v2 moins 0,01 (0,929).

**Résultats** (12 époques en une session, 6,7 h de T4, meilleure époque 8 ; détail dans
[docs/ppe-model.md](../ppe-model.md#model-v4-results)) :

| Test, 1 565 images | v2 | v4 | Règle |
|---|---:|---:|---|
| Équipement manquant, rappel | 0,883 | **0,890** | respectée |
| Équipement manquant, précision | 0,765 | **0,791** | respectée (60 fausses alertes de moins) |
| **Tête nue, rappel** | **0,939** (80 manquées) | 0,917 (108 manquées) | **non respectée** (≥ 0,929) |
| Gilet absent, rappel | 0,665 | **0,782** | |
| mAP@50 (4 classes) | 0,824 | **0,870** | |

Aucun seuil choisi sur la validation ne comble l'écart : au seuil 0,15, le rappel sur les têtes nues atteint 0,930 mais
la précision tombe à 0,686. **Décision (21/12/2026) : la v2 reste en production.** La v4 est meilleure sur tous les
autres chiffres.

**Évaluation détaillée** : la perte n'est pas répartie au hasard.

* Elle se concentre sur **UC-PPE** (15 des 28 têtes manquées en plus). Les données UC-PPE sont pourtant les mêmes que
  pour la v2 (990 images, quatre classes annotées).
* C'est un effet de **taille** : sur UC-PPE, la v4 trouve 31 % des têtes de moins de 16 px contre 65 % pour la v2
  (validation : 0 % contre 28 %). Ce sont des têtes de 10 à 30 px dans des photos de 1 600 à 2 000 px, soit 5 à 15 px à
  l'entrée du modèle. Au-delà de 64 px, les deux modèles sont égaux (0,98).
* Sur Hard Hat Workers, dont les petites images (416 px) sont agrandies à 800 px, les deux modèles sont égaux.
* La v3 avait la même faiblesse sur UC-PPE (40 têtes manquées contre 23 pour la v2), et retirer ppe102 ne l'a presque
  pas changée (38 pour la v4). Le seul changement commun à la v3 et à la v4, absent de la v2, est
  l'**augmentation « caméra »** : flou, bruit et compression JPEG (qualité 30 à 80), ajoutés pour imiter les flux
  RTSP. Elle efface les quelques pixels d'une tête lointaine tout en gardant sa boîte comme cible.

**Suite : retour à la modélisation (v4b).** Même entraînement que la v4, augmentation caméra désactivée, tout le reste
identique : un seul facteur change, pour que le résultat confirme ou infirme la cause. Même règle de déploiement. Si
la v4b la respecte, elle remplace la v2 dans ppe-service (phase de **déploiement**). Si elle ne la respecte pas, la
cause est ailleurs (loss fédérée ou étiquettes de PPE-Unified), et la v2 reste en production.

**Résultats de la v4b** (12 époques, 6,8 h de T4, meilleure époque 10 ; détail dans
[docs/ppe-model.md](../ppe-model.md#model-v4b-results)) :

| Test, 1 565 images | v2 | v4 | v4b | Règle |
|---|---:|---:|---:|---|
| Équipement manquant, rappel | 0,883 | **0,890** | 0,886 | respectée |
| Équipement manquant, précision | 0,765 | 0,791 | **0,823** | respectée (133 fausses alertes de moins que la v2) |
| **Tête nue, rappel** | **0,939** (80 manquées) | 0,917 (108) | 0,908 (120) | **non respectée** (≥ 0,929) |
| Gilet absent, rappel | 0,665 | 0,782 | **0,798** | |
| Têtes nues UC-PPE de moins de 16 px, rappel | **0,65** | 0,31 | 0,23 | |

**Évaluation.** L'hypothèse est **réfutée** : sans flou, bruit ni compression JPEG, la v4b ne retrouve pas les petites
têtes d'UC-PPE. L'augmentation caméra n'est donc pas la cause principale. Le seuil n'explique pas non plus l'écart :
au seuil 0,45, la v4b égale la v2 sur la validation (précision 0,766, têtes nues 0,939), mais sur le test elle reste à
0,922 sur les têtes nues. Choisir un seuil sur le test reviendrait à régler le modèle sur les données d'évaluation, ce
que la méthode exclut. Restent deux causes possibles, communes à v3, v4 et v4b et absentes de la v2 : la loss fédérée
et les données préparées pour la v3 (étiquettes de PPE-Unified corrigées).

**Décision (22/12/2026) : la v2 reste en production**, comme prévu avant l'entraînement. Chaque nouveau test d'un
facteur coûte environ 7 h de GPU. Pour les petites têtes, deux pistes sont plus utiles qu'un nouvel entraînement à
l'aveugle : les images du chantier jugées dans la console (export P15, #29), qui ramènent le cycle vers les
phases 2 et 3, et une inférence par tuiles sur les grandes images.

## 2.11 Phase 6 de CRISP-DM : déploiement et suivi (console HSE)

Dans CRISP-DM, un modèle n'est pas terminé quand il est évalué : la **phase 6, déploiement**, le met entre les mains
de l'utilisateur et organise son **suivi** et sa **maintenance**. La méthode y prévoit quatre tâches génériques ; la
console HSE (sprint 3, tâches P10 à P15) en est la réalisation pour le module PPE :

| Tâche de la phase 6 (CRISP-DM) | Réalisation | Issue |
|---|---|---|
| **Planifier le déploiement** | contrats `Camera`, `ZoneRule`, `Alert`, `Decision` (0.4.0) : ce que le système fournit au chef de chantier | P10 (#24) |
| | `camera-worker` : chaque caméra enregistrée est analysée en continu, console ouverte ou non | P11 (#25) |
| | `alert-service` : règles par zone, confirmation sur 3 des 5 dernières analyses, preuves, cycle de vie | P12 (#26) |
| | notifications (application, Telegram, e-mail) et console Streamlit | P13 (#27), P14 (#28) |
| **Planifier le suivi et la maintenance** | décision du responsable sur chaque alerte (vraie infraction / fausse alerte + raison), journal d'audit | P12 (#26) |
| | indicateur de **précision terrain** : part des alertes confirmées, par caméra. Une baisse signale un écart entre les images du chantier et les données d'entraînement | P14 (#28) |
| | export des alertes jugées en images annotées (COCO) : **retour aux phases 2 et 3** (compréhension et préparation des données) | P15 (#29) |
| **Rapport final** et **revue du projet** | ce rapport ; décisions de déploiement datées (2.8 à 2.10) | |

Deux choix de la phase de déploiement découlent directement de l'**évaluation** (phase 5) :

* **Confirmation dans le temps** : à son seuil de fonctionnement, le modèle v2 donne environ une fausse alerte sur
  quatre (précision 0,765 sur les équipements manquants). Une alerte n'est donc levée que si l'infraction est vue sur
  3 des 5 dernières analyses : une erreur isolée du modèle ne dérange personne.
* **La décision dans la notification** (P13) : le message Telegram porte la photo annotée et les boutons *Vraie
  infraction* / *Fausse alerte*. Juger une alerte prend deux clics depuis le chantier : sans cela, les décisions,
  donc la précision terrain et les données de réentraînement, manqueraient. Une alerte sans réaction est escaladée
  au niveau supérieur (responsable HSE) après 2 min (danger) ou 5 min (avertissement).
* **Précision terrain** : les métriques de test sont mesurées sur des jeux publics. La seule mesure fiable sur un
  chantier réel vient des décisions des responsables : c'est elle qui déclenchera un réentraînement.

La boucle complète de CRISP-DM devient ainsi automatique : **déploiement → décisions du terrain → nouvelles données
annotées → préparation → modélisation → évaluation → déploiement**.

**Retour aux données (P15).** Chaque décision du responsable devient une étiquette :

| Décision | Étiquette de la boîte « équipement manquant » du modèle |
|---|---|
| vraie infraction | `no_<équipement>` : exemple positif, vérifié sur le terrain |
| fausse alerte, raison « équipement porté » | `<équipement>` : **exemple difficile**, l'erreur exacte du modèle |
| fausse alerte, autre raison (hors zone, image floue…) | non exportée : aucune boîte ne peut être étiquetée ; la raison est gardée dans le manifeste |

L'export (`GET /v1/export` d'alert-service) suit le format COCO des sources Roboflow : le carnet de préparation le
lit comme une source de plus (`field`), versée entièrement dans le train, pour que la validation et le test restent
ceux des modèles v1 à v4 et que la comparaison reste valable. Trois choix répondent aux limites vues en phase 5 et
aux contraintes du terrain :

* **seuls les équipements jugés sont étiquetés** ; le préfixe du nom de fichier (`helmet__`) sert de groupe
  d'annotation, et les autres classes ne sont pas apprises comme du fond sur ces images ;
* **l'image garde la taille du cadre**, grisée hors de la personne jugée : l'entraînement ramène le petit côté à
  800 px, et un gros plan seul serait agrandi environ 9 fois. Les têtes restent à leur échelle réelle, celle où le
  modèle v4 a perdu du rappel (section 2.10) ;
* **vie privée** : les visages sont pixellisés avant l'écriture de l'image (zone du visage sous chaque boîte de
  tête, haut des personnes sans tête détectée) ; les alertes masque et lunettes, portés sur le visage, ne sont pas
  exportées ; les preuves des alertes terminées sont supprimées après `RETENTION_DAYS` (90 jours par défaut), et
  chaque suppression est tracée dans l'historique de l'alerte.
