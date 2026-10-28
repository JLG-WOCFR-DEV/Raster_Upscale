# Proposition R16-09 — identification des paquets et BigTIFF big-endian

Proposition du 28 octobre 2026, **adoptée le même jour par le propriétaire avec
l'option A** et inscrite dans [ROADMAP.md](../../../ROADMAP.md), qui seule fixe l'ordre.
Elle rattache deux constats du
[bilan du 28 octobre](../../BILAN_APP_POUR_CLAUDE_2026-10-28.md) à un lot nommé, sans
réordonner R16-01 à R16-08. Rédaction Claude, sans modification de code.

## Pourquoi un lot R16-09 en fin de table

- R16-05 qualifie la candidate `86b1193` ; ses cas humains attendent le propriétaire.
  La règle existante permet de prendre le prochain sous-lot prêt pendant une attente
  humaine. R16-09 s'ajoute donc **après R16-08**, sans changer le rang de ces lots.
- Ni l'un ni l'autre constat n'est un défaut bloquant au sens de R16-05 : la
  [matrice](../../r16/R16-05-matrice.md) classe déjà le BigTIFF big-endian en
  « Refus conservé », sans quantification silencieuse. R16-09 ne rouvre pas R16-05a.
- Les deux constats relèvent de la maintenance de l'app, que R16-07/08 ne bloquent pas.

## Constats rattachés

**Identification.** L'app (`tauri.conf.json`, `Cargo.toml`, `package.json`) déclare
`0.1.0` dans la livraison de septembre comme dans la candidate d'octobre. L'export
diagnostic ne porte que `app_version`, issu de `CARGO_PKG_VERSION`
([upscale.rs](../../../app/src-tauri/src/upscale.rs), schéma
[support/schema.py](../../../src/raster_upscale/support/schema.py), `extra="forbid"`).
Rien de visible ne distingue les deux paquets ; seuls chemin et SHA-256 le permettent.

**BigTIFF big-endian (B28-01).** Le lecteur d'en-tête Rust
([image_header.rs](../../../app/src-tauri/src/image_header.rs)) et ImageIO acceptent le
fichier pour l'aperçu, puis `inspect_image` (Pillow) le refuse dans le préflight. Le refus
arrive au lancement sous le code générique `batch.configuration`, qui regroupe aussi les
destinations non inscriptibles. La limite était connue du test
`test_big_endian_bigtiff_cannot_silently_enter_eight_bit_execution`, mais absente du
[contrat de précision](../../precision-contract.md) et du guide. Pillow échoue aussi pour
l'en-tête, donc la variante **8 bits** BigTIFF big-endian est probablement refusée de la
même manière : à établir par fixture avant toute décision.

## Sous-lots proposés

| ID | Livrable borné | IA / effort | Taille | Critère de sortie | Dépend de |
| --- | --- | --- | --- | --- | --- |
| R16-09a | Identification visible et exportée de chaque paquet | Codex, `medium` | S | Voir critères R16-09a | R16-05a |
| R16-09b | Refus explicite et cohérent du BigTIFF big-endian | Codex, `medium` | S | Voir critères R16-09b | R16-05a |
| R16-09c | **Conditionnel** : prise en charge BigTIFF big-endian | Sol `high` prévu | M | Voir critères R16-09c | R16-09b et décision du propriétaire |

R16-09a et R16-09b sont indépendants et peuvent être remis séparément. R16-09c n'est
ouvert que si le propriétaire signale un besoin réel (fichiers produits par ses outils) ;
sinon le refus explicite de R16-09b reste le contrat.

### Critères R16-09a — identification

1. Chaque build porte trois champs : version de l'app, révision source courte et date de
   build UTC, plus un marqueur explicite si l'arbre de build n'était pas propre. La
   révision est injectée au build (par exemple via `build.rs`), jamais saisie à la main.
2. La politique de version est fixée dans la remise : deux paquets issus de révisions
   différentes n'affichent jamais le même identifiant visible. La version reste
   compatible avec le bundle macOS ; le choix exact (incrément ou suffixe) est consigné.
3. L'identifiant est visible sans terminal dans l'app (« À propos » ou Réglages, au
   choix du lot), lisible au clavier et par VoiceOver.
4. L'export diagnostic ajoute révision et date de build. Le schéma strict est étendu de
   façon versionnée ; un export ancien sans ces champs reste lisible et affiché
   « non enregistré », jamais deviné.
5. Les reçus de livraison (`RELEASE.md`, contrôles de candidate) consignent le même
   identifiant que l'app ; un test vérifie la concordance entre la valeur Rust,
   l'interface et l'export.
6. Contrôles : `npm --prefix app run check`, `cargo test`, Python ciblé sur le schéma
   support. Aucun seuil relevé, aucun skip ajouté.

### Critères R16-09b — refus explicite

1. Un TIFF que la chaîne de traitement ne sait pas inspecter est refusé **avant**
   lancement, avec le même critère pour l'aperçu, l'ajout à la file et le préflight :
   l'aperçu ne laisse plus croire qu'un traitement est possible.
2. Le refus porte un code dédié (distinct de `batch.configuration`) et un message en
   français qui nomme la variante (« BigTIFF, ordre des octets big-endian ») et une
   action possible (réenregistrer en TIFF classique ou en little-endian).
3. Aucune source modifiée, aucun dossier de run créé, aucune conversion 8 bits ; le test
   existant reste vert et un test couvre le nouveau code d'erreur de bout en bout
   (Python, contrat Rust, affichage).
4. Les quatre fixtures de la [reproduction](bigtiff-reproduction.json) sont rejouées :
   les trois variantes admises restent admises, aux mêmes empreintes. La variante 8 bits
   BigTIFF big-endian est ajoutée et son comportement consigné.
5. Le [contrat de précision](../../precision-contract.md) et le
   [guide](../../GUIDE_UTILISATEUR.md) annoncent la limite.

### Critères R16-09c — prise en charge (si décidée)

1. L'inspection lit dimensions, profondeur, canaux, profil ICC et orientation par un
   chemin TIFF explicite quand Pillow échoue, sans repli silencieux sur d'autres formats.
2. Pour des pixels identiques, la sortie d'un BigTIFF big-endian est identique octet par
   octet à celle du TIFF classique little-endian, en RGB16 et RGBA16, alpha partiel,
   profil Display P3 et orientation non triviale.
3. Les bornes native16 restent 16 777 216 pixels et 256 Mio par fichier ; les entrées
   16 bits restent hors contrat pour les moteurs IA et les files multi-images.
4. Le cas 8 bits est soit pris en charge avec la même exigence, soit refusé par le code
   de R16-09b ; jamais décodé de façon partielle.
5. Gate complet avant intégration.

## Paquet et qualification

Toute correction exige un paquet identifié et le rejeu des cas affectés (règle R16-05).
L'ordre des lots n'est pas modifié, mais un choix revient au propriétaire avant les
sessions humaines de R16-05b :

- **A — recommandé.** Intégrer R16-09a/b, construire une nouvelle candidate, puis
  rejouer sur elle les cas automatisables déjà passés de la
  [matrice](../../r16/R16-05-matrice.md). Les sessions VoiceOver, compte vierge et
  étude formative se font ensuite sur un paquet identifiable dans l'app, avec le refus
  BigTIFF lisible. Coût : un build signé et un rejeu, sans geste humain perdu.
- **B.** Garder `86b1193` pour les sessions humaines et livrer R16-09 dans la
  candidate suivante. Coût : les cas d'identification et de refus BigTIFF devront être
  requalifiés plus tard, et l'identification reste fondée sur chemin et empreinte
  pendant les séances.

Le build natif du 17 octobre avait nécessité `RUSTFLAGS='-C strip=none'` : la remise de
la candidate doit le reconsigner s'il reste nécessaire.

## Décision

Le 28 octobre, le propriétaire adopte R16-09 avec l'**option A**. Les trois lignes sont
inscrites à la fin de la table de [ROADMAP.md](../../../ROADMAP.md), sans changer le rang
de R16-01 à R16-08. R16-09a et R16-09b sont terminés côté sources le même jour
([a](../../r16/R16-09a.md), [b](../../r16/R16-09b.md)) ; prochaine action : nouvelle
candidate identifiée et rejeu de la matrice R16-05.
