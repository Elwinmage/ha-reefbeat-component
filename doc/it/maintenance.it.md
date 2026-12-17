[← Torna alla pagina principale](README.it.md)

# Manutenzione

Oltre a pilotare l'hardware, l'integrazione tiene traccia delle **attività di
manutenzione ricorrenti** della tua attrezzatura: pulire il venturi di uno
schiumatoio, sostituire i tubi di una pompa dosatrice, cambiare il carbone
attivo del ReefMat… A ricordarsene è Home Assistant, non più tu.

Le attività sono associate al dispositivo interessato e al **sottodispositivo**
quando è più preciso: una testa di ReefDose, una pompa di ReefRun. Un ReefRun
espone le attività della pompa di risalita sulla pompa 1 e quelle dello
schiumatoio sulla pompa 2, mai il contrario: l'elenco segue il tipo di pompa
comunicato dall'apparecchio.

## Le tre entità di un'attività

Ogni attività crea tre entità, tutte nelle categorie *Configurazione* e
*Diagnostica* per non affollare la dashboard principale:

| Entità | Ruolo |
| ------ | ----- |
| `button.<dispositivo>_<attività>` | **Attività eseguita.** La pressione registra la data odierna come ultima esecuzione e fa ripartire il conto alla rovescia. |
| `number.<dispositivo>_<attività>_interval_<unità>` | **Intervallo.** Ogni quanto ripetere l'attività, in giorni, settimane o mesi a seconda del caso. |
| `switch.<dispositivo>_<attività>_notify` | **Notifiche.** Silenzia l'avviso di ritardo di quella sola attività, senza toccarne la scadenza. |

Il pulsante è l'entità che porta lo stato. Tutto ciò che ne deriva è esposto
come attributi, così una sola entità basta per costruire una dashboard o
un'automazione:

| Attributo | Significato |
| --------- | ----------- |
| `last_reset` | Data ISO-8601 dell'ultima pressione, o `null` se mai eseguita |
| `interval_days` | Intervallo corrente, sempre normalizzato in giorni |
| `days_left` | Giorni rimanenti, negativo una volta scaduta |
| `overdue` | `true` non appena `days_left` diventa negativo |
| `reef_role` | `maint_<chiave_attività>`, il marcatore stabile usato per scoprire le attività |

> [!TIP]
> È `reef_role` a rendere il tutto estensibile: la card e il blueprint degli
> avvisi scoprono le attività cercando questo attributo. Un'attività aggiunta in
> una versione futura dell'integrazione compare in entrambi senza alcun
> aggiornamento da parte loro.

## Intervalli

Gli intervalli predefiniti seguono le indicazioni di Red Sea, prendendo la
mediana dell'intervallo pubblicato. Ogni attività definisce anche un minimo e un
massimo, imposti dall'entità `number`: puoi adattare un intervallo al carico
della tua vasca, ma non impostare un valore assurdo.

Gli intervalli sono mostrati nell'unità che ha senso per l'attività (settimane
per un venturi, mesi per un rotore) e memorizzati internamente in giorni, quindi
cambiare unità non perde mai precisione.

## Persistenza

Date e intervalli sono salvati da Home Assistant in
`.storage/redsea_maintenance_<entry_id>`, un file per voce di configurazione.
Sopravvivono a riavvii, ricaricamenti dell'integrazione e riavvii degli
apparecchi, e **non vengono mai inviati al cloud Red Sea**. Rimuovendo la voce di
configurazione si rimuove anche il file.

## La vista manutenzione di ha-reef-card

La card companion [ha-reef-card](https://github.com/Elwinmage/ha-reef-card)
raccoglie tutte le attività dell'impianto in una vista dedicata, come se la
manutenzione fosse un dispositivo a sé: una barra di avanzamento per attività,
colorata in base al tempo rimanente, ordinabile per apparecchio o per scadenza,
con un pulsante per segnare l'attività come eseguita, una campanella per
silenziarla e un cursore in linea per cambiarne l'intervallo.

<p align="center">
<img src="../img/maintenance_task.png" alt="Attività di manutenzione in ha-reef-card">
</p>

## Notifiche: il blueprint degli avvisi

L'integrazione non notifica da sola, ed è voluto: chi avvisare, quando e come
spetta a te. Delle attività scadute, calibrazioni comprese, e degli apparecchi
irraggiungibili avvisa il blueprint
[Reef maintenance watch](https://github.com/Elwinmage/ha-reef-blueprints),
comune a tutto l'ecosistema. Il blueprint **ReefBeat watch** fornito con
l'integrazione copre ciò che è proprio degli apparecchi Red Sea: le modalità
anomale, i problemi segnalati dagli apparecchi, i loro messaggi di avviso, le
batterie scariche e l'avanzamento impazzito.

### Installazione

Clicca il pulsante qui sotto e conferma l'importazione in Home Assistant:

[![Apri la tua istanza di Home Assistant e mostra la finestra di importazione del blueprint.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FElwinmage%2Fha-reefbeat-component%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fredsea_alerts.en.yaml)

È disponibile anche una versione francese,
[`redsea_alerts.fr.yaml`](https://github.com/Elwinmage/ha-reefbeat-component/blob/main/blueprints/automation/redsea_alerts.fr.yaml).
In alternativa copia il file in
`config/blueprints/automation/redsea_alerts/` e ricarica le automazioni.

Crea poi un'automazione a partire dal blueprint:
*Impostazioni → Automazioni e scene → Crea automazione → Usa un blueprint →
ReefBeat watch (redsea)*.

### Configurazione

Vanno compilati solo i destinatari:

| Sezione | Ruolo |
| ------- | ----- |
| **Destinatari delle notifiche** | I destinatari: entità notify — un telefono, un gruppo di notifica creato come aiutante, qualsiasi altra entità notify — e, indicate per nome, azioni notify come un gruppo di `configuration.yaml`. Mettete i telefoni in un gruppo: quando cambiate telefono modificate il gruppo, non le automazioni. Un telefono viene sempre raggiunto tramite la sua azione `notify.mobile_app_*`, risolta automaticamente, così un nuovo avviso sostituisce il precedente. Il vecchio selettore di dispositivi funziona ancora ma è obsoleto. Si può indicare un canale di notifica Android (`ReefBeat` di default). |
| **Modalità anomala** | Avvisa quando la modalità di un apparecchio non è una delle modalità normali, un elenco che puoi modificare: un blocco, una perdita, una fine rotolo e ogni modalità che l'elenco non conosce. Un apparecchio spento viene segnalato solo dopo un ritardo (5 minuti di default), così un ciclo di alimentazione o un breve intervento non fanno scattare nulla. |
| **Problema segnalato da un apparecchio** | Avvisa per ogni sensore di problema dell'integrazione che è attivo — perdita, pompa o sonda mancante, testa da ricalibrare, guasto dell'ATO, allarme di regolazione… —, cioè gli allarmi che l'allarme comune di ha-reef-card raccoglie. Un sensore attivo nell'uso normale può essere escluso da solo. |
| **Messaggio di avviso dell'apparecchio** | Inoltra il messaggio di avviso con cui un apparecchio risponde a un comando, una volta, al suo arrivo. |
| **Batteria scarica** | Senza sorprese. |
| **Avanzamento impazzito (RSMAT)** | Avvisa quando un ReefMat svolge più tappeto nella finestra di osservazione di quanto la soglia consenta. Il messaggio porta i centimetri svolti e la finestra: prima di sospettare del tappeto, guarda cosa trattiene l'acqua sotto il rotolo. |

Ogni sezione si disattiva in modo indipendente e ha una propria **lista di
esclusione**: un apparecchio in prova non ti sommerge di avvisi mentre gli altri
restano sorvegliati. L'automazione gira su un ciclo di 5 minuti e tiene conto
degli apparecchi aggiunti o rimossi dall'integrazione al ciclo successivo, senza
modificare nulla.

> [!NOTE]
> Il blueprint sorveglia **tutti** i dispositivi dell'integrazione e i loro
> sottodispositivi. Non c'è nulla da dichiarare quando aggiungi un nuovo
> apparecchio ReefBeat.

---

[← Torna alla pagina principale](README.it.md)
