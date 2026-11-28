[← Torna alla pagina principale](README.it.md)

# ReefMat:
- Interruttore di avanzamento automatico (abilita/disabilita)
- Avanzamento programmato
- Valore di avanzamento personalizzato: permette di scegliere l'entità dell'avanzamento del rotolo
- Avanzamento manuale
- Cambiare il rotolo.
>[!TIP]
> Per un rotolo nuovo completo, imposta il "diametro del rotolo" al minimo (4,0 cm). La dimensione verrà adattata in base alla tua versione di RSMAT. Per un rotolo parzialmente usato, inserisci il valore in cm.
- Due parametri nascosti: modello e posizione, se hai bisogno di riconfigurare il tuo RSMAT
<p align="center">
<img src="../img/rsmat_ctr.png" alt="Image">
<img src="../img/rsmat_sensors.png" alt="Image">
<img src="../img/rsmat_diag.png" alt="Image">
</p>

### Sorveglianza dell'avanzamento impazzito

Un tappeto che svolge molto più del solito è raramente un tappeto sporco: il
rotolo corre dietro a un'acqua che non riesce a smaltire — un sacchetto di
carbone attivo intasato sotto il rotolo, un ritorno ostruito, una calza
accanto. L'apparecchio vede solo l'acqua salire sopra il tappeto e continua ad
avanzare: un rotolo intero può andarsene in qualche ora senza che la causa
vera venga toccata.

Un sensore di problema **Avanzamento impazzito** lo sorveglia: si accende
appena sono stati svolti più di **Soglia di avanzamento** cm negli ultimi
minuti della **Finestra di osservazione**. **Consumo recente** è ciò che quella
finestra ha misurato, e i due sensori portano la misura nei loro attributi
(`recent_usage`, `window_minutes`, `measured_span_minutes`, `samples`,
`threshold`).

| Impostazione | Predefinito | Intervallo |
| ------------ | ----------- | ---------- |
| Soglia di avanzamento | 5 cm | 0 – 100 cm (0: sorveglianza spenta) |
| Finestra di osservazione | 20 min | 10 – 180 min |

>[!TIP]
> Lascia almeno due letture nella finestra (un RSMAT viene letto ogni 5 min), e
> alza la soglia se una pasturazione abbondante la fa scattare. Nello storico da
> cui è nata questa sorveglianza, un tappeto sano ha svolto al massimo 3,7 cm in
> 20 min, e un tappeto impazzito dietro un carbone intasato da 20 a 30 cm.

Essendo un sensore di problema, si unisce all'allarme comune della card reef ed
è notificato come qualsiasi altro allarme. La sua finestra vive in memoria: un
riavvio di Home Assistant, un rotolo nuovo o un apparecchio che non risponde
più la fanno ripartire, e si riempie in una finestra.

### Attività di manutenzione
| Attività | Predefinito | Intervallo |
| -------- | ----------- | ---------- |
| Sostituire il carbone attivo | 25 giorni | 2 – 5 settimane |

Vedi la sezione [Manutenzione](maintenance.it.md#manutenzione).

---

[← Torna alla pagina principale](README.it.md)
