# CD-08 — bilan provisoire de la lecture partielle

25 septembre 2026. À la demande du propriétaire, arrêt des 32 comparaisons,
trop longues pour ce premier tri. Dix fiches complètes sont observées ; la
onzième est vide. Les quatre pilotes sont couverts : hr-01 ×3, hr-02 ×2,
lr-01 ×2, lr-02 ×3. Aucun vote n'a été complété par l'agent.

[Reçu et résultats par paire](evidence/CD-08-partial-pilot.json).
Le relevé brut local est conservé dans
`output/creative-detail-pilot-readers-v1/operator-only/reader-1-partial-observed-v1.json`.
Il est distinct d'un export humain verrouillé : lecteur non nommé et dates
originales de saisie non disponibles. Les réponses restent dans le navigateur.

La clé a été consultée après l'[amendement pour charge de lecture](../preregistrations/2026-09-25-creative-detail.md).
Un seul lecteur, 22 fiches absentes, aucune admission ni sélection définitive
d'intensité. Les huit portraits réservés n'ont pas été utilisés.

| Comparaison observée | Préférence ensemble / cils / peau | Couverture |
| --- | --- | --- |
| SeedVR2 contre Sesqui + finition SDXL | SeedVR2, 5/5 sur chacun des trois axes | Trois portraits distincts ; C035 perd 3/3, C020 perd 2/2 |
| Sesqui sans finition contre Sesqui + finition 0,35 | Sans finition, 2/2 sur chaque axe | hr-02 et lr-02 |
| Sesqui contre bicubique latent, finition identique | Sesqui, 2/2 sur chaque axe | hr-02 à 0,35 ; hr-01 à 0,20 |
| Finition Sesqui 0,35 contre 0,20 | 0,35, 1/1 sur chaque axe | lr-01 uniquement |

Les trois axes concordent dans chaque fiche ; ils ne constituent pas trente
votes indépendants. Le bras SD latent ×2 (B) n'a pas été comparé dans ce relevé.
Sur hr-01, le lecteur signale un changement mineur d'identité/expression pour
Sesqui 0,20 et majeur pour bicubique latent 0,20. Les autres côtés sont notés
« aucun ». Cela reste un jugement du lecteur, pas une mesure biométrique.

Décision de travail : suspendre l'admission de la recette SDXL + Sesqui actuelle.
Le signal défavorable face à SeedVR2 est assez cohérent pour éviter de demander
22 fiches supplémentaires au propriétaire à ce stade. Il n'établit ni une
supériorité générale de SeedVR2 ni l'inutilité de détails inventés. La préférence
pour l'absence de finition sur deux portraits invite à revoir la finition.
Le gain Sesqui contre bicubique latent mérite d'être conservé comme piste.

La prochaine expérience éventuelle doit cibler le détail ajouté à une bonne base,
avec quelques comparaisons courtes sur cils/peau, un protocole amendé avant calcul
et une recette distincte. Aucune nouvelle recette n'est réputée validée par ces
votes. Aucun nouveau questionnaire n'est demandé au propriétaire maintenant.
