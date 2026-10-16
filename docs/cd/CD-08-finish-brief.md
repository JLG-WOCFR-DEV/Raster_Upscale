# Finition SDXL sur sorties SeedVR2

**Hypothèse.** Une finition img2img très légère, appliquée aux quatre sorties SeedVR2 déjà calculées (A), peut améliorer cils et peau sans modifier l’identité ni l’expression.

**Bras.** F reprend A, encode via le VAE SDXL, puis diffuse en img2img à force 0,10 : Euler, 30 pas nominaux et 3 effectifs, guidance 1, prompts vides. Le décodage conserve la taille d’origine, 1024 ou 896. V est l’aller-retour VAE sans diffusion : témoin technique du codec. Aucun Sesqui, masque, fondu, redimensionnement ni restauration faciale.

**Charge.** SDXL `462165984030d82259a11f4367a4eed129e94a7b`, local, hors ligne, MPS, fp32. Huit runs sur portraits au maximum, plus un smoke synthétique préalable. Les huit portraits réservés restent intacts. Quatre comparaisons F/A masquées seulement, sur les cils, la peau et l’ensemble. Lecture facultative.

**Signal pilote favorable.** F l’emporte globalement sur 3/4, avec une majorité sur les cils et sur la peau (au moins 3 cas jugeables chacun) et sans changement majeur d’identité ou d’expression. Ce signal n’admet pas le traitement comme produit.

**Limites.** Windows n’est pas qualifié. Aucune exécution ni qualité n’est attestée à ce stade.

Fiche de préparation rédigée par Grok 4.7, effort demandé `low`, puis corrigée par le parent (huit runs portraits distincts du smoke ; huit portraits réservés). [Contrat](../preregistrations/2026-09-25-seedvr2-finish.md). L’état réel des calculs est suivi dans [EXECUTION.md](EXECUTION.md).
