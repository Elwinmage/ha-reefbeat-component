[← Retour à la page principale](README.fr.md)

# Maintenance

Au-delà du pilotage du matériel, l'intégration assure le suivi des **tâches de
maintenance récurrentes** de vos équipements : nettoyer le venturi d'un
écumeur, remplacer les tuyaux d'une pompe doseuse, changer le charbon actif du
ReefMat… C'est Home Assistant qui s'en souvient, plus vous.

Les tâches sont rattachées à l'appareil concerné, et au **sous-appareil**
lorsque c'est plus précis : une tête de ReefDose, une pompe de ReefRun. Un
ReefRun expose les tâches de la pompe de remontée sur la pompe 1 et celles de
l'écumeur sur la pompe 2, jamais l'inverse : la liste suit le type de pompe
remonté par l'appareil.

## Les trois entités d'une tâche

Chaque tâche crée trois entités, toutes rangées dans les catégories
*Configuration* et *Diagnostic* pour ne pas encombrer votre tableau de bord :

| Entité | Rôle |
| ------ | ---- |
| `button.<appareil>_<tâche>` | **Tâche réalisée.** L'appui enregistre la date du jour comme dernière réalisation et relance le compte à rebours. |
| `number.<appareil>_<tâche>_interval_<unité>` | **Intervalle.** Périodicité de la tâche, en jours, semaines ou mois selon le cas. |
| `switch.<appareil>_<tâche>_notify` | **Notifications.** Coupe l'alerte de retard de cette seule tâche, sans toucher à son échéance. |

Le bouton est l'entité qui porte l'état. Tout ce qui en découle est exposé en
attributs, ce qui suffit à construire un tableau de bord ou une automatisation :

| Attribut | Signification |
| -------- | ------------- |
| `last_reset` | Date ISO-8601 du dernier appui, ou `null` si jamais réalisée |
| `interval_days` | Intervalle courant, toujours normalisé en jours |
| `days_left` | Jours restants, négatif une fois l'échéance dépassée |
| `overdue` | `true` dès que `days_left` est négatif |
| `reef_role` | `maint_<clé_de_tâche>`, le marqueur stable servant à découvrir les tâches |

> [!TIP]
> C'est `reef_role` qui rend l'ensemble extensible : la carte et le blueprint
> d'alertes découvrent les tâches en cherchant cet attribut. Une tâche ajoutée
> dans une future version de l'intégration apparaît dans les deux sans aucune
> mise à jour de leur côté.

## Intervalles

Les intervalles par défaut reprennent les préconisations de Red Sea, en prenant
la médiane de la fourchette publiée. Chaque tâche définit aussi un minimum et un
maximum, imposés par l'entité `number` : vous pouvez adapter un intervalle à la
charge de votre bac, mais pas saisir une valeur aberrante.

Les intervalles sont affichés dans l'unité qui a du sens pour la tâche (semaines
pour un venturi, mois pour un rotor) et stockés en jours en interne, si bien
qu'un changement d'unité ne perd jamais de précision.

## Persistance

Dates et intervalles sont stockés par Home Assistant dans
`.storage/redsea_maintenance_<entry_id>`, un fichier par entrée de
configuration. Ils survivent aux redémarrages, aux rechargements de
l'intégration et aux reboots des appareils, et ne sont **jamais envoyés au cloud
Red Sea**. Supprimer l'entrée de configuration supprime le fichier avec elle.

## La vue maintenance de ha-reef-card

La carte compagnon [ha-reef-card](https://github.com/Elwinmage/ha-reef-card)
rassemble toutes les tâches de l'installation dans une vue dédiée, comme si la
maintenance était un appareil à part entière : une barre de progression par
tâche, colorée selon le temps restant, triable par équipement ou par échéance,
avec un bouton pour marquer la tâche comme faite, une cloche pour la mettre en
sourdine et un curseur en ligne pour changer son intervalle.

<p align="center">
<img src="../img/maintenance_task.png" alt="Tâches de maintenance dans ha-reef-card">
</p>

## Notifications : le blueprint d'alertes

L'intégration ne notifie pas d'elle-même, et c'est volontaire : qui prévenir,
quand et comment vous regarde. Les tâches en retard, calibrations comprises, et
les appareils injoignables sont notifiés par le blueprint
[Reef maintenance watch](https://github.com/Elwinmage/ha-reef-blueprints),
commun à tout l'écosystème. Le blueprint **ReefBeat watch** livré avec
l'intégration couvre ce qui est propre aux appareils Red Sea : les modes
anormaux, les problèmes que signalent les appareils, leurs messages d'alerte,
les batteries faibles et le déroulage emballé.

### Installation

Cliquez sur le bouton ci-dessous et confirmez l'import dans Home Assistant :

[![Ouvrir votre instance Home Assistant et afficher la boîte de dialogue d'import de blueprint.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FElwinmage%2Fha-reefbeat-component%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fredsea_alerts.fr.yaml)

Une version anglaise est disponible sous
[`redsea_alerts.en.yaml`](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/blueprints/automation/redsea_alerts.en.yaml).
Vous pouvez aussi copier le fichier dans
`config/blueprints/automation/redsea_alerts/` puis recharger les automatisations.

Créez ensuite une automatisation à partir du blueprint :
*Paramètres → Automatisations et scènes → Créer une automatisation →
Utiliser un blueprint → ReefBeat watch (redsea)*.

### Configuration

Seuls les destinataires sont à renseigner :

| Section | Rôle |
| ------- | ---- |
| **Cibles de notification** | Les destinataires : des entités notify — un téléphone, un groupe de notification créé comme entrée, toute autre entité notify — et, saisies par leur nom, des actions notify comme un groupe de `configuration.yaml`. Mettez vos téléphones dans un groupe : quand vous changez de téléphone, vous modifiez le groupe, pas les automatisations. Un téléphone reste joint par son action `notify.mobile_app_*`, résolue pour vous, si bien qu'une nouvelle alerte remplace la précédente. L'ancien sélecteur d'appareils fonctionne toujours mais est obsolète. Un canal de notification Android peut être précisé (`ReefBeat` par défaut). |
| **Mode anormal** | Alerte quand le mode d'un appareil n'est pas l'un des modes normaux, une liste que vous pouvez modifier : un blocage, une fuite, une fin de rouleau, et tout mode que la liste ne connaît pas. Un appareil à l'arrêt n'est signalé qu'après un délai (5 minutes par défaut), pour qu'un cycle de nourrissage ou une courte intervention ne déclenche rien. |
| **Problème signalé par un appareil** | Alerte pour chaque capteur de problème de l'intégration qui est actif — fuite, pompe ou capteur manquant, tête à recalibrer, défaut d'osmolateur, alarme de régulation… — soit les alarmes que regroupe l'alarme commune de ha-reef-card. Un capteur actif en usage normal peut être exclu à lui seul. |
| **Message d'alerte de l'appareil** | Relaie le message d'alerte qu'un appareil renvoie à une commande, une fois, à son arrivée. |
| **Batterie faible** | Sans surprise. |
| **Déroulage emballé (RSMAT)** | Alerte quand un ReefMat déroule plus de tapis sur la fenêtre de surveillance que son seuil ne l'autorise. Le message porte les centimètres déroulés et la fenêtre : avant de soupçonner le tapis, regardez ce qui retient l'eau sous le rouleau. |

Chaque section se désactive indépendamment et dispose de sa propre **liste
d'exclusion** : un appareil en cours de test ne vous inonde pas d'alertes
pendant que les autres restent surveillés. L'automatisation tourne sur un cycle
de 5 minutes et prend en compte les appareils ajoutés ou retirés de
l'intégration au cycle suivant, sans rien modifier.

> [!NOTE]
> Le blueprint surveille **tous** les appareils de l'intégration et leurs
> sous-appareils. Il n'y a rien à déclarer quand vous ajoutez un nouvel appareil
> ReefBeat.

---

[← Retour à la page principale](README.fr.md)
