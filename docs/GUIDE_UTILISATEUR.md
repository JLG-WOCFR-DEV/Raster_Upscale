# Guide utilisateur — Raster Upscale (Mac)

Ce guide décrit le parcours **déjà construit** dans l’app macOS. Il n’ajoute pas de moteur
et ne promet pas une qualification VoiceOver, notarisation ou machine neuve.

## Premier résultat sans terminal

1. Ouvre l’app Raster Upscale (pas le dossier de développement).
2. Dépose une image locale, ou utilise **Ajouter**. Pour un dossier : **Dossier**, et coche
   **Sous-dossiers** seulement si tu veux descendre dans l’arborescence. Les collisions, liens
   symboliques et la limite de 200 restent visibles ; le tri affiché ne change pas l’ordre
   d’exécution.
3. Choisis un profil, 2× ou 4×, un format et un dossier de destination.
4. Lance le traitement. L’original n’est pas écrasé.
5. Compare le résultat, puis retrouve le fichier à côté du dossier choisi.

Le mode **Simple** suffit pour ce parcours. Le mode **Lab** ajoute le diagnostic runtime et
le choix exact du moteur. Aucun service cloud n’est utilisé.

## Profils et risques

| Profil | Moteur | Risque utile à connaître |
| --- | --- | --- |
| Fidèle / Texte | Lanczos déterministe | Peut lisser ; n’invente pas de texture |
| Photo | SeedVR2 MLX, **expérimental** | Peut inventer textures, texte, visages ou structures |

Le moteur réellement exécuté est enregistré dans la preuve. Il n’y a pas de repli silencieux
vers un autre moteur. Un moteur **par image** n’est pas encore disponible dans la file : le
lot entier utilise le moteur choisi.

## Formats et 16 bits

Formats de livraison : PNG, JPEG, WebP, TIFF.

Le chemin **native16** (TIFF/PNG 16 bits) est admis pour un Lanczos **mono-image** qualifié.
L’aperçu à l’écran reste 8 bits. Une file multi-image native16 et les workers neuronaux
uint16 ne sont pas qualifiés. SeedVR2 refuse les sources 16 bits.

## Reprendre après une erreur

- **File d’attente :** Pause termine l’image active ; Reprendre relit le journal. Réessayer
  vise un item échoué. Une nouvelle file n’efface pas les livrables déjà écrits.
- **Dernière file introuvable :** l’app propose Relocaliser, Réessayer ou Oublier. Oublier
  n’enlève que le raccourci, pas les fichiers.
- **Dernier résultat mono-image :** même règle ; l’oubli du pointeur ne supprime pas le
  livrable ni `.raster-upscale-evidence`.

Ne supprime pas `.raster-upscale-evidence` pour « réparer » un incident. Ce dossier contient
les preuves. Sans lui, la relecture et la comparaison durables échouent.

## Déplacer ses preuves

Les journaux pointent vers des chemins locaux. Si tu déplaces le dossier de destination :

1. Déplace **ensemble** les livrables et `.raster-upscale-evidence`.
2. Relocalise la file ou la comparaison depuis l’app.
3. Vérifie que la relecture réussit avant d’oublier l’ancien raccourci.

## Libérer un cache

Les aperçus de comparaison volumineux utilisent un cache PNG éphémère, distinct des
preuves. Il ne remplace pas le livrable. Pour libérer de l’espace : fermer les comparaisons
inutiles et laisser l’app évincer les anciennes copies ; ne pas vider le dossier de preuve.

## Installer ou supprimer un modèle

L’écran **Modèles** inventorie les actifs locaux, affiche la licence et le hash, et n’installe
rien sans action explicite. Le téléchargement, s’il est proposé, exige l’acceptation de la
licence et vérifie SHA-256. La suppression est confirmée et ne lance aucun traitement.

## FAQ liée aux erreurs réelles

**La file affiche un succès Python puis une erreur desktop.** Une livraison JPEG dans un lot
PNG peut être refusée à la relecture actuelle. Le fichier créé n’est pas détruit. Attendre le
contrat de lecture (lot A02/G05) avant de s’appuyer sur ce mélange.

**Un overlay ×4 n’apparaît pas dans le dry-run.** Le plan d’enveloppe peut rester au facteur
global. Les dimensions réellement livrées se voient après exécution ou dans le comparateur
d’item.

**Un réglage vise une autre image avec `ß.png` / `t.png`.** Identifiants JavaScript et Python
divergent encore. Éviter ces paires de noms jusqu’au contrat d’identité.

**« Dernière file indisponible ».** Dossier déplacé, permission, JSON illisible ou preuve
altérée. Relocaliser / réessayer / oublier le raccourci.

**Le gate local n’est pas vert.** Deux tests Rust restent ouverts (budget de démarrage et
refus SeedVR2/native16). Ce n’est pas une preuve qu’un moteur 16 bits a été exécuté.

## Limites actuelles

- Capacité annoncée 200 images : le transport IPC actuel casse avant 200 overlays complets.
- L’ordre visuel Monter/Descendre n’est pas encore l’ordre d’exécution.
- Pas de claim « meilleur que Topaz ».
- Linux, notarisation commerciale et VoiceOver natif restent hors de ce guide.
