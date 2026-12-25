# CS2 Skin Tracker

Suivi de la valeur d'inventaires CS2 et aide à la décision de vente et d'achat.

## Inventaire

**Skin**:
Un objet du marché CS2 identifié par son nom complet, usure comprise (par exemple « AK-47 | Redline (Well-Worn) »). C'est le skin qui a un cours.
_Avoid_: item, objet, article

**Exemplaire**:
Un skin précis possédé par un utilisateur dans son inventaire Steam. Deux Redline identiques font deux exemplaires du même skin, chacun avec son propre prix d'achat.
_Avoid_: asset, copie, skin (pour désigner l'objet possédé)

**Prix d'achat**:
Le montant en euros que l'utilisateur a payé pour un exemplaire, avec sa date d'achat, saisis à la main. Facultatif.

**Tracé estimé**:
La ligne droite tracée entre le prix d'achat d'un exemplaire et le premier point réel du cours. C'est une aide visuelle, pas une donnée relevée.
_Avoid_: historique, cours estimé

**Catalogue**:
Tous les skins connus du marché, qu'un utilisateur les possède ou non.

**Marché**:
Tous les skins du catalogue, vus à travers leur cours journalier. Sert à repérer ce qui monte ou baisse ailleurs que dans l'inventaire.

**Suivi**:
Un skin qu'un utilisateur surveille sans le posséder. L'ensemble de ses suivis forme sa liste de suivi.
_Avoid_: watchlist, favori

## Prix

**Annonce**:
Un prix demandé par un vendeur sur une place de marché, pas encore payé par personne.
_Avoid_: listing, offre, prix (seul)

**Vente**:
Un prix réellement payé lors d'une transaction conclue.
_Avoid_: transaction, sale

**Type de prix**:
La nature d'un prix relevé : annonce ou vente.

**Relevé**:
Un prix observé pour un skin, sur une source, à un instant donné, avec son type de prix.
_Avoid_: point, snapshot, quote

**Source**:
Une place de marché ou un service dont on relève les prix (Skinport, CSFloat, Steam…).
_Avoid_: provider, marketplace, API

**Source de référence**:
La source unique dont le cours sert à calculer les signaux. Ce n'est pas forcément la place où l'utilisateur vend : on suppose que le cours évolue pareil sur toutes les places, seul le niveau change.

**Cours**:
L'évolution dans le temps du prix de vente médian d'un skin sur la source de référence, accompagné du nombre de ventes. C'est sur lui que portent les signaux.
_Avoid_: courbe, tendance, prix du marché

**Cours journalier**:
La dernière valeur du cours d'un skin dans une journée UTC. Enregistré pour tout le catalogue, alors que les relevés horaires ne portent que sur les skins suivis.

**Historique CSFloat**:
La moyenne des ventes CSFloat d'un skin pour chaque jour, convertie en euros au taux du jour. Une courbe à part, jamais mélangée au cours.
_Avoid_: cours CSFloat

## Signaux

**Signal**:
Une recommandation d'achat, de vente ou d'attente pour un skin, calculée sur une seule source et un seul type de prix, et expliquée en une phrase.
_Avoid_: conseil, alerte

**Alerte**:
Une règle posée par un utilisateur sur un skin : prévenir quand un prix passe au-dessus ou en dessous d'un seuil. Elle compare toujours la même série de prix. Elle prévient une fois, puis attend que le prix revienne de l'autre côté du seuil avant de pouvoir prévenir à nouveau.
_Avoid_: signal, notification

**Seuil**:
Le prix en euros qui déclenche une alerte quand il est franchi dans le sens choisi.

**Déclenchement**:
Le moment où le prix d'une alerte franchit son seuil. L'alerte reste déclenchée jusqu'à son réarmement.

**Horizon**:
La fenêtre de temps sur laquelle un signal est calculé : court terme (7 jours) ou tendance (30 à 90 jours). Indépendant de la période affichée sur le graphique.
_Avoid_: période, timeframe

**Palier**:
L'écart en pourcentage entre le cours d'un skin et son repère qui provoque un mouvement. Réglé par l'utilisateur, 10 % par défaut.

**Repère**:
Le cours d'un skin au dernier mouvement (ou à son premier relevé) pour un utilisateur. Le palier suivant se mesure depuis lui.

**Mouvement**:
Le franchissement d'un palier par le cours d'un skin possédé ou suivi, détecté sans réglage de l'utilisateur : prix du repère, nouveau prix, date. Il est envoyé sur Discord.
_Avoid_: alerte, signal
