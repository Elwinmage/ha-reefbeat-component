[← Retour à la page principale](README.fr.md)

# ReefMat :
- Interrupteur d'avance automatique (activer/désactiver)
- Avance programmée
- Valeur d'avance personnalisée : permet de sélectionner la valeur d'avance du roulis
- Avance manuelle
- Modifier le roulis.
>[!TIP]
> Pour un nouveau rouleau complet, veuillez régler le « diamètre du rouleau » sur minimum (4,0 cm). La taille sera ajustée en fonction de votre version RSMAT. Pour un rouleau déjà utilisé, saisissez la valeur en cm.
- Deux paramètres cachés : modèle et position, si vous devez reconfigurer votre RSMAT
<p align="center">
<img src="../img/rsmat_ctr.png" alt="Image">
<img src="../img/rsmat_sensors.png" alt="Image">
<img src="../img/rsmat_diag.png" alt="Image">
</p>

### Surveillance de l'emballement du déroulage

Un tapis qui déroule bien plus que d'habitude est rarement un tapis sale : le
rouleau court après une eau qu'il n'arrive pas à évacuer — un sac de charbon
actif colmaté sous le rouleau, un retour bouché, une chaussette à côté.
L'appareil ne voit que l'eau qui monte au-dessus du tapis et continue
d'avancer : un rouleau entier peut y passer en quelques heures sans que la
vraie cause soit touchée.

Un capteur de problème **Déroulage emballé** le surveille : il s'allume dès que
plus de **Seuil d'emballement** cm ont été déroulés pendant les dernières
minutes de la **Fenêtre de surveillance**. **Usage récent** est ce que cette
fenêtre a mesuré, et les deux capteurs portent la mesure dans leurs attributs
(`recent_usage`, `window_minutes`, `measured_span_minutes`, `samples`,
`threshold`).

| Réglage | Défaut | Plage |
| ------- | ------ | ----- |
| Seuil d'emballement | 5 cm | 0 – 100 cm (0 : surveillance désactivée) |
| Fenêtre de surveillance | 20 min | 10 – 180 min |

>[!TIP]
> Laissez au moins deux interrogations dans la fenêtre (un RSMAT est lu toutes
> les 5 min), et relevez le seuil si un gros nourrissage le déclenche. Sur
> l'historique qui a servi à écrire cette surveillance, un tapis sain a déroulé
> au plus 3,7 cm en 20 min, et un tapis emballé derrière un charbon colmaté de
> 20 à 30 cm.

Étant un capteur de problème, il rejoint l'alarme commune de la carte reef et
se notifie comme n'importe quelle autre alarme. Sa fenêtre vit en mémoire : un
redémarrage de Home Assistant, un nouveau rouleau ou un appareil qui ne répond
plus la relancent, et elle se remplit en une fenêtre.

### Tâches de maintenance
| Tâche | Défaut | Plage |
| ----- | ------ | ----- |
| Remplacer le charbon actif | 25 jours | 2 – 5 semaines |

Voir la section [Maintenance](maintenance.fr.md#maintenance).

---

[← Retour à la page principale](README.fr.md)
