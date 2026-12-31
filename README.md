# SONOFF RF Bridge R2 V2.2 as a Nice remote control

🇮🇹 [Versione italiana](README.it.md)

Turns a SONOFF RF Bridge R2 **V2.2** into a stand-alone remote for **Nice Flor-S / Era** rolling-code motors: up to 4 blinds, controlled from a web page, the terminal or a SONOFF iHost. **No soldering**, no cloud and no extra computer left running.

The V2.2 board is awkward: its radio chip (OB38S003, "U1") understands only simple fixed codes. Here U1 gets the open source *passthrough* firmware, so the Wi-Fi chip drives the radio directly. U1 is flashed with an ordinary **FT232** USB adapter instead of a dedicated programmer.

```
iHost / web page / terminal  →  Wi-Fi  →  ESP8285 (ESPHome)  →  U1 (passthrough)  →  433 MHz  →  Nice motor
```

It is not a universal remote: only Nice Flor-S is implemented. Once U1 is a passthrough, though, the same board can be a base for other 433 MHz protocols.

## Read this first

- **The factory firmware of U1 is lost forever.** The chip is read-protected, so no backup is possible. The board will no longer work with the eWeLink app.
- **Order matters.** With the passthrough, the radio transmits for as long as GPIO1 is high. Load `ascolto.yaml` on the Wi-Fi chip **before** writing U1, and never load a program that uses GPIO1 as a serial port.
- **Never hold STOP on a motor that is already paired**: on many Era motors it opens the limit-switch programming. `tende.py abbina` refuses to do it.
- Moving blinds can hurt people. Watch them while you test. Use this only on motors you own.
- You do this at your own risk. No affiliation with Nice or SONOFF.

## What was tested

| | |
|---|---|
| Board | RF Bridge R2 V2.2, printed "433RFBRIGE R2 V2.2 2021.01.19" |
| Original remote | Nice Era P6 (6 channels plus group) |
| Motors | 4 Nice blinds, all paired and working (exact model unknown) |
| iHost | eWeLink CUBE 2.16.0, local API v2 |
| Software | ESPHome 2026.12.3, macOS on Apple Silicon |

This repository is a cleaned-up copy of what runs in my home. It passes all its tests and compiles, but this exact version has not been loaded on a board yet. Python tools are macOS only. Code comments and messages are in Italian.

## What you need

- The board, and an FT232R adapter set to **3.3 V** (check it with a multimeter: 5 V can kill the chips).
- 4 jumper wires with pins. A rubber band holds them in the holes.
- A micro-USB cable: the board always takes its power from there, **never** from the FT232.

## Where things are

![The board, with the parts named in this guide](docs/board.jpg)

| Step | FT232 wires on | Micro-USB |
|---|---|---|
| 2. Wi-Fi chip (U2) | **J2**, 3 wires | Power, with S1 held when plugging in |
| 3. Radio chip (U1) | **J3**, 4 wires | Power, unplug and plug when told |
| 4 to 7 | none | Power |

The FT232 jumper must join `3V3` and `VCC`, as in the pictures below. Your adapter may have the pins in another order: go by the printed names.

## 1. Prepare the computer

```bash
brew install libusb
python3 -m venv ~/esphome && ~/esphome/bin/pip install esphome==2026.12.3
scheda/scarica_tabelle.sh
python3 prepara.py
```

Write your 2.4 GHz Wi-Fi in `scheda/secrets.yaml`. **Keep that file private**: it holds the identity of your remote. Then run the tests: `prove/esegui.sh`.

## 2. Load the listening program on the Wi-Fi chip

![FT232 wired to J2, S1 button and micro-USB](docs/step2-j2-wifi-chip.jpg)

Wires on **J2**: GND→GND, FT232 TXD→RX, FT232 RXD→TX. Leave 3V3 unconnected.

This is how it looked for real, with a rubber band holding the pins:

<img src="docs/j2-wiring.jpg" alt="J2 wiring held by a rubber band" width="420">

1. Save the original firmware. Start this, then plug the micro-USB **while holding the S1 button**:

```bash
~/esphome/bin/python ascolta.py --salva
```

2. Unplug, plug again with the button held, then load the new program:

```bash
cd scheda && ~/esphome/bin/esphome run ascolto.yaml --device /dev/cu.usbserial-XXXX
```

3. Remove the J2 wires and restart the board. Give it a fixed IP address in your router and write it in `config.json`. The web page at that address must open (user and password are in `secrets.yaml`).

From now on, update over Wi-Fi only.

## 3. Write the passthrough firmware on U1

![FT232 wired to J3](docs/step3-j3-radio-chip.jpg)

Remove the J2 wires first. Wires on **J3**: CTS→3V3, TXD→SDA, RXD→SCL, GND→GND. CTS is an input: it only senses when the board is powered. Do **not** connect the FT232 `VCC` pin.

Each program tells you when to unplug and plug the micro-USB. The first two only read:

```bash
sudo python3 identifica_u1.py
```

```bash
sudo python3 scrivi_u1.py
```

If both succeed, this one **erases the factory firmware for good** and writes the new one, then reads back every byte:

```bash
sudo python3 scrivi_u1.py --cancella-e-scrivi
```

If it stops halfway, use `--continua`: it never erases, and writes only if U1 is empty.

## 4. Read your remote

Remove all the FT232 wires: from here on the board only needs the micro-USB cable.

```bash
python3 ascolta_telecomando.py
```

Press a key on **channel 1** three times. The serial must stay the same and the counter must go up. Copy the serial into `seriale_1` in `secrets.yaml`. The board uses it only to recognise your remote and to **refuse to transmit with it**: it has its own serial, so the two never disturb each other.

## 5. Load the final program

In `scheda/tapparella.yaml` set:

- `ihost`: the address of your iHost, if you have one;
- `alzata_chiusa`: `"true"` if a raised blind means *closed* (as in my home), `"false"` for ordinary shutters.

```bash
cd scheda && ~/esphome/bin/esphome run tapparella.yaml --device BOARD_IP
```

Before **later** updates, check that the new program fits next to the installed one: `prove/controlla_spazio.py`.

## 6. Pair, one blind at a time

Bring the blind to half way with the original remote, then follow the instructions on screen:

```bash
python3 tende.py abbina 1
```

It is the Nice "Mode I" procedure: new remote held, old remote 3 presses, new remote once. The motor confirms with 3 movements. Until then the board sends no commands to that blind. **Do not lose or change `seriale_proprio` after pairing.**

## 7. Connect the iHost

Press *Collega all'iHost* on the board web page, approve the request on the iHost page, then press it again. The blinds appear as curtains.

## Everyday use

```bash
python3 tende.py                    # full status
python3 tende.py su 1               # raise 1 (giu = lower, stop)
python3 tende.py vai 1 40           # move to 40%
python3 tende.py tempi 1 34.8 30.7  # travel times, up and down
python3 tende.py ascolta 10         # listen to the original remote for 10 minutes
```

## Limits

- **The position is an estimate** based on travel time: the motors do not answer. If you use the original remote it goes out of step until the next full run.
- "Sent" means transmitted, not that the blind moved.
- Counters live in the board memory. If it is lost, use `tende.py riattiva N CODE` with a code higher than the last one used.

## Credits and license

[Apache-2.0](LICENSE). Built on [NiceFlor-ESPHome](https://github.com/anael-root/NiceFlor-ESPHome) and [RF-Bridge-OB38S003](https://github.com/mightymos/RF-Bridge-OB38S003), with documentation from [OnbrightFlasher](https://github.com/mightymos/OnbrightFlasher) and [Flipper Zero](https://github.com/flipperdevices/flipperzero-firmware). Details in [NOTICE](NOTICE).
