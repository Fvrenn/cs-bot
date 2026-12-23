# Les signaux se calculent sur les ventes Skinport, pas sur CSFloat ni sur les annonces

L'utilisateur vend à la main sur CSFloat, mais les signaux portent sur le sens du cours, pas sur son niveau, qui suit la même évolution partout. On calcule donc les signaux sur la médiane et le volume des ventes Skinport sur 24 h, relevés toutes les heures. C'est accessible sans clé, en euros, pour tout le catalogue en un appel, et le volume permet d'écarter les mouvements sur trop peu de ventes. Les annonces (Skinport, Market.CSGO) servent seulement à l'affichage.

## Considered Options

- **CSFloat** : c'est là que l'utilisateur vend, mais il faut une clé, le plafond tourne autour de 200 requêtes par heure avec un appel par skin, les prix sont en dollars et il n'y a que des annonces. La collecte CSFloat sort de la V1.
- **Annonces Skinport** : réactives, mais une seule annonce bradée peut simuler une chute, et elles ne disent rien du volume.

## Consequences

La courbe des ventes réagit avec environ un jour de retard (médiane glissante sur 24 h), ce qui est acceptable pour un horizon de 7 jours. La plus-value nette s'affiche avec les frais CSFloat appliqués au prix de référence.
