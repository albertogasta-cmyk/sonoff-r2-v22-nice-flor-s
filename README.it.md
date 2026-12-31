# SONOFF RF Bridge R2 V2.2 come telecomando Nice

🇬🇧 [English version](README.md)

Trasforma un SONOFF RF Bridge R2 **V2.2** in un telecomando autonomo per motori **Nice Flor-S / Era** a codice variabile: fino a 4 tende, comandate da una pagina web, dal terminale o da un SONOFF iHost. **Senza saldature**, senza cloud e senza computer sempre accesi.

La V2.2 è una scheda scomoda: il suo chip radio (OB38S003, "U1") capisce solo codici fissi semplici. Qui U1 riceve il firmware libero *passthrough*, così il chip Wi-Fi comanda direttamente la radio. U1 si scrive con un comune adattatore USB **FT232** invece che con un programmatore dedicato.

```
iHost / pagina web / terminale  →  Wi-Fi  →  ESP8285 (ESPHome)  →  U1 (passthrough)  →  433 MHz  →  motore Nice
```

Non è un telecomando universale: è realizzato solo il Nice Flor-S. Però, una volta che U1 è un passthrough, la stessa scheda può fare da base per altri protocolli a 433 MHz.

## Da leggere prima

- **Il firmware di fabbrica di U1 si perde per sempre.** Il chip è protetto dalla lettura, quindi non si può farne una copia. La scheda non funzionerà più con l'app eWeLink.
- **L'ordine conta.** Col passthrough la radio trasmette finché GPIO1 è alto. Carica `ascolto.yaml` sul chip Wi-Fi **prima** di scrivere U1, e non caricare mai un programma che usa GPIO1 come seriale.
- **Non tenere mai premuto STOP su un motore già abbinato**: su molti Era apre la programmazione dei finecorsa. `tende.py abbina` si rifiuta di farlo.
- Una tenda in movimento può fare male. Guardala mentre provi. Usa il progetto solo su motori tuoi.
- Lo fai a tuo rischio. Nessuna affiliazione con Nice o SONOFF.

## Cosa è stato provato

| | |
|---|---|
| Scheda | RF Bridge R2 V2.2, con scritto "433RFBRIGE R2 V2.2 2021.01.19" |
| Telecomando originale | Nice Era P6 (6 canali più gruppo) |
| Motori | 4 tende Nice, tutte abbinate e funzionanti (modello esatto ignoto) |
| iHost | eWeLink CUBE 2.16.0, API locale v2 |
| Software | ESPHome 2026.12.3, macOS su Apple Silicon |

Questa è una copia ripulita di quello che gira in casa mia. Supera tutte le prove e si compila, ma questa versione precisa non è ancora stata caricata su una scheda. Gli strumenti Python sono solo per macOS.

## Cosa serve

- La scheda e un adattatore FT232R impostato su **3,3 V** (controllalo col tester: 5 V può bruciare i chip).
- 4 cavetti con il pin. Li tiene fermi nei fori un elastico.
- Un cavo micro-USB: la scheda prende corrente sempre da lì, **mai** dall'FT232.

## Dove sono le cose

![La scheda, con le parti nominate in questa guida](docs/board.jpg)

| Passo | Fili dell'FT232 su | Micro-USB |
|---|---|---|
| 2. Chip Wi-Fi (U2) | **J2**, 3 fili | Corrente, con S1 premuto mentre la inserisci |
| 3. Chip radio (U1) | **J3**, 4 fili | Corrente, da staccare e riattaccare quando richiesto |
| Da 4 a 7 | nessuno | Corrente |

Il ponticello dell'FT232 deve unire `3V3` e `VCC`, come nelle foto qui sotto. Il tuo può avere i pin in un altro ordine: segui i nomi stampati.

## 1. Preparare il computer

```bash
brew install libusb
python3 -m venv ~/esphome && ~/esphome/bin/pip install esphome==2026.12.3
scheda/scarica_tabelle.sh
python3 prepara.py
```

Scrivi il tuo Wi-Fi a 2,4 GHz in `scheda/secrets.yaml`. **Tieni privato quel file**: contiene l'identità del telecomando. Poi lancia le prove: `prove/esegui.sh`.

## 2. Caricare il programma di ascolto sul chip Wi-Fi

![FT232 collegato a J2, pulsante S1 e micro-USB](docs/step2-j2-wifi-chip.jpg)

Fili su **J2**: GND→GND, TXD dell'FT232→RX, RXD dell'FT232→TX. Lascia scollegato 3V3.

Dal vero era così, con un elastico a tenere fermi i pin:

<img src="docs/j2-wiring.jpg" alt="Fili su J2 tenuti da un elastico" width="420">

1. Salva il firmware originale. Avvia questo, poi collega la micro-USB **tenendo premuto il pulsante S1**:

```bash
~/esphome/bin/python ascolta.py --salva
```

2. Stacca, ricollega col pulsante premuto e carica il nuovo programma:

```bash
cd scheda && ~/esphome/bin/esphome run ascolto.yaml --device /dev/cu.usbserial-XXXX
```

3. Togli i fili da J2 e riavvia la scheda. Dalle un IP fisso nel router e scrivilo in `config.json`. La pagina web a quell'indirizzo deve aprirsi (utente e password sono in `secrets.yaml`).

Da qui in poi aggiorna solo via Wi-Fi.

## 3. Scrivere il passthrough in U1

![FT232 collegato a J3](docs/step3-j3-radio-chip.jpg)

Prima togli i fili da J2. Fili su **J3**: CTS→3V3, TXD→SDA, RXD→SCL, GND→GND. CTS è un ingresso: sente soltanto quando la scheda è accesa. **Non** collegare il pin `VCC` dell'FT232.

Ogni programma dice quando staccare e riattaccare la micro-USB. I primi due leggono soltanto:

```bash
sudo python3 identifica_u1.py
```

```bash
sudo python3 scrivi_u1.py
```

Se riescono entrambi, questo **cancella per sempre il firmware di fabbrica** e scrive il nuovo, poi rilegge ogni byte:

```bash
sudo python3 scrivi_u1.py --cancella-e-scrivi
```

Se si ferma a metà, usa `--continua`: non cancella mai, e scrive solo se U1 è vuoto.

## 4. Leggere il telecomando

Togli tutti i fili dell'FT232: da qui in poi alla scheda basta il cavo micro-USB.

```bash
python3 ascolta_telecomando.py
```

Premi tre volte un tasto sul **canale 1**. Il seriale deve restare uguale e il contatore deve salire. Copia il seriale in `seriale_1` dentro `secrets.yaml`. La scheda lo usa solo per riconoscere il tuo telecomando e per **rifiutarsi di trasmettere con quello**: ha un seriale tutto suo, così i due non si disturbano.

## 5. Caricare il programma definitivo

In `scheda/tapparella.yaml` imposta:

- `ihost`: l'indirizzo del tuo iHost, se ne hai uno;
- `alzata_chiusa`: `"true"` se per te tenda alzata vuol dire *chiusa* (come in casa mia), `"false"` per una tapparella normale.

```bash
cd scheda && ~/esphome/bin/esphome run tapparella.yaml --device IP_SCHEDA
```

Prima degli aggiornamenti **successivi** controlla che il nuovo programma ci stia accanto a quello installato: `prove/controlla_spazio.py`.

## 6. Abbinare, una tenda alla volta

Porta la tenda a metà corsa col telecomando originale, poi segui le istruzioni a schermo:

```bash
python3 tende.py abbina 1
```

È la procedura Nice "Modo I": nuovo telecomando tenuto premuto, vecchio 3 pressioni, nuovo una volta. Il motore conferma con 3 movimenti. Fino ad allora la scheda non manda comandi a quella tenda. **Dopo l'abbinamento non perdere e non cambiare `seriale_proprio`.**

## 7. Collegare l'iHost

Premi *Collega all'iHost* nella pagina web della scheda, conferma nella pagina dell'iHost, poi premilo di nuovo. Le tende compaiono tra i dispositivi.

## Uso quotidiano

```bash
python3 tende.py                    # stato completo
python3 tende.py su 1               # alza la 1 (anche giu e stop)
python3 tende.py vai 1 40           # va al 40%
python3 tende.py tempi 1 34.8 30.7  # tempi di corsa, su e giù
python3 tende.py ascolta 10         # ascolta il telecomando originale per 10 minuti
```

## Limiti

- **La posizione è stimata** dal tempo di corsa: i motori non rispondono. Se usi il telecomando originale resta sbagliata fino alla prossima corsa completa.
- "Inviato" vuol dire trasmesso, non che la tenda si sia mossa.
- I contatori stanno nella memoria della scheda. Se si perde, usa `tende.py riattiva N CODICE` con un codice più alto dell'ultimo usato.

## Crediti e licenza

[Apache-2.0](LICENSE). Si basa su [NiceFlor-ESPHome](https://github.com/anael-root/NiceFlor-ESPHome) e [RF-Bridge-OB38S003](https://github.com/mightymos/RF-Bridge-OB38S003), con la documentazione di [OnbrightFlasher](https://github.com/mightymos/OnbrightFlasher) e [Flipper Zero](https://github.com/flipperdevices/flipperzero-firmware). Dettagli in [NOTICE](NOTICE).
