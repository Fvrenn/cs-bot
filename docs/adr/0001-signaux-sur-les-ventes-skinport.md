# Les signaux se calculent sur les ventes Skinport, pas sur CSFloat ni sur les annonces

L'utilisateur vend à la main sur CSFloat, mais les signaux portent sur le sens du cours, pas sur son niveau, qui suit la même évolution partout. On calcule donc le cours, et plus tard les signaux, sur la médiane et le volume des ventes Skinport sur 7 jours glissants, relevés toutes les heures. C'est accessible sans clé, en euros, pour tout le catalogue en un appel, et le volume permet d'écarter les mouvements sur trop peu de ventes. Les annonces (Skinport, Market.CSGO) servent seulement à l'affichage.

## Considered Options

- **CSFloat** : c'est là que l'utilisateur vend, mais il faut une clé, le plafond tourne autour de 200 requêtes par heure avec un appel par skin, les prix sont en dollars et il n'y a que des annonces. La collecte CSFloat sort de la V1.
- **Annonces Skinport** : réactives, mais une seule annonce bradée peut simuler une chute, et elles ne disent rien du volume.

## Amendement : fenêtre de 7 jours au lieu de 24 h

Le 2026-12-23, sur les 11 572 objets à plus de 0,50 €, seuls 25 % avaient au moins une vente Skinport sur 24 h, contre 63 % sur 7 jours et 100 % sur 30 jours. Une médiane sur 24 h aurait laissé la plupart des skins sans cours. Le cours prend donc la médiane sur 7 jours. Elle réagit avec quelques jours de retard, mais existe pour la majorité des skins. Les médianes sur 24 h et 30 jours sont stockées aussi, pour pouvoir changer d'avis sans perdre d'historique. Sans aucun cours, la valeur se replie sur la dernière annonce Skinport, signalée comme telle.

## Consequences

La plus-value nette s'affiche avec les frais CSFloat appliqués au prix de référence.
