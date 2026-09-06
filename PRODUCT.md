# Raster Upscale — contexte produit existant

Ce document reprend les décisions déjà consignées dans `.ui-craft/brief.md` et la
roadmap. Il ne définit ni nouvelle identité ni promesse de qualité ou de performance.

## Usage

Un utilisateur Mac dépose une image locale, choisit un profil, une taille et une
destination, puis compare le résultat et retrouve ses preuves sans utiliser le terminal.
Le mode Lab conserve les diagnostics avancés en complément du parcours direct.

## Engagements

- Images et métadonnées restent locales ; pas de télémétrie ni de jobs GitHub.
- Originaux préservés, destination explicite, preuves durables et résultats vérifiables.
- Aucun téléchargement de modèle, acceptation de licence ou remplacement de moteur implicite.
- macOS et CUDA constituent des environnements distincts : leurs temps et mémoires ne
  prouvent aucune équivalence. Une supériorité sur Topaz reste à démontrer sur un corpus.
- Employer « file d’attente » ; les comparateurs proposent le déplacement direct et
  Espace + glisser en complément du zoom.

## Extension de livraison AE9.3.1

Le panneau du résultat prépare jusqu’à huit tailles/formats depuis le master enregistré,
sans nouvelle inférence. Il fait confirmer les noms exacts, distingue réussite, échec et
annulation, puis conserve un raccourci vers le reçu. Il ne constitue pas une nouvelle
collection autonome dans la Bibliothèque.

AE9.3.2 étend ensuite la Bibliothèque existante : les journaux de livraison sont retrouvés
par source, date et identifiant, puis explicitement réinspectés avant les actions sur les
fichiers. Cette lecture ne lance ni export ni inférence. La composition locale est décrite
dans `.ui-craft/surfaces/library-deliveries.md`, sans changement d’identité.

La direction visuelle existante reste dans `.ui-craft/tokens.md` ; la composition du
panneau appartient à `.impeccable/surfaces/app-src-upscale-deliverysetaction-tsx.md`.
L’état de qualification et ses réserves sont tenus dans `docs/multiple-deliveries.md` et
`STATUS.md`, sans transformer un test moteur en validation de l’interface native.
