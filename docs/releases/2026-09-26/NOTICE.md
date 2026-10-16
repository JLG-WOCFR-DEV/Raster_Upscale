# Raster Upscale — version locale Mac

Ouvrir `Raster Upscale.app`, puis choisir le mode **Simple**.

1. Déposer une image ou cliquer pour la choisir.
2. Choisir **Fidèle** pour un agrandissement Lanczos, ou **Créatif IA** pour SeedVR2 lorsqu’il est disponible.
3. Choisir 2×, 4× ou des dimensions personnalisées, puis le format.
4. Choisir le dossier de destination et créer la version. L’original est conservé ; un nom déjà utilisé reçoit un numéro.
5. Comparer le résultat avec l’original. **1:1** affiche un pixel résultat par pixel logique ; **Afficher dans le Finder** retrouve le fichier.

Le dernier résultat se rouvre depuis l’accueil, y compris après redémarrage. La bibliothèque regroupe les résultats enregistrés. La file d’attente permet les traitements en série et leur reprise.

Pour conserver la réouverture et la vérification des résultats, garder le dossier caché `.raster-upscale-evidence` avec les fichiers livrés. Oublier un raccourci dans l’app ne supprime pas les images.

Les fichiers 8 bits peuvent être livrés en PNG, JPEG, WebP ou TIFF. Pour une source 16 bits, le parcours mono-image Lanczos conserve un master 16 bits en PNG ou TIFF ; JPEG, WebP et Créatif IA sont refusés. L’aperçu écran reste en 8 bits.

**Créatif IA est expérimental.** Il peut inventer des détails de peau, de cils ou de structure et modifier un visage. Les traitements restent locaux. Sur ce Mac, SeedVR2 utilise le runtime MLX et les poids déjà installés séparément : ils ne sont pas inclus dans l’app ni dans son archive. Déplacer ou supprimer cet environnement peut rendre ce profil indisponible ; Lanczos est embarqué.

Ce paquet est destiné à l’usage local sur **Mac Apple Silicon**. Sa signature est ad hoc, sans notarisation Apple. Windows, Mac Intel et installation sur un compte vierge ne sont pas qualifiés par cette livraison.

Notice issue d’un brouillon Grok 4.7, effort demandé `low`, puis relue et ajustée avec les capacités et limites du paquet livré. Aucun portrait n’a été transmis à Grok.
