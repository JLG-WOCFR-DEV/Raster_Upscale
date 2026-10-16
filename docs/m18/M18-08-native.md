# Suite M18-08 — gestes natifs 8 bits et TIFF16

> Archivage R16 du 16 octobre : les neuf captures plein écran sous `logs/native/`
> restent conservées localement, hors Git, car elles montrent d'autres projets
> en arrière-plan. Leurs chemins et SHA-256 sont dans l'[inventaire R16](../r16/R16-01a-inventory.json).
> Les observations et résultats historiques ci-dessous restent inchangés.

Paquet : frontend `e8a87d908c0fb023a297b260d80758788834f44514054bf2329c5766523f3052`

## 8 bits

Cas et paquet (hash final) : `e8a87d90…`
Source synthétique et hash avant : `~/Desktop/m18-02-qa/m18-8bit-160x120.png` `d91844cc…`
Actions réellement faites : open `.app` ; clic AX « Déposer ou choisir une image à agrandir » ; Go to Folder ; dest `~/Desktop/m18-08-qa/out-8bit` ; clic « Créer la version 2× »
Résultat attendu : 320×240 PNG, original inchangé
Résultat observé : conforme
Fichier produit : `m18-8bit-160x120-upscaled-2x.png` 320×240 PNG SHA `cd35071222420e00fbc3a0baf15a15873a5b5c9524526eb4090b32dccbc5cac7`
Source inchangée : oui
Statut : passé
Preuves : `docs/m18/logs/native/07-result-8bit.png` ; preuve `.raster-upscale-evidence` à côté

## 16 bits

Cas : TIFF16 160×120 via la même candidate
Source : `m18-16bit-160x120.tif` `7f04288f…`
Actions : Retirer l’image ; choisir le TIFF ; dest `out-16bit` ; Créer 2× (format PNG)
Résultat observé : PNG16 uint16 (240, 320, 4) SHA `6c36c0e75d71411b864a0a77a87fc1adb7394acd938721961e16142f30286077`
Source inchangée : oui
Statut : passé
Quit menu, plus de processus, relance : bandeau « Dernier résultat vérifié » sur `m18-16bit-160x120-upscaled-2x.png`

## Audition 2 Lanczos

Actions : image 8 bits chargée ; **Tester une zone** ; **Lancer 2 traitements locaux** ; **Révéler les noms**
Observé : « 2 traitements comparables » · zone 64×64 → 128×128 · crop privé `d91844cc…` · **Résultat Fidèle** et **Résultat Netteté douce**
Statut : passé (natif)

## Crop master 1:1

Source : `m18-crop-1600x1200.png` SHA `947e1e70…` (damier, 2× = 3200 > 3072)
Actions : deux versions dans `out-crop` ; **Comparer les 2 versions** ; **Lire le master 1:1**
Observé : le bouton passe à **Revenir à l’aperçu** (crop prêt)
Livrables : `m18-crop-1600x1200-upscaled-2x.png` et `*-2.png`
Statut : passé (natif)

## File mixte PNG+JPEG

Sources : `queue-in/m18-8bit-160x120.png` `d91844cc…` + `m18-queue-160x120.jpg` `cf94c45f…`
Actions : File d’attente ; 2 images ; dest `out-queue` ; **Lancer 2 images**
Observé : « 2 images terminées » · 320×240 · SHA `cd350712…` et `7173b8e4…` · sources inchangées
Statut : passé (natif) ; pause et retry non exercés

## Pause puis reprise

Sources : 4 copies de `m18-crop-1600x1200.png` dans `queue-pause-in/`
Actions : Nouvelle file ; 4 images ; dest `out-pause` ; **Lancer 4 images** ; **Pause** (~0,7 s) ; « En pause · 4 images à reprendre » ; **Reprendre 4 images**
Observé : 4 PNG `pause-N-upscaled-2x.png` (105314 o chacun) ; « 4 images terminées »
Statut : passé (natif). Retry d’un item en échec non exercé.

## Thème et fenêtre

Actions : **Utiliser le thème sombre** (bouton devient « thème clair ») ; retour clair ; `size` 1024×768 puis 1280×800
Observé : round-trip thème ; tailles exactes
Statut : passé (natif)

## Retry après échec isolé

Sources : `ok.png` valide + `broken.png` (`not a png`)
Actions : Lancer 2 images → barre `batch.configuration : cannot identify image file '.../broken.png'` ; dest vide. Remplacement de `broken.png` par le PNG 8 bits valide ; **Lancer 2 images** à nouveau.
Observé : `ok-upscaled-2x.png` et `broken-upscaled-2x.png` (794 o) dans `out-retry/`
Statut : passé (natif)

## Zoom 200 %

Actions : **Rouvrir la comparaison** ; palier **200 %**
Observé : `200 %=1` ; 25/50/400 = 0. 1:1 également cliquable. Champ 150 % non confirmé.
Statut : passé (natif) pour le palier 200 %

## VoiceOver

`VoiceOver activate` n’est pas revenu (permission macOS). Processus VO ensuite forcé `quit`. Aucune lecture d’interface validée.
Statut : non validé

Réserves : compte neuf, Intel, notarisation ; zoom 150 % saisi ; overlay TCC Ghostty.
