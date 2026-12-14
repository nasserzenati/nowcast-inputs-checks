# Réplique publique du nowcast « marchandises en valeur » : premiers résultats

*Note de travail du 12.11.2026 pour le Travail de Master (sous-question 3). Données publiques uniquement. Script `replique_nowcast/replique.py` (environnement conda `nowcast`, `nowcast_lstm` 0.2.7, PyTorch 2.15), résultats dans `resultats/`.*

## Statut des résultats (au 12.11.2026, mis à jour le 01.12.2026)

Travail itératif : chaque résultat a un statut, revu à chaque itération. **Solide** = explication mécanique ou effet net et répété ; **provisoire** = une date, une semaine ou une seule configuration ; **propre à la réplique** = à ne pas attribuer au modèle de la CNUCED ; **à refaire** = test prévu.

| Résultat | Statut | À refaire / vérifier |
|---|---|---|
| Réplique proche de la CNUCED avant le 03.11 (4,26 vs 4,32) | provisoire | d'autres semaines |
| Déconnexion CPB + Singapour : −0,68 pt sur T3 (5 graines) | provisoire (sens et ordre de grandeur solides) | date réelle de déconnexion à demander |
| Erreurs d'échelle toujours repérées, effet imprévisible | solide | — |
| Impact proportionnel à la taille de l'erreur | solide | autres dates |
| Impact sans réentraîner = impact avec réentraînement | solide (raison mécanique) | — |
| Sensibilités série par série (Pays-Bas, valeur unitaire mondiale…) | provisoire, obtenues avec STL | à refaire avec X-13 |
| Effet négatif de la production industrielle coréenne | propre à la réplique avec STL ; corrigé sur T3 avec X-13 | — |
| Enjeu de la réplique proche des contributions publiées (T4 : rang 0,91 le 10.11) | vrai pour certaines séries seulement ; avec X-13, Singapour (0,81 contre 1,35) et l'Inde le 01.12 (0,72 contre 1,02) fidèles ; cumul 13 fidèles sur 25 | chaque mardi |
| Révisions anciennes : enjeu ≈ 0 | provisoire | tester l'âge de l'erreur |
| Seuil \|z\| ≥ 5 : manque les erreurs discrètes qui comptent | solide | — |
| z et enjeu à égalité pour trouver les erreurs qui comptent | provisoire (une semaine calme ; semaine plus chargée du 01.12 : léger avantage à l'enjeu, 4 vérifications contre 5 pour 80 %) | d'autres semaines chargées, plusieurs erreurs, score combiné |
| Fausses alertes rares sur les nouvelles valeurs (test 3) | provisoire (dépend de la taille des erreurs supposée) | refaire avec la typologie réelle |
| Calendrier des révisions annuelles : un tiers des alertes de révision en moins | provisoire (4 séries FRED) | autres séries |

## Montage

- **Cible :** exportations mondiales de marchandises de l'OMC, trimestrielles. C'est la cible `x_world` du catalogue public de la CNUCED. Elle est désaisonnalisée, puis transformée en croissance trimestrielle.
- **Variables :** les séries cochées « values » dans la liste Metadata en vigueur, telles que la collecte les connaissait à la date. Il y en a 25 ; le commerce de détail italien en valeur est écarté, car muet chez la CNUCED.
- **Transformations :** comme `src/transform_data.r` de la CNUCED. Une différence : la CNUCED désaisonnalise avec X-13 (R), la réplique avec STL (Python).
- **Modèle :** LSTM, 10 modèles, `n_timesteps` = 12, 100 épisodes. Remplissage des mois manquants par ARMA, retenu après essai. Les réglages de la CNUCED ne sont pas publics.

## Résultats

**Stabilité.** Avec 5 graines (remplissage par la moyenne), T3 2026 varie de 4,09 % à 4,26 % et T4 de 3,20 % à 3,46 %. Le hasard de l'entraînement pèse donc environ 0,2 point.

**Comparaison avec la CNUCED, semaine par semaine (T3 2026) :**

| Semaine | Réplique | CNUCED |
|---|---|---|
| 27.10 | 4,26 % | 4,32 % |
| 03.11 | 4,25 % | 5,50 % |
| 10.11 | 4,09 % | 5,83 % |

Le 27.10, les deux étaient presque identiques. L'écart naît le 03.11 : ce jour-là, la CNUCED monte de 1,18 point, dont environ 1,1 point vient des séries CPB et de Singapour rebranchées (« Export volumes, Eastern Europe and CIS » seule : +0,76). La réplique, elle, a toujours eu ces données.

**Première expérience « avec et sans erreur », sur un incident réel.** On rejoue le 10.11 en débranchant les 6 séries CPB et Singapour, comme elles l'étaient chez la CNUCED avant le 03.11 (remplissage ARMA, graine 1) :

| | T3 2026 | T4 2026 |
|---|---|---|
| Réplique complète | 4,11 % | 2,91 % |
| Séries débranchées depuis 2026-04 | 3,51 % (−0,60) | 2,62 % (−0,29) |
| Séries débranchées depuis 2026-01 | 3,19 % (−0,92) | 2,43 % (−0,48) |
| Pour mémoire : saut de la CNUCED au rebranchement | +1,10 environ | |

- La réplique retrouve **le même sens et le même ordre de grandeur** que l'effet observé chez la CNUCED. L'impact de la déconnexion sur le nowcast T3 est de 0,6 à 0,9 point, soit 15 à 20 % du niveau du nowcast.
- **L'impact grandit avec la durée de la déconnexion,** et il est plus faible pour T4, qui dépend davantage de mois encore à deviner.
- C'est exactement la définition de « l'impact » du pré-projet (écart du nowcast avec et sans l'erreur), mesurée ici sur un incident réel, et non sur une erreur injectée au hasard.

**Avec 5 graines (12.11, débranchement depuis 2026-04, remplissage ARMA) :**

| Graine | T3 complet | T3 débranché | Écart T3 | T4 complet | T4 débranché | Écart T4 |
|---|---|---|---|---|---|---|
| 1 | 4,11 | 3,51 | −0,60 | 2,91 | 2,62 | −0,29 |
| 2 | 4,25 | 3,58 | −0,67 | 3,11 | 2,67 | −0,44 |
| 3 | 4,19 | 3,51 | −0,68 | 3,09 | 2,66 | −0,43 |
| 4 | 4,28 | 3,53 | −0,75 | 2,80 | 2,42 | −0,38 |
| 5 | 4,22 | 3,54 | −0,68 | 3,10 | 2,69 | −0,41 |
| **Moyenne** | **4,21** | **3,53** | **−0,68** | **3,00** | **2,61** | **−0,39** |

- L'écart est négatif pour les 5 graines, entre −0,60 et −0,75 sur T3 (écart-type 0,05). Il est bien plus grand que le hasard de l'entraînement : le nowcast complet varie de 0,17 point d'une graine à l'autre, et l'écart d'une même graine encore moins. L'effet de la déconnexion n'est donc pas un hasard.
- Sur T4, l'écart est de −0,29 à −0,44 (moyenne −0,39).

## Erreurs injectées (12.11)

Script `experience_erreurs.py`, résultats `resultats/experience_erreurs_2026-11-10.md` et `.csv`. Les 5 séries qui pèsent le plus dans le nowcast en valeur, 4 erreurs sur leur dernière valeur, 3 graines, impact mesuré contre le nowcast sans erreur de la même graine (le hasard seul : écart-type 0,07 point sur T3, 0,11 sur T4).

| Erreur | Impact sur T3 | Impact sur T4 | Repérée comme nouvelle valeur | Repérée comme révision |
|---|---|---|---|---|
| Échelle ×10 | −4,3 à +3,8 selon la série | −6,0 à +9,8 | 5 sur 5 | 5 sur 5 |
| Série figée (3 périodes) | −0,65 à +0,25 | −0,61 à +0,14 | 5 sur 5 (valeur répétée) | 5 sur 5 |
| Révision de +3 écarts typiques | −0,08 à +0,42 | −0,09 à +0,75 | 2 sur 5 | 5 sur 5 |
| Signe inversé | −0,32 à +0,24 | −1,15 à +0,30 | 0 sur 5 | 4 sur 5 (la 5e : variation proche de zéro, impact nul) |

1. **Les erreurs d'échelle sont énormes et toujours repérées**, mais leur effet est imprévisible : jusqu'à 10 points sur T4, avec un sens qui dépend de la série (production industrielle coréenne ×10 fait *baisser* le nowcast) et de la graine.
2. **Les erreurs discrètes passent inaperçues quand elles arrivent comme nouvelle valeur.** Signe inversé : jamais repéré ; révision de +3 écarts : 2 fois sur 5. Elles ne sont vues que si c'est la révision d'une valeur déjà connue.
3. **L'erreur la plus dangereuse n'est pas la plus visible.** Exportations coréennes, signe inversé : z = −3,7 (sous le seuil de 5), mais −1,15 point sur T4. À l'inverse, la production industrielle coréenne révisée a le plus grand z (7,2) et un impact presque nul (−0,08). **La taille de l'anomalie ne dit pas son impact** : c'est l'argument central de la sous-question 3 (classer par impact, pas par écart).
4. **Une série figée coûte autant que la déconnexion réelle** : exportations indiennes figées −0,65 point sur T3, contre −0,68 pour CPB + Singapour débranchées.
5. Les erreurs sur le dernier mois pèsent souvent plus sur T4 que sur T3 (le modèle s'appuie sur le dernier point pour deviner le trimestre suivant). Hypothèse, à vérifier.

## Taille de l'erreur, détection et impact (12.11, test 1)

Script `courbe_taille_erreur.py`, résultats `resultats/courbe_taille_2026-11-10.md`, `.csv`, `.png`. Dernière variation décalée de k écarts robustes (k de −5 à +5), 5 séries, 2 graines.

| Série | Poids publié (pp) | Sensibilité T3 (pp par écart) | Sensibilité T4 | L'impact compte dès | Repérée comme nouvelle valeur dès |
|---|---|---|---|---|---|
| Exportations Inde | 2,72 | +0,10 | +0,25 | 0,5 écart | 5 écarts |
| Exportations Corée | 1,95 | +0,04 | +0,16 | 1 écart | 2 écarts |
| Exportations Royaume-Uni | 1,08 | +0,14 | +0,12 | 1 écart | 5 écarts |
| Volumes d'export Europe de l'Est-CEI | 1,07 | +0,02 | +0,03 | 5 écarts | 3 écarts |
| Production industrielle Corée | 0,91 | −0,03 | −0,03 | 5 écarts | 1 écart |

1. **L'impact est proportionnel à la taille de l'erreur** (corrélation ≥ 0,996 pour chaque série), symétrique, et stable entre graines. Chaque série a donc une *sensibilité* : points de nowcast par écart d'erreur. Impact ≈ sensibilité × taille de l'erreur.
2. **Angle mort : 23 des 30 erreurs qui comptent (≥ 0,1 point) ne sont pas repérées comme nouvelle valeur.** Comme révision d'une valeur connue, elles le sont dès 1 à 2 écarts.
3. **La détection et l'impact vont en sens inverse.** Les séries repérées le plus vite (production coréenne dès 1 écart, Europe de l'Est dès 3) sont celles dont l'erreur compte le moins (dès 5 écarts) ; Inde et Royaume-Uni, où l'erreur compte dès 0,5-1 écart, ne sont repérées qu'à 5. Raison : le z dépend de la position de la vraie valeur (Corée : +16 %, déjà loin de la médiane), pas de l'importance de la série pour le modèle.
4. **La sensibilité ne suit pas tout à fait le poids publié** : Royaume-Uni plus sensible que la Corée sur T3 ; Europe de l'Est très peu sensible malgré son poids (gagné surtout lors du rebranchement du 03.11) ; production coréenne de signe négatif (le modèle l'utilise à l'envers).
5. Conséquence pour l'outil : un **score de priorité = écart à la valeur attendue × sensibilité de la série** classerait mieux que le z. Reste à savoir si la sensibilité se mesure sans réentraîner (test 2).

## Impact sans réentraîner, sensibilité des 25 séries (12.11, test 2)

Script `sensibilite_sans_reentrainement.py`, résultats `resultats/sensibilite_2026-11-10.md`, `.csv`, `validation_rapide_2026-11-10.csv`.

1. **Validation parfaite.** Relancer seulement la prédiction (modèle entraîné une fois, sans erreur) donne le même impact qu'un réentraînement : corrélation 1,0000, écart maximal 0,001 point sur 40 comparaisons. Raison : l'erreur porte sur des mois postérieurs au dernier trimestre dont la cible est connue, donc hors de l'apprentissage. **Mesurer l'impact d'une valeur suspecte prend quelques secondes.**
2. **Le poids publié ne prédit qu'à moitié la sensibilité** (corrélation de rang 0,55). Exemples :
   - Exportations des Pays-Bas : poids 0,21, mais 2e série la plus sensible (+0,24 pt sur T4 par écart ; +0,09 par point de croissance, plus du double de l'Inde).
   - Valeur unitaire des exportations mondiales : poids 0,04, mais la plus sensible par point (+0,15 pt sur T4 par point de croissance). Logique : la cible est en valeur (volume × prix).
   - Inde : la plus sensible par écart, mais parce qu'elle est très volatile ; par point, elle est dans la moyenne.
3. **Sensibilités négatives** : production industrielle coréenne, volumes d'export japonais, exportations de Singapour (à garder comme observation sur la réplique).
4. **Trois cas particuliers expliqués :**
   - Enquêtes (Allemagne, Pays-Bas, Italie) : effet sur T4 seulement, car leur dernière valeur est octobre (dans T4).
   - Volumes japonais avec prévisions : effet nul, car la dernière période (2027-T4) est hors de l'horizon du modèle.
   - Services France, Singapour, fret aérien Hong Kong : effet non symétrique (−1 et +1 écart ne donnent pas des impacts opposés). Ce sont les 3 séries que la réplique désaisonnalise elle-même (STL) : une erreur sur le dernier point modifie les coefficients saisonniers et tout l'historique. Pour ces séries, la sensibilité « par écart » n'a pas de sens : il faut relancer la prédiction.
5. **Conséquence pour l'outil** : pour chaque nouvelle valeur, remplacer la valeur par sa valeur attendue et relancer la prédiction donne directement l'influence de cette valeur sur le nowcast, en quelques secondes, sans hypothèse de linéarité. C'est le score de priorité à tester sur les vraies semaines.

## Vraies semaines classées par enjeu (12.11)

Script `classement_semaine.py`, résultats `resultats/classement_semaines.md` et `classement_semaine_<date>.csv`. Enjeu d'un élément = écart du nowcast quand on remplace la donnée par sa valeur attendue (nouvelle valeur) ou par l'ancienne valeur (révisions).

1. **Semaines calmes : peu de différence entre les deux classements.** Semaine du 10.11 : 20 éléments, aucune alerte du rapport, enjeu total 1,1 point. Pour couvrir 80 % de l'enjeu : 7 vérifications par z, 6 par enjeu ; le top 5 tient 63 % de l'enjeu par z, 76 % par enjeu. Le plus gros enjeu (exportations canadiennes, −0,36 point sur T4, environ un tiers du total) n'a qu'un z de −1,7. Semaine du 03.11 : 5 éléments, enjeu presque nul (en partie à cause du cache OCDE).
2. **Les révisions pèsent très peu ; seules les récentes comptent** : révisions indiennes 2026-04 à 08 → 0,06 point ; révisions remontant à 2000-2025 → environ 0. Cela va dans le sens de l'hypothèse « l'impact dépend de l'âge des périodes révisées » (constat 10).
3. **L'enjeu de la réplique ressemble aux contributions publiées par la CNUCED** (semaine du 10.11, mêmes séries) : sur T4, corrélation de rang 0,91 et même signe pour 7 séries sur 7 ; sur T3, 0,39 et même signe 6 sur 7. Les exportations de l'OCDE (valeur d'août) donnent +0,077 sur T3 dans la réplique (semaine du 10.11) et +0,077 chez la CNUCED (semaine du 03.11 : la CNUCED l'a reçue une semaine plus tôt que notre collecte, à cause du cache OCDE).
4. **Exception révélatrice : production industrielle coréenne.** Négative dans la réplique (−0,09 sur T3), positive chez la CNUCED (+0,33). La sensibilité négative trouvée au test 2 est donc propre à la réplique, pas au modèle de production.
5. Les deux mesures ne sont pas identiques (la CNUCED mesure l'écart à sa propre prévision de la donnée, la réplique l'écart à la variation médiane), mais elles racontent la même chose : l'enjeu calculable *avant* publication ressemble à la contribution publiée *après*.

## Évaluation indépendante : erreurs cachées dans une vraie semaine (12.11)

Script `evaluation_classement.py`, résultats `resultats/evaluation_classement_2026-11-10.md` et `.csv`. Semaine du 10.11 (20 éléments à vérifier), 100 essais : une erreur cachée dans une des 10 nouvelles valeurs (variation décalée de 0,5 à 4 écarts, sens au hasard).

| | Rang moyen de la valeur fausse | Trouvée dans les 3 premières vérifications | Part de l'impact trouvée dans les 3 premières |
|---|---|---|---|
| Erreurs qui comptent (≥ 0,1 pt, 56 essais) : ordre par z | 3,0 | 84 % | 89 % |
| Erreurs qui comptent : ordre par enjeu | 2,6 | 82 % | 90 % |
| Erreurs sans effet (44 essais) : ordre par z | 3,1 | 82 % | 82 % |
| Erreurs sans effet : ordre par enjeu | 7,1 | 23 % | 32 % |
| Hasard (référence) | 10,5 | 15 % | 15 % |

1. **L'hypothèse « l'enjeu fait gagner du temps » n'est pas confirmée sur cette semaine** : pour les erreurs qui comptent, z et enjeu font jeu égal (89 % contre 90 % de l'impact trouvé en 3 vérifications).
2. **Pourquoi le z marche bien ici : la semaine est calme.** Les autres valeurs sont normales (z ≤ 1,7, sauf la production coréenne à 4,2) ; une valeur décalée d'un écart ou plus devient donc presque toujours la 2e plus bizarre. Il faudra refaire le test sur une semaine chargée, où des valeurs vraies mais inhabituelles font concurrence.
3. **Le vrai problème est le seuil, pas l'ordre.** Aucune des 56 erreurs qui comptent n'atteint |z| ≥ 5 : le rapport n'en signale aucune. En revanche, *classées par z sans seuil*, 84 % sont dans les 3 premières. Améliorer le contrôle, c'est d'abord passer d'alertes oui/non à **une liste ordonnée de quelques vérifications par semaine**.
4. **Ce que l'enjeu apporte : écarter les erreurs sans effet** (rang 7,1 contre 3,1) et mieux placer les séries volatiles qui comptent (Inde : rang 1,9 par enjeu contre 4,1 par z ; Canada 2,8 contre 4,2). Le z, lui, fait remonter en tête des erreurs sans effet (enquête allemande, production coréenne).
5. Piste : un score combiné (inhabituel *et* important), à tester sur une semaine chargée et avec plusieurs erreurs à la fois.

## Semaine du 17.11 : le contre-exemple Singapour

`classement_semaine.py --dates 2026-11-17`. Singapour (octobre, +15,6 % sur un mois) a fait monter le nowcast publié T4 de 1,35 point. Dans la réplique, son enjeu n'est que de 0,14 point (3e rang par enjeu, derrière le Royaume-Uni 0,21 et les Pays-Bas 0,18). Pour le Royaume-Uni, la réplique est proche de la CNUCED (0,21 contre 0,17 publié) ; pour les Pays-Bas, elle exagère (0,18 contre 0,07).

1. **Cette semaine, le classement par z (Singapour 1er, z = 2,0) aurait mieux orienté que l'enjeu calculé avec la réplique.**
2. **L'enjeu ne vaut que ce que vaut le modèle qui le calcule.** La réplique sous-réagit aux séries CPB et Singapour (déjà vu le 03.11) ; Singapour fait partie des séries qu'elle désaisonnalise elle-même (STL au lieu de X-13). En production, l'enjeu devrait être calculé avec le modèle de la CNUCED (sa méthode des news, avant publication), pas avec la réplique.
3. Statut : « l'enjeu de la réplique ressemble aux contributions publiées » passe de *provisoire* à *vrai pour certaines séries seulement* (Royaume-Uni oui, Singapour non).

## X-13 au lieu de STL (19.11)

R 4.6 + paquet `seasonal` (X-13ARIMA-SEATS, réglages par défaut de `seas()`, comme le code R de la CNUCED) pour les 3 séries que la réplique désaisonnalise elle-même (Singapour, services France, fret aérien Hong Kong). **X-13 est l'option par défaut depuis le 19.11** (`--desaison stl` pour revenir à l'ancienne version ; repli automatique sur STL si R manque).

| Date | T3 STL | **T3 X-13** | T3 CNUCED | T4 X-13 | T4 CNUCED |
|---|---|---|---|---|---|
| 27.10 | 4,26 | **4,97** | 4,32 | 2,75 | 3,31 |
| 03.11 | 4,25 | **4,94** | 5,50 | 2,75 | 3,20 |
| 10.11 | 4,11 | **5,42** | 5,83 | 2,89 | 2,75 |
| 17.11 | 4,41 | **5,88** | 6,11 | 4,13 | 4,41 |

(graine 1, remplissage ARMA ; STL du 27.10 et du 03.11 avec le remplissage de l'époque)

1. **La plus grosse part de l'écart venait de la désaisonnalisation de 3 séries.** Écart moyen sur T3 : environ 1,2 point avec STL, 0,46 avec X-13 ; il se réduit de semaine en semaine (0,65 → 0,23).
2. **Cohérent avec la déconnexion CPB-Singapour** : le 27.10, la réplique (qui a toujours eu ces séries) est 0,65 point au-dessus de la CNUCED (qui ne les avait pas) ; c'est l'ordre de grandeur mesuré en les débranchant (0,6 à 0,9). Elle ne saute pas le 03.11 (4,97 → 4,94), la CNUCED si.
3. **Fidélité série par série** (semaines du 10.11 et du 17.11, 19 comparaisons) : 11 fidèles avec X-13 contre 10 avec STL. Corrigés : Singapour (0,81 contre 1,35 publié, au lieu de 0,14), production coréenne sur T3 (+0,30 contre +0,33, signe désormais juste), Canada. Restent mal reproduits : Inde (sous-réagit), fret aérien Hong Kong (signe opposé), production coréenne sur T4, Brésil.
4. Les résultats des tests 1 et 2 (sensibilités, évaluation des erreurs cachées) ont été obtenus avec STL : les conclusions de méthode tiennent, les chiffres par série sont à refaire avec X-13.

## Semaine du 01.12 : l'Inde, première semaine plus chargée

- **CNUCED :** marchandises en valeur T4 4,34 → 5,42 % ; l'Inde (octobre, +16,2 % sur un mois, z robuste 2,5) contribue **+1,02 pt**. Aucune règle à seuil ne la signale ; 4e de la liste de la semaine du rapport.
- **Réplique (X-13, graine 1) :** 19 éléments, 1,80 pt d'enjeu total. **L'Inde est 1re par l'enjeu (+0,72 pt sur T4)**, 3e par le z ; verdict de fidélité « fidèle » (rapport 0,71).
- **Couverture de 80 % de l'enjeu : 4 vérifications par l'enjeu, 5 par le z.** Top 5 : 87 % contre 85 %. Le rapport à seuil ne signale qu'un élément (Europe de l'Est et CEI, z −7,1), qui porte 22 % de l'enjeu.
- **Réserve :** la nouvelle publication de la CPB (septembre, vue le 26.11) entre dans la réplique cette semaine mais n'apparaît pas encore dans les nowcasts publiés du 01.12. Les enjeux CPB de la réplique (Europe de l'Est −0,40, monde +0,16, etc.) décrivent donc son arrivée future, pas la semaine publiée.
- **Fidélité cumulée (X-13) :** 13 comparaisons fidèles sur 25. Cette semaine : Inde fidèle, OCDE trop forte (0,16 contre 0,08), confiance industrielle allemande trop faible (0,01 contre 0,03).
- **Côté CNUCED, curiosité :** la même valeur de l'Inde donne +1,02 pt en valeur mais −0,31 pt en volume. Question à poser sur la lecture de cette série par le modèle en volume.

## Réserves

- On ne sait pas depuis quand ces séries étaient débranchées chez la CNUCED : les deux dates encadrent l'effet.
- On ne sait pas si la CNUCED utilise encore `nowcast_lstm` en production : la bibliothèque publique bouge peu, et la production peut tourner sur une version interne, avec d'autres réglages, voire un autre modèle. La réplique est donc « un nowcast LSTM public construit selon la méthode publiée par la CNUCED », pas une copie de la production. Question à poser à Daniel.
- La réplique n'est pas le modèle de production. Elle réagit moins aux séries CPB que celui de la CNUCED (sans doute des réglages ou une sélection différents). Les impacts mesurés sont donc ceux de la réplique, à présenter comme un ordre de grandeur.
- Pour les dates d'avant le 10.11, la cible a été complétée avec sa version actuelle (notre collecte de l'OMC passait alors par DBnomics, en retard d'un trimestre).

## Suite

1. Fait le 12.11 : 5 graines (voir plus haut).
2. Fait le 12.11 : erreurs injectées (voir plus haut). Suite : seuil de z plus bas ou règle par impact, plusieurs tailles de révision, d'autres dates.
