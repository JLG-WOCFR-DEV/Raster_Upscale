# Guide utilisateur — Raster Upscale (Mac)

Ce guide décrit le parcours **déjà construit** dans l’app macOS. Il n’ajoute pas de moteur
et ne promet ni qualification VoiceOver, ni notarisation, ni machine neuve.

La référence CLI générée (`docs/CLI_REFERENCE.md`) n’est pas ce guide : elle sert au
laboratoire et au développement.

## Quatre objets distincts

| Objet | Où | Ce que ce n’est pas |
| --- | --- | --- |
| **Résultat** | Fichier écrit dans le dossier de destination que tu as choisi (`affiche-upscaled-2x.png`, etc.) | Ni la preuve, ni un poids de modèle |
| **Preuve** | Dossier `.raster-upscale-evidence` **à côté** de cette destination (journaux, hashes, batch) | Pas un cache d’écran ; ne pas le vider pour « réparer » |
| **Aperçu** | Copie écran 8 bits, parfois réduite, dans le cache de l’app | Pas le master 16 bits, pas une mesure de fidélité |
| **Poids** | Fichiers de modèle dans le cache géré, via l’écran **Modèles** | Jamais dans un livrable ni dans `.raster-upscale-evidence` |

Oublier un raccourci (dernière file, dernier résultat, comparaison) n’efface aucun de ces
quatre objets, sauf les pointeurs locaux de l’app.

## Premier résultat sans terminal

1. Ouvre l’app **Raster Upscale** (le paquet, pas le dossier de développement).
2. Au premier lancement, un guide en trois repères s’affiche. Tu peux le passer ; l’icône
   d’aide le rouvre.
3. Reste en mode **Simple**. Dépose une image (PNG, JPEG, WebP, TIFF ou BMP), ou **Ajouter**.
4. Choisis un profil, 2× ou 4×, un format et un **dossier de destination**.
5. Lance. L’original n’est pas remplacé. Si le nom existe déjà, un suffixe numérique est ajouté.
6. Compare avant / après (glisser, ou **Espace** puis glisser). **Échap** annule le geste.
7. **Finder** révèle le fichier livré. La preuve est dans `.raster-upscale-evidence` du
   même dossier de destination.

Aucun service cloud n’est utilisé pour traiter l’image. Le mode **Lab** ajoute le diagnostic
runtime et le choix exact du moteur ; ce n’est pas requis pour un premier Lanczos.

Pour savoir quelle app tu utilises : **Lab** → **Diagnostic local** → ligne **Application**.
Elle affiche version, révision et date de build UTC, plus « arbre modifié » pour un build
fait hors d’un commit propre. L’export de diagnostic expurgé contient les mêmes valeurs.
Les paquets antérieurs à la version `0.2.0` n’ont pas cette ligne : identifie-les par leur
chemin et leur empreinte.

## File d’attente

Écran **File d’attente** : plusieurs images, ou **Dossier** (coche **Sous-dossiers** seulement
si tu veux descendre dans l’arborescence). Liens symboliques refusés. Au-delà de **200**
images, le surplus est rejeté et les fichiers valides restent préparés.

- **Monter / Descendre** change l’ordre d’exécution. Filtrer ou trier l’affichage ne le change
  pas.
- Un item peut recevoir un facteur, un format ou une accentuation **différents du lot**. Le
  moteur reste celui du lot : pas de moteur par image dans le parcours normal.
- PNG et JPEG (et WebP / TIFF) peuvent coexister dans le même lot. Le nom prévu utilise le
  facteur **du lot** (`-upscaled-2x` / `-upscaled-4x`), même si un item est en ×4.
- **Pause** termine l’image active puis enregistre. **Arrêter** interrompt. **Réessayer**
  vise un item échoué. **Nouvelle file** ne supprime pas les livrables déjà écrits.

## Profils et risques

| Profil | Moteur | Risque utile |
| --- | --- | --- |
| Fidèle | Lanczos déterministe | Peut lisser ; n’invente pas de texture |
| Netteté douce | Lanczos, accentuation mesurée | Peut durcir le grain ; toujours sans génération |
| Texte / illustration | Lanczos, domaine illustration/écran | Peut lisser les glyphes ; **pas** une restauration OCR |
| Créatif IA | SeedVR2 MLX, **expérimental** | Peut inventer textures, texte, visages ou structures. Réservé aux photos, refusé sur un document |

Le moteur réellement exécuté est enregistré dans la preuve. Il n’y a pas de repli silencieux
vers un autre moteur. **Créatif IA** n’est proposé que si SeedVR2 est réellement disponible
sur ce Mac, et seulement hors document. L’invention est annoncée **avant** le lancement.

## Cils, texture, texte : que lancer

Page courte, gestes déjà présents. Aucune comparaison avec un logiciel commercial.

| Ce que tu inspectes | Rester Lanczos | Tester puis comparer |
| --- | --- | --- |
| Cils, cheveux, texture d’une **photo** | Fidèle ou Netteté douce si l’invention est inacceptable | **Tester une zone** (Fidèle / Netteté douce / Créatif IA). Si tu lances **Créatif IA**, **Comparer** Fidèle (intermédiaire) et Créatif IA. **Lire le master 1:1** sur la zone, sans la copie 3 072 px. **Retenir cette zone** reprend le même cadre. |
| Document **encore lisible** (UI, scan propre, ×2) | **Fidèle** ou **Texte / illustration** | Ne pas lancer Créatif IA : le profil document le refuse. Texte n’est pas une restauration OCR. |
| Document **illisible** (scan ruin, ×4 dur) | **Fidèle** ou **Texte / illustration** | Créatif IA reste refusé sur un document. Si tu as lancé Créatif IA sur une **photo** qui contient du texte, **relis les lettres toi-même** : le moteur peut en changer une. |
| Archive, identité, preuve | **Fidèle** | Pas de Créatif IA. |

Après **Créatif IA**, le résumé « 2 passes · intermédiaire fidèle conservé » veut dire que
Lanczos à la taille cible est déjà là. **Afficher l’intermédiaire fidèle** l’ouvre dans le
Finder. « Fichier vérifié » est une empreinte locale, pas une fidélité certifiée.

Créatif IA reste **refusé** sur le domaine document. Il n’existe pas de collage automatique
« plus de détail sur les cils ».

En **Lab**, **Lecture haute fréquence** relit clipping, redégradation et artefacts portrait
déjà écrits dans `postprocess.json` / métriques ROI. Cadres optionnels sur la comparaison,
sans fausse couleur. Ce n’est **pas** un masque de mixage, ni un conseil de moteur, ni une
action.

## Formats et 16 bits

Livraison : PNG, JPEG, WebP, TIFF. JPEG et WebP : qualité 95. JPEG refuse une source avec
canal alpha (choisis PNG, WebP ou TIFF pour cette image).

Le chemin **native16** (TIFF/PNG 16 bits) est admis pour un Lanczos **mono-image** admissible.
L’aperçu et la sonde restent 8 bits : ce n’est pas une preuve HDR ni une mesure native16.
Une file multi-image native16 et les workers neuronaux uint16 ne sont pas qualifiés.
SeedVR2 refuse les sources 16 bits.

## Reprendre après une erreur

- **File d’attente :** Pause / Reprendre relit le journal. Réessayer un échec. Rien n’est
  relancé tout seul au démarrage.
- **Dernière file introuvable :** notice Relocaliser / Réessayer / Oublier. L’annulation du
  sélecteur de dossier **conserve** la notice. Oublier n’enlève que le raccourci.
- **Dernier résultat mono-image :** même règle sur le pointeur privé ; l’oubli ne supprime
  ni le livrable ni `.raster-upscale-evidence`.
- **Bibliothèque / Historique :** la relecture vérifie les empreintes avant d’ouvrir. Aucun
  traitement ne part du clic.

Ne supprime pas `.raster-upscale-evidence` pour « réparer » un incident. Sans ce dossier, la
relecture et la comparaison durables échouent. Relocalise le dossier déplacé, ou oublie
uniquement le raccourci.

## Déplacer ses preuves

Les journaux enregistrent des chemins locaux. Si tu déplaces la destination :

1. Déplace **ensemble** les livrables et `.raster-upscale-evidence`.
2. Dans l’app : **Relocaliser…** (file) ou relocaliser les preuves de comparaison.
3. Vérifie que la relecture réussit **avant** d’oublier l’ancien raccourci.

Un livrable PNG/JPEG manquant à l’inspect peut encore afficher l’item (formats mixtes
conservés) avec une invitation à relocaliser. Un fichier **altéré** (hash, format ou
dimensions qui ne concordent plus) est refusé : ce n’est pas un simple déplacement.

## Libérer un cache

Les aperçus de comparaison vivent dans le cache de l’app, **hors** preuves :

`~/Library/Caches/dev.wocfr.raster-upscale-evidence/comparison-previews-v1`

Chaque copie est limitée à 96 Mo. L’ensemble conserve au plus 64 fichiers et 512 Mo, en
évinçant les copies inactives les plus anciennes. Fermer les comparaisons inutiles suffit
en pratique. Ne vide pas `.raster-upscale-evidence`. Ne confonds pas ce cache avec le cache
des **poids** (écran Modèles).

Quand l’aperçu est réduit à 3 072 px, **1:1** lit un pixel d’aperçu, pas un pixel du
fichier. **Lire le master 1:1** extrait alors la zone visible (ou la zone nommée) dans le
fichier, au plus 1 024 px de côté, cache `master-crops-v1` borné à 32 fichiers / 128 Mo.
L’écran reste 8 bits ; le TIFF 16 bits n’est pas modifié. Les différences RVB restent un
outil visuel, pas un score.

## Installer ou supprimer un modèle

Écran **Modèles** : inventaire local, licence et hash visibles. Rien ne s’installe sans
action explicite.

1. **Télécharger et vérifier** (réseau ouvert seulement ici) : accepter la licence exacte ;
   SHA-256 contrôlé. **Interrompre** conserve la partie valide ; **Reprendre** continue.
2. Ou choisir un fichier `.safetensors` déjà présent sur ce Mac, même acceptation et
   mêmes contrôles.
3. **Retirer les assets locaux…** demande une confirmation distincte. Sources, résultats et
   preuves ne sont pas touchés. L’action n’est pas annulable.

Pour **SeedVR2**, le parcours R16 dans les sources distingue l’hôte, le runtime et
les poids. Il sera à qualifier dans la prochaine candidate ; le paquet livré le
26 septembre n’est pas remplacé par cette documentation.

1. Sélectionner **SeedVR2 3B** dans **Modèles**. La préparation du runtime demande
   macOS 14 ou plus récent sur Apple Silicon natif ; Intel et Rosetta sont refusés.
2. **Préparer ou reprendre les archives** télécharge et vérifie les fichiers, sans
   accepter de licence ni exécuter le nouveau Python. La taille annoncée est un
   majorant avant reprise ; la progression indique le fichier ou l’étape courante.
3. Lire **toutes les notices du runtime**, puis cocher l’acceptation et choisir
   **Installer le runtime accepté**. Une modification du dossier des licences
   annule l’acceptation précédente. Les poids gardent leurs propres actions et licence.
4. Après une annulation ou une réponse perdue, **Relire l’état du runtime**. Une
   tentative interrompue peut laisser une installation précédente utilisable.
   Les archives partielles se reprennent après contrôle. L’activation attend la
   réponse finale et le statut vérifié, même si une étape annonce 100 %.
5. **Retirer le runtime géré…** exige sa propre confirmation ; retirer aussi les
   archives est une option distincte. Les poids, résultats et interpréteurs externes
   sont conservés. Le retrait est refusé pendant une inférence.

Lanczos n’a pas besoin de poids. SeedVR2 reste expérimental, dans un runtime séparé.
Installer ce runtime ne suffit pas à activer Créatif IA : la sonde Metal et les
poids vérifiés restent nécessaires. Aucune image n’est traitée par l’installation.

## FAQ liée aux erreurs réelles

**« JPEG refuse une source avec canal alpha. »** Choisis PNG, WebP ou TIFF pour cette image,
ou retire-la. Les autres images restent préparées. Le lancement est bloqué tant que le
conflit existe.

**Deux images produiraient le même nom.** Renomme une source ou change le format d’une des
deux. Le lancement attend la correction.

**« File introuvable à l’emplacement précédent » / lecture refusée / journal illisible /
preuve altérée.** Relocaliser, réessayer, ou oublier le raccourci. Pas de lancement
automatique.

**« BigTIFF big-endian (ordre des octets Motorola) non pris en charge ».** Cette variante
de TIFF n’est pas lisible par le cœur de traitement : l’image est refusée avant l’aperçu,
sans rien créer. Réenregistre-la en TIFF classique ou en BigTIFF little-endian (option
d’ordre des octets « Intel » ou « IBM PC » dans la plupart des logiciels). Dans une file,
seule cette image est écartée ; les autres restent préparées.

**L’aperçu ne ressemble pas à un TIFF 16 bits.** Normal : l’écran montre 8 bits. Le master
reste dans le livrable PNG/TIFF 16 bits lorsque ce chemin est admis.

**La case moteur par image est inactive.** Volontaire. Le lot entier utilise le moteur choisi.

**Créatif IA invente du texte ou un visage.** C’est le risque annoncé avant lancement. La
preuve enregistre le moteur utilisé. Ce n’est pas un classement « meilleur que Lanczos ».
Un document lisible reste en Fidèle ou Texte / illustration.

Après un **Créatif IA**, le résumé indique « 2 passes · intermédiaire fidèle conservé ».
Compare Fidèle (intermédiaire) et Créatif IA sans relancer Lanczos. Le Finder peut ouvrir
l’intermédiaire et le livrable. « Fichier vérifié » confirme l’empreinte locale du fichier,
pas une fidélité ni une qualité certifiée. Le mode Lab montre aussi `recipe_hash`,
`invention_allowed` et les SHA-256.

**Le traitement ne démarre pas au clic depuis l’Historique.** Volontaire : d’abord
vérification des preuves. Une preuve ancienne ou incompatible affiche sa raison.

## Limites actuelles

- File native16 et workers neuronaux uint16 : non qualifiés.
- VoiceOver sur le paquet natif, notarisation commerciale, Linux : hors de ce guide.
- Pas de claim « meilleur que Topaz ».
- Une signature ad hoc du build local n’est pas une notarisation.

## Installer ou retirer l’app

Le paquet local et la carte des dossiers (résultat, preuve, cache, chrome) sont
dans [G25 — installation / désinstallation](G25_INSTALL_UNINSTALL_2026-09-11.md).
Retirer l’app ne doit pas supprimer tes photos ni `.raster-upscale-evidence`.
Pas de notarisation ni de publication dans ce guide.
