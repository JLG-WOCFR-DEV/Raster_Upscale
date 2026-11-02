# Roadmap — Raster Upscale

**Page active unique depuis le 16 octobre 2026.** Elle seule fixe l'ordre des prochains
travaux. Les autres roadmaps et handoffs sont historiques : ils conservent contrats,
identifiants et preuves, mais ne désignent plus le prochain lot. Un nouveau plan se
traduit par une mise à jour de cette page ; un document de détail peut exister s'il
est lié depuis la table ci-dessous.

Ordre de vérité inchangé ([protocole](.grok/skills/upscale-lab-protocol/SKILL.md)) :
qualité mesurée → choix du moteur → portage matériel → garde-fous → interface.

## État au 1er novembre 2026

- **App livrée localement le 26 septembre** : paquet Mac arm64 signé ad hoc, Lanczos
  inclus, SeedVR2 créatif expérimental installé séparément.
  [Reçu et limites](docs/releases/2026-09-26/RELEASE.md).
- **Validation courante du 17 octobre** : gate complet vert sur `86b1193` :
  1 246 Python, deux skips préexistants, 295 frontend, 110 Rust ; couverture
  82,64 %. Les 38 UI passent séparément.
  [Preuve de reprise des lots Grok](docs/r16/R16-04b-integrated-checks.json).
  Les sources suivies, le helper approuvé et le pointeur du runtime installé
  restent identiques pendant le gate. Une candidate locale `86b1193` est construite
  et signée ; [qualification native partielle](docs/r16/R16-05-matrice.md), aucune
  nouvelle livraison utilisateur.
- **M18** : lots 01 à 07 livrés côté sources ; M18-08 partiel (VoiceOver, compte
  vierge, Intel et notarisation non validés). [Détail par lot](docs/m18/).
- **Recherche** : Nomos vérifié techniquement sur MPS en R16-07b, sans admission ;
  six ancres S6 remises en R16-08b, première tentative SeedVR2 interrompue pour
  pression mémoire globale ; HY-25 préparé, non exécuté après cet arrêt.
  Finition SDXL arrêtée après 4/4 préférences pour SeedVR2 seul
  ([décision](docs/cd/CD-08-finish-decision.md)) ; A05 conclu « preuves insuffisantes »
  ([décision](docs/a05-conservative-decision.md)) ; HY-14 S6 ouvert, aucun résultat
  neural R16-08 complet ni revue humaine.
- **Dépôt** : les dix commits R16-01 depuis `574b2a0` (17 septembre) ont été poussés
  sur `origin/codex/macos-local-workflow`, jusqu’à `cd431dd`. Les 688 empreintes
  de septembre correspondent aux sources historiques committées ;
  tag local `local-mac-2026-09-26`. [Remise et exclusions conservées](docs/r16/R16-01b.md).
- **R16-01a terminé** : 233 chemins classés, généré Vitest exclu, plan de commits
  vérifié ; 688/688 empreintes de septembre identiques. [Inventaire et remise](docs/r16/R16-01a.md).
- **R16-02a terminé** : durée persistée cohérente (`0ca8013`), démarrage et tests
  stabilisés ; gate complet, suite UI et helper verts sur `0f6bdd6`.
  [Remise et preuves](docs/r16/R16-02a.md).
- **R16-03a terminé** : le propriétaire a choisi l’installation SeedVR2 depuis
  l’app avec Python autonome (mode B). [Contrat et remise](docs/r16/R16-03a.md) ;
  l’implémentation et la qualification sont suivies en R16-03b.
- **R16-03b terminé** : dossier exact de licences accepté par le propriétaire,
  Python autonome installé dans les données de l’app, intégrité et `pip check`
  verts. Sélection `managed` via la commande Tauri en release hors dépôt et sonde
  Metal vérifiées, sans poids ; double contrôle de statut corrigé dans `0cd3f30`,
  sans augmenter le délai. [Remise et preuves](docs/r16/R16-03b.md).
  Le parcours Modèles R16-03c est implémenté et testé le 17 octobre ;
  [295 tests frontend et 38 UI verts](docs/r16/R16-03c.md), qualification native R16-05b restante.
  Aucun nouveau paquet livré.
- **R16-04a terminé** : [protocole de baseline](docs/r16/R16-04a.md) fixé avant
  mesures, avec limites de temps/mémoire, échecs inclus et p95 non estimé à n=3.
- **R16-04b/c terminés le 17 octobre** : [campagne et tableau](docs/r16/R16-04c.md)
  avec trois cas Lanczos complets ; arrêt global de pression mémoire avant retour
  SeedVR2 1K, tailles supérieures non exécutées. Aucune nouvelle limite produit.
- **R16-06a à d terminés** : [frontières](docs/r16/R16-06a.md),
  [image/crop](docs/r16/R16-06b.md), [enveloppes](docs/r16/R16-06c.md) et
  [exécution/validation intégrée](docs/r16/R16-06d.md) remises. Corps, constantes
  et IPC conservés ; gate complet, 27 UI, helper et release réels verts sur
  `60450da`. Aucun nouveau paquet utilisateur construit.

- **R16-08a terminé** : [contrats glyphes/deux passes rapprochés](docs/r16/R16-08a.md).
  Ancien n=5 vérifié, panel HY-14 n=11 et sessions HY-25 non retrouvés localement ;
  S6 reste ouvert, son protocole excluant explicitement une clôture produit.
- **Bilan du 28 octobre** : code applicatif de `17e782a` identique à `86b1193` ;
  frontend, Rust et Python ciblé verts, sans gate complet ni build. Refus BigTIFF
  big-endian reproduit ; septembre et octobre déclarent tous deux `0.1.0`.
  [Bilan](docs/BILAN_APP_POUR_CLAUDE_2026-10-28.md).
- **R16-09 adopté le 28 octobre par le propriétaire, option A** : identification
  visible des paquets et refus BigTIFF explicite avant les sessions humaines
  R16-05b/c. [Critères](docs/audits/2026-10-28/PROPOSITION_R16-09.md).
- **R16-09a terminé côté sources le 28 octobre** : app en `0.2.0`, révision, état
  d’arbre et date UTC injectés au build, affichés dans Diagnostic local et exportés
  (diagnostic support v2, v1 toujours lisible). Aucun paquet construit.
  [Remise et contrôles](docs/r16/R16-09a.md).
- **R16-09b terminé côté sources le 28 octobre** : tout BigTIFF big-endian (8 ou
  16 bits) est refusé avant aperçu, file, préflight ou lancement avec le code
  `input.unsupported-tiff-variant`, au lieu de `batch.configuration` ; les trois autres
  variantes restent admises. Aucun paquet construit.
  [Remise et rejeu](docs/r16/R16-09b.md).
- **Candidate du 28 octobre (`8e5836b`, option A)** : gate complet vert (1 272 Python,
  couverture 82,66 %, 297 frontend, 116 Rust), build signé depuis un arbre propre,
  identité `0.2.0 · 8e5836bc6e57 · 2026-10-28 12:54 UTC` concordante entre binaire,
  bundle et reçu. Rejeu R16-05 au niveau du helper conforme. Les gestes dans la fenêtre
  restent à rejouer. Elle remplace `86b1193` pour R16-05b/c.
  [Remise](docs/releases/2026-10-28-candidate/RELEASE.md), [matrice](docs/r16/R16-05-matrice.md).
- **Gestes de la fenêtre sur `8e5836b`** : contrôles préalables faits le 30 octobre
  (signature, empreintes, fixtures, destination vide) ; onze cas en attente du
  propriétaire, [liste à cocher](docs/r16/R16-05-gestes-8e5836b.md). Computer use
  n’était disponible dans aucune session Claude du 28 au 30 octobre.
- **Bilan et roadmap du 31 octobre adoptés le 1er novembre** par le propriétaire :
  livrer `0.2.0` après R16-05b, sans attendre R16-05c ; ne pas modifier le paquet
  pendant l’attente humaine ; lots R17 de maintenance regroupés dans une candidate
  suivante ; R16-07c/d et R16-08b/c/d mis en attente explicite.
  [Bilan et proposition](docs/BILAN_APP_2026-10-31.md).
- **R17-01 terminé le 1er novembre** : `scripts/macos/build-candidate.sh` construit une
  candidate depuis une révision dans un worktree propre ; le contournement Rust
  `1.97.1` est appliqué par les scripts suivis et consigné dans le reçu. Le build à
  blanc de `8e5836b` est vert ; ses 9 écarts sur 523 fichiers sont expliqués, sans
  différence de code. Paquet livré inchangé. [Remise](docs/r17/R17-01.md).
- **R17-03 terminé le 1er novembre** sur la branche locale `codex/r17-03-deps`, non
  fusionnée : Pillow 13.0.0 et typer 0.27.3 passent un gate équivalent à la référence.
  Pillow 13 ne lit toujours pas le BigTIFF big-endian. Constat : le venv qui construit
  le helper a 15 versions différentes de `uv.lock`, et le lock ne peut pas fixer
  NumPy 2.5 à cause de l’extra `ocr`. [Remise](docs/r17/R17-03.md).
- **Piste A choisie le 2 novembre** pour R17-04 : `ocr` déclaré en conflit avec
  `release`. Le lock garde ainsi une résolution sans PaddleX pour le venv de build
  (NumPy 2.5.4, PyYAML 6.0.3). Vérifiée sur la branche (`50342d0`) par des contrôles
  ciblés ; le gate complet relève de R17-04.

## Affectation IA et effort

Les huit priorités proposées par Claude sont conservées. Le découpage initial
attribuait les tâches bornées à Grok ; depuis le 17 octobre, Codex reprend toutes
ces parties IA sur demande du propriétaire. Les modèles et efforts ci-dessous
restent les repères du plan initial, sans lancement d’agent ni changement de
configuration automatique. Ces IA développent l’app ; elles ne remplacent pas
les moteurs d’image. Seuls les lots munis d’une preuve de clôture sont terminés.

| IA | Modèle prévu | Effort et rôle |
| --- | --- | --- |
| Grok | `grok-4.7` | `low` : inventaire, docs, exécution d'un runbook ; `medium` : scripts, UI et tests sur contrat fixé |
| Sol | `gpt-6-sol` | `medium` : correctif ou build borné ; `high` : runtime, intégration et refactor Rust |
| Astra | `gpt-6-astra` | `high` : contrats, protocole et décisions ; `xhigh` réservé au choix du candidat fidèle R16-07a |
| Humain | propriétaire / testeurs | Session macOS réelle, VoiceOver, compréhension et votes aveugles ; pas d'effort IA |

Choix de planification propres au dépôt : conserver les rôles Sol/Astra existants,
sans migration de modèle. Repères : [OpenAI Docs](https://developers.openai.com/api/docs/guides/model-selection)
et [efforts Grok 4.7](https://docs.x.ai/developers/grok-4-7). Consigner le modèle et
l'effort réellement acceptés à chaque remise ; un réglage indisponible se signale.
Grok utilise l'accès existant, sans achat ni activation de dépassement. Un contrat
manquant revient à Astra ; une difficulté runtime sur contrat fixé revient à Sol.
Pas de revue Astra systématique pour les documents, ni de `max`/`ultra` par défaut.

Depuis le 28 octobre, Claude (Claude Code) remet aussi des sous-lots IA sur demande
du propriétaire : R16-09a/b, la candidate `8e5836b` et le bilan du 31 octobre. Pour
les lots R17, la colonne « IA / effort » donne l’effort prévu sans fixer l’agent :
Claude ou Codex, au choix du propriétaire. Les gestes dans la fenêtre demandent un
agent qui contrôle le bureau (Codex en CUA le 17 octobre) ou le propriétaire.

## Prochains lots, dans l'ordre

**Réaffectation du 17 octobre : Codex reprend le travail IA des sous-lots Grok
sur demande explicite du propriétaire.** Les efforts prévus restent des repères ;
modèle et effort effectifs non attestés par l’interface. Les gestes humains restent
réservés au propriétaire.

**R16-02b terminé le 17 octobre : entrée 519,13 → 490,62 kB, 283 tests frontend
et 29 UI verts ; [remise et preuves](docs/r16/R16-02b.md).** R16-03c est également
[terminé côté interface](docs/r16/R16-03c.md). R16-04b et R16-04c sont
[terminés pour la campagne initiale](docs/r16/R16-04c.md) : trois cas Lanczos
complets, SeedVR2 1K interrompu par pression mémoire globale avant son premier
retour, 2K/4K non exécutés après arrêt. La baseline SeedVR2 reste insuffisante ;
aucun plafond produit n’est déduit et aucune relance n’est effectuée.
R16-05a est [terminé](docs/r16/R16-05a.md) : candidate locale signée sur `86b1193`,
helper portable et trois sorties CPU natifs vérifiés. R16-05b/c restent
[partiels](docs/r16/R16-05-matrice.md), en attente des essais humains.
R16-07a est [terminé](docs/r16/R16-07a.md) : Nomos unique déjà existant,
manifestes et corpus séparés figés ; MPS et sondes OCR hors ligne disponibles,
contrôle Real-ESRGAN et revue humaine encore manquants.
R16-07b est [terminé techniquement](docs/r16/R16-07b.md) : trois sessions
auditées et ZIP vérifiés, Nomos MPS fp32 ×4/×2 et refus de dtype ; aucune admission.
R16-07c/d attendent contrôle et revue. R16-08b/c ont avancé jusqu’aux
[gardes figées](docs/r16/R16-08bc-annexe-execution.md) : six ancres CPU complètes,
premier cas SeedVR2 interrompu pour pression globale critique après préflight
normal ; 65 autres cas glyphes et les douze étapes HY-25 non exécutés.
[Constats séparés et manquants](docs/r16/R16-08d.md). Aucune relance automatique.
R16-09 est [adopté le 28 octobre](docs/audits/2026-10-28/PROPOSITION_R16-09.md)
avec l’option A : R16-09a/b sont les sous-lots IA prêts pendant l’attente humaine ;
une nouvelle candidate identifiée rejoue ensuite les cas automatisables de la
[matrice R16-05](docs/r16/R16-05-matrice.md), et les sessions humaines R16-05b/c se
font sur ce paquet. R16-09c reste conditionnel.
R16-09a et R16-09b sont terminés côté sources ([a](docs/r16/R16-09a.md),
[b](docs/r16/R16-09b.md)). La candidate `8e5836b` est
[construite](docs/releases/2026-10-28-candidate/RELEASE.md) et rejouée au niveau du
paquet. **Ordre adopté le 1er novembre** ([bilan](docs/BILAN_APP_2026-10-31.md)) :
gestes de la fenêtre sur `8e5836b` ([liste](docs/r16/R16-05-gestes-8e5836b.md)),
puis cas humains R16-05b, puis livraison `0.2.0` (R17-02). Pendant cette attente,
seuls R17-01 et R17-03 avancent, car ils ne modifient pas le paquet. Prochaine
action IA prête : aucune sans toucher au paquet (R17-01 et R17-03 terminés) ; R17-04
attend R17-02 (piste A choisie pour le lock). Prochaine action humaine : les onze gestes de la liste.
Les trois extractions R16-06 sont terminées ; les autres dépendances restent applicables.
Les suffixes sont les unités de remise.
Une dépendance sans suffixe désigne tous les sous-lots du lot. L'ordre de la table fixe la
priorité, R17 venant après R16 dans l'ordre adopté le 1er novembre. Une attente
humaine ou matérielle permet de prendre le prochain sous-lot prêt, sans lancer
plusieurs agents ou inférences lourdes à la fois, et dans le respect du gel du paquet.
R16-08 ne dépend pas de l'admission d'un moteur R16-07.
Faits techniques, fichiers et commandes par sous-lot : [handoff Codex R16](docs/HANDOFF_CODEX_R16_2026-10-16.md).

Tailles : S = changement borné ; M = plusieurs composants ; L = plusieurs couches ;
XL = matériel ou étude. Ce sont des charges relatives, pas des durées ni des budgets
de tokens. Runtime + UI + qualification SeedVR2 forment un ensemble L, même si les
remises sont plus petites. L'effort de raisonnement est distinct de cette charge.

| ID | Livrable borné | IA / effort | Taille | Critère de sortie | Dépend de |
| --- | --- | --- | --- | --- | --- |
| R16-01a | **Terminé** — inventaire depuis `574b2a0` et plan de commits M18 / CD / HY / docs-preuves / livraison | Grok `low` demandé + revue parent | S | [233 chemins classés, dépendances vérifiées, généré exclu et preuves conservées](docs/r16/R16-01a.md) ; modèle effectif `grok-4.7-build` | — |
| R16-01b | **Terminé** — versionnement par thème et rattachement des preuves | Sol `high` prévu ; tâche Codex | M | [Sources, tests et preuves committés, gate complet vert, 688/688 empreintes identiques et exclusions conservées](docs/r16/R16-01b.md) | R16-01a |
| R16-02a | **Terminé** — durée persistée et contrôles stabilisés | Sol `medium` prévu ; tâche Codex | S | [Gate complet : 1 220 Python, 276 frontend, 108 Rust ; 27 UI et helper verts sur `0f6bdd6`](docs/r16/R16-02a.md) | R16-01 |
| R16-02b | **Terminé** — découpage du bundle frontend principal | Codex — reprise Grok, `medium` prévu | S | [Entrée 490,62 kB, seuil conservé ; 283 tests frontend, 29 UI et React Doctor sans régression](docs/r16/R16-02b.md) | R16-02a |
| R16-03a | **Terminé** — contrat d’installation SeedVR2, mode B choisi par le propriétaire | Astra `high` prévu ; tâche Codex | S | [Runtime isolé, poids, compatibilité, versions/provenance, espace, erreurs et cycle d’installation définis](docs/r16/R16-03a.md) ; implémentation et qualification remises en R16-03b | R16-01 |
| R16-03b | **Terminé** — backend et runtime autonome installés et qualifiés | Sol `high` prévu ; tâche Codex | M | [Accord sur les licences exactes, installation réelle, intégrité, Python/MLX/Metal et sélection Tauri release hors dépôt verts ; gate complet avec 110 Rust, sans poids ni paquet utilisateur](docs/r16/R16-03b.md) | R16-03a |
| R16-03c | **Terminé** — parcours guidé depuis Modèles et guide | Codex — reprise Grok, `medium` prévu | M | [Licences exactes, progression, annulation/reprise, refus, retrait et 38 UI verts ; premier run natif sans terminal restant R16-05b](docs/r16/R16-03c.md) | R16-03b |
| R16-04a | **Terminé** — protocole de baseline Lanczos / SeedVR2 1K–2K–4K | Astra `high` prévu ; tâche Codex | S | [Géométries, identité, répétitions, budgets, mémoire, échecs et règle du p95 préenregistrés ; aucune mesure exécutée](docs/r16/R16-04a.md) | R16-01 |
| R16-04b | **Terminé** — campagne initiale et arrêts conservés | Codex — reprise Grok, `medium` prévu | M | [Trois cas Lanczos complets, SeedVR2 1K censuré par pression globale, tailles supérieures non exécutées ; identités et journaux conservés](docs/r16/R16-04b.md) | R16-04a |
| R16-04c | **Terminé** — tableau et conclusions bornées | Astra `high` prévu ; tâche Codex | S | [p50 descriptifs Lanczos à n=3, p95 non estimé ; baseline SeedVR2 insuffisante et aucun plafond produit justifié](docs/r16/R16-04c.md) | R16-04b |
| R16-05a | **Terminé** — candidate locale qui embarque R16-02/03/06 | Sol `medium` prévu ; tâche Codex | M | [Gate sur `86b1193`, reçus finaux après signature, 1 169 sources + 74 démo, helper portable et matrice native](docs/r16/R16-05a.md) | R16-02, R16-03, R16-04 |
| R16-05b | **Partiel** — qualification native, VoiceOver, clavier et compte macOS vierge | Codex — reprise Grok, `low` prévu + humain | M | [PNG8/RGBA16, réouverture, dialogues et runtime observés ; cas humains et premier SeedVR2 non testés](docs/r16/R16-05b.md) | R16-05a |
| R16-05c | **Partiel** — matériel du test formatif préparé, zéro personne | Codex — reprise Grok, `low` prévu + humain | M | [Consigne et fiche prêtes](docs/r16/R16-05c.md) ; objectif 4 réussites sans aide sur 5 personnes, aucune séance inventée | R16-05b |
| R16-06a | **Terminé** — frontières d’extraction Rust, M18-09 | Astra `high` prévu ; tâche Codex | S | [Image/crop, enveloppes, exécution, contrats publics, tests et risques figés](docs/r16/R16-06a.md) | R16-01 |
| R16-06b | **Terminé** — extraction image/crop | Sol `high` prévu ; tâche Codex | M | [Corps et IPC conservés, 110 Rust et 276 frontend verts sur `7e5bb0f` ; validation intégrée en R16-06d](docs/r16/R16-06b.md) | R16-06a |
| R16-06c | **Terminé** — extraction des enveloppes et records | Sol `high` prévu ; tâche Codex | M | [Corps et IPC conservés, 110 Rust et 276 frontend verts sur `a1ca5d6` ; validation intégrée en R16-06d](docs/r16/R16-06c.md) | R16-06b |
| R16-06d | **Terminé** — extraction de l’exécution et validation intégrée | Sol `high` prévu ; tâche Codex | M | [Corps et IPC conservés, gate complet, 27 UI, helper 8/16 bits et sélection Tauri release/Metal verts sur `60450da` ; aucun paquet utilisateur](docs/r16/R16-06d.md) | R16-06c |
| R16-07a | **Terminé** — candidat unique et protocole par domaine, M18-10 | Astra `xhigh` prévu ; tâche Codex | M | [Nomos existant, manifeste Lab épinglé, corpus/ROI et trois cas techniques figés avant mesures ; licences distinctes et A05 inchangé](docs/r16/R16-07a.md) | R16-04 |
| R16-07b | **Terminé** — adaptateur existant vérifié techniquement | Sol `high` prévu ; tâche Codex | M | [Nomos MPS fp32 ×4/×2, ancre CPU, refus fp16/bf16, trois audits et ZIP verts ; aucune admission](docs/r16/R16-07b.md) | R16-07a |
| R16-08a | **Terminé** — contrats HY-14 S6 et HY-25 rapprochés, M18-11 | Astra `high` prévu ; tâche Codex | S | [Préenregistrements inchangés, données/manquants inventoriés ; deux études distinctes ; fermeture S6 exclue par le contrat actuel](docs/r16/R16-08a.md) | R16-01 |
| R16-09a | **Terminé côté sources** — identification visible et exportée des paquets | Codex, `medium` prévu ; remis par Claude | S | [Version `0.2.0`, révision et date injectées, ligne Application, export support v2 et reçus schéma 2 ; 297 frontend, 113 Rust, 38 UI verts ; reçus exercés à la prochaine candidate](docs/r16/R16-09a.md) | R16-05a |
| R16-09b | **Terminé côté sources** — refus explicite du BigTIFF big-endian avant lancement | Codex, `medium` prévu ; remis par Claude | S | [Signature `MM\0+` refusée en 8 et 16 bits avant aperçu, file, préflight et lancement ; code `input.unsupported-tiff-variant` ; fixtures rejouées ; 116 Rust, 1 272 Python, 39 UI verts](docs/r16/R16-09b.md) | R16-05a |
| R16-09c | **Conditionnel** — prise en charge BigTIFF big-endian | Sol `high` prévu | M | [Sortie identique au TIFF classique ; profondeur, alpha, profil et orientation préservés](docs/audits/2026-10-28/PROPOSITION_R16-09.md#critères-r16-09c--prise-en-charge-si-décidée) | R16-09b, décision du propriétaire |
| R17-01 | **Terminé** — build de candidate reproductible depuis Git | Claude, `medium` prévu | S | [Pilote `build-candidate.sh` suivi, contournement Rust partagé et consigné dans le reçu, refus d’arbre sale ou de lockfiles divergents ; build à blanc de `8e5836b` vert, 514/523 fichiers identiques et 9 écarts expliqués (date, chemins, horodatages, ordre d’archive)](docs/r17/R17-01.md) | — |
| R17-02 | **À faire** — livraison utilisateur `0.2.0` | IA `low` + propriétaire | S | Copie qualifiée installée par le propriétaire ; remise de livraison avec empreintes, limites et différences avec le 26 septembre ; guide à jour ; livraison du 26 septembre archivée et conservée | R16-05b |
| R17-03 | **Terminé** — évaluation des dépendances Python sur la branche `codex/r17-03-deps` | Claude, `medium` prévu | M | [Pillow 13.0.0 et typer 0.27.3 adoptables (gate équivalent à la référence) ; Pillow 13 ne lit pas le BigTIFF big-endian ; 178 avertissements tifffile/NumPy inchangés ; le lock ne décrit pas le venv livré (extra `ocr` → NumPy 2.3.5)](docs/r17/R17-03.md) | — |
| R17-04 | **À faire** — candidate de maintenance `0.2.1` | IA `medium` | M | Branche `codex/r17-03-deps` fusionnée, avec la piste A choisie le 2 novembre ([vérifiée sur la branche](docs/r17/R17-03.md#décision-du-2-novembre--piste-a-vérifiée-sur-la-branche) : `ocr` en conflit avec `release`, NumPy 2.5.4 et PyYAML 6.0.3 hors OCR) ; venv de build recréé depuis le lock et vérifié contre lui par `build-candidate.sh` ; test G25 rendu indépendant d’un build existant, sans skip ; import inutilisé retiré ; `export native16` aligné sur le refus ou contrat documenté ; gate, build, rejeu helper et gestes affectés | R17-02, R17-03 |
| R17-05 | **À faire** — nouvelle extraction de `upscale.rs` (9 318 lignes) | IA `high` | M | Contrat R16-06 : corps, constantes et IPC conservés ; gate complet ; nouvelle frontière et taille documentées | R17-04 |
| R17-06 | **Conditionnel** — baseline SeedVR2 sur un cas 1K en conditions mémoire contrôlées | IA `medium` + propriétaire | S | Préenregistrée comme R16-04a, autres apps fermées ; arrêt et censure conservés ; aucune limite produit sans n suffisant | Premier SeedVR2 natif (R16-05b), décision du propriétaire |

R16-01b compare le commit aux [empreintes des sources du 26 septembre](docs/releases/2026-09-26/source-snapshot.json).
Un commit fait aujourd'hui ne prouve pas à lui seul l'origine du paquet ancien :
si la correspondance ne peut être établie, conserver cette réserve et qualifier
une nouvelle candidate en R16-05a. Les archives, poids, corpus et données privées
restent locaux ; seul leur inventaire partageable entre dans Git.

R16-05 ferme la qualification du périmètre annoncé, avec zéro défaut bloquant ;
un cas obligatoire échoué ou non testé garde le sous-lot partiel. Les corrections
nécessitent un paquet identifié et un rejeu des cas affectés. Option A de R16-09 :
la candidate `8e5836b`, qui embarque R16-09a/b, remplace `86b1193` pour les sessions
humaines R16-05b/c ; ses cas sont rejoués dans la matrice, gestes de la fenêtre encore à faire. Intel reste non
qualifié ; la notarisation reste hors périmètre.

**Gel du paquet pendant la qualification (règle adoptée le 1er novembre).** Tant que
R16-05b n’est pas clos sur `8e5836b`, aucun changement du code livré n’est intégré :
il invaliderait la candidate et imposerait un nouveau build et un nouveau rejeu. Seul
un défaut bloquant constaté peut lever ce gel, avec une correction et une nouvelle
candidate identifiée. R16-05c ne bloque pas R17-02 : l’étude formative se fait sur le
paquet livré.

## En attente explicite — ne pas relancer sans la condition

Sous-lots de recherche mis en attente le 1er novembre. Leurs remises, gardes et
préenregistrements restent valides ; ils ne bloquent pas la maintenance de l’app.
On les réinscrit dans la table active quand leur condition est remplie.

| ID | Livrable borné | IA / effort | Taille | Critère de sortie | Condition de reprise |
| --- | --- | --- | --- | --- | --- |
| R16-07c | **Partiel** — corpus et runbook prêts, campagne qualité en attente | Codex — reprise Grok, `medium` prévu + humain | XL | [Contrôle manquant/licence non résolue, transcriptions et revue absentes ; aucune campagne d’admission lancée](docs/r16/R16-07c.md) | Licence des poids Real-ESRGAN résolue, contrôle disponible et lecteurs réunis (R16-07b déjà remis) |
| R16-07d | **Non clos** — preuves insuffisantes actuellement | Astra `high` prévu ; tâche Codex | S | [Constat provisoire, aucune admission/rejet étayé ni nouveau slot ; décision finale après campagne/revue](docs/r16/R16-07d.md) | R16-07c remis |
| R16-08b | **Partiel** — six ancres S6, zéro seed neurale complète | Codex — reprise Grok, `medium` prévu + humain | XL | [Six audits/ZIP verts ; première seed interrompue pour pression globale critique, 65 cas suivants non exécutés ; S6 ouvert](docs/r16/R16-08b.md) | Conditions mémoire favorables à SeedVR2 et lecteurs réunis (R16-08a déjà remis) |
| R16-08c | **Partiel** — deux passes préparées, aucune étape exécutée | Codex — reprise Grok, `medium` prévu + humain | XL | [Quatre cas à géométrie commune gelés ; douze étapes non exécutées après arrêt HY-14, aucune chaîne ou revue inventée](docs/r16/R16-08c.md) | Conditions mémoire favorables à SeedVR2 et lecteurs réunis (R16-08a déjà remis) |
| R16-08d | **Non clos** — constats séparés remis | Astra `high` prévu ; tâche Codex | S | [Ancres reproductibles, panel neural absent, HY-25 preuves insuffisantes ; études ouvertes et aucune admission produit](docs/r16/R16-08d.md) | R16-08b ou R16-08c remis, pour l'étude concernée |

## Clos ou arrêtés — ne pas relancer

| Plan | Situation |
| --- | --- |
| M18-01 à M18-07 | Livrés côté sources ; M18-02 fermé par la livraison du 26 septembre |
| CD-01 à CD-08 | Exécutés ; finition SDXL arrêtée. CD-09 à CD-14 sans objet tant qu'aucune nouvelle recette créative n'est décidée ([état](docs/cd/EXECUTION.md)) |
| A05 / HY-10 / R13-13 | Preuves insuffisantes ; repris uniquement via R16-07 |
| R13, G00–G28, A00–A09, HY-A | Réconciliés dans M18 ([table de rapprochement](docs/ROADMAP_APP_2026-09-18.md#état-réconcilié-avec-les-anciens-plans)) |

## Backlog Lab, non planifié

Repris des cases ouvertes de M0–M4 ([archive](docs/archive/ROADMAP_M0-M5.md)).
Aucun n'est ordonné tant qu'il n'entre pas dans la table des prochains lots.

- Vérifier les bundles RTX Real-PLKSR sur une autre machine et voter à l'aveugle plein cadre / tuiles.
- Exécuter PiSA-SR sur la RTX 4080 après relevé des chemins, hashes et licences.
- Calibrer les diagnostics de coutures sur de vraies sorties.
- Comparer les sorties CUDA importées et MLX sur un corpus commun, sans fusionner les temps.
- Lecteurs de l'étude documents ×2/×4 (5 à 10) ; campagne degradation-distribution SeedVR2 q8.
- Métriques couleur ICC/Delta-E ; contrôles glyphes/police plus riches ; anti-hallucination masquée.
- Intervalles de confiance pour les études humaines ; best-of-n seulement après validation d'un scoreur.

## Hors périmètre

Cloud, vidéo, éditeur à nœuds, port Linux complet, mélange génératif automatique,
nouveaux moteurs sans préenregistrement. Notarisation et distribution publique :
nécessitent un compte Apple Developer payant, non engagé. Aucune automatisation
GitHub Actions.

## Règles de pilotage

- Mettre à jour la section « État » et la table ci-dessus à chaque lot terminé, avec
  lien vers sa preuve.
- Une remise indique sous-lot, modèle/effort effectifs, révision/diff, fichiers,
  commandes/résultats, preuve, réserves et une seule prochaine action prête.
- Vérification proportionnée : liens et générateur pour les docs ; tests ciblés
  pour les correctifs ; gate complet avant intégration/build ; gestes réels pour
  la qualification native. Une exécution de script ne vaut pas un vote humain.
- `STATUS.md` contient un bloc généré depuis `docs/roadmap-state.yaml` pour les lots
  historiques Terra/Luna : ne pas l'éditer à la main (`python scripts/generate_roadmap_state.py`).
- Un handoff d'agent renvoie vers cette page pour l'ordre ; il ne le redéfinit pas.

## Historique

| Document | Rôle conservé |
| --- | --- |
| [Bilan du 18 septembre](docs/BILAN_APP_2026-09-18.md) | Constats B18, captures du paquet G19 |
| [Roadmap produit M18](docs/ROADMAP_APP_2026-09-18.md) | Contrats et critères d'acceptation M18-01 à M18-11 |
| [Handoff guidé M18](docs/HANDOFF_GROK_M18_2026-09-18.md) | Procédures techniques M18 |
| [Roadmap détails créatifs](docs/ROADMAP_CREATIVE_DETAIL_2026-09-25.md) | Protocole et lots CD-01 à CD-14 |
| [Roadmap hybride cils / texte](docs/ROADMAP_HYBRID_DETAIL_2026-09-15.md) | Lots HY, dont HY-14 et HY-25 |
| [Plan R13](docs/audits/2026-09-13/PLAN_GROK.md) | Bugs reproduits et critères du 13 septembre |
| [Roadmap Astra / Grok](docs/ROADMAP_ASTRA_GROK_2026-09-08.md) | Lots A00–A09 et G00–G28 |
| [Roadmap Terra / Luna](docs/ROADMAP_TERRA_LUNA.md) | Contrat normatif lu par le générateur de `STATUS.md` |
| [Roadmap IA / effort macOS–Linux](docs/ROADMAP_AI_EFFORT_MACOS_LINUX.md) | Séquence post-U6 |
| [Plan H2 2026](docs/ROADMAP_EXECUTION_2026H2.md) | Paquets R1–R18 et runbooks |
| [Goal Luna / Sol](docs/NEXT_GOAL_LUNA_SOL.md) | Séquence Windows/RTX |
| [Checklists M0–M5](docs/archive/ROADMAP_M0-M5.md) | Acquis et cases ouvertes du cœur et du Lab |
| [État de l'art au 9 août](docs/STATE_OF_THE_ART_2026.md) | Justification du portefeuille de moteurs |
