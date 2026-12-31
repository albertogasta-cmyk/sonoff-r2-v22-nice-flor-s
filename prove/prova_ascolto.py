"""Prova ascolta.py con una scheda finta in memoria. Serve pyserial."""
import os
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import ascolta  # noqa: E402

NORMALE = b"\x00\x8c\r\n ets Jan  8 2013,rst cause:1, boot mode:(3,6)\r\n\r\nload 0x4010f000"
PROGR = b"\r\n ets Jan  8 2013,rst cause:1, boot mode:(1,6)\r\n"

assert ascolta.spiega(NORMALE)[0] == "normale"
assert ascolta.spiega(PROGR)[0] == "programmazione"
assert ascolta.spiega(b"boot mode:(7,") [0] == "altro"
assert ascolta.spiega(b"\x00" * 10)[0] == "zeri"
assert ascolta.spiega(bytes(range(128, 200)))[0] == "strani"
assert ascolta.spiega(b"") is None and ascolta.spiega(b"ciao") is None



class SchedaFinta:
    """Si comporta come serial.Serial: read() aspetta al massimo 0,2 s."""
    def __init__(self, eco=False):
        self.coda, self.eco, self.staccata = bytearray(), eco, False
    @property
    def in_waiting(self): return len(self.coda)
    def read(self, n):
        fine = time.monotonic() + 0.2
        while not self.coda and time.monotonic() < fine:
            if self.staccata: raise ascolta.serial.SerialException("Device not configured")
            time.sleep(0.01)
        r = bytes(self.coda[:n]); del self.coda[:n]
        return r
    def write(self, d):
        if self.eco: self.coda += d
    def flush(self): pass
    def reset_input_buffer(self): self.coda.clear()


registro = tempfile.NamedTemporaryFile(delete=False).name
out = ascolta.Uscita(registro)
s, errore = SchedaFinta(), []


def lavora():
    try:
        ascolta.ascolta(s, out)
    except ascolta.serial.SerialException as e:
        errore.append(e)


# Due accensioni, con la riga importante spezzata a meta', poi l'FT232 viene staccato.
t = threading.Thread(target=lavora)
t.start()
s.coda += NORMALE[:35]; time.sleep(0.3); s.coda += NORMALE[35:]
time.sleep(1.9)
s.coda += PROGR; time.sleep(0.5)
s.staccata = True; t.join(3)
assert not t.is_alive() and len(errore) == 1
testo = open(registro, encoding="utf-8").read()
assert testo.count(">>> LA SCHEDA PARLA") == 1, testo
assert testo.count(">>> MODALITA' PROGRAMMAZIONE") == 1, testo

def giri(n):
    volte = iter(range(n))
    return lambda: next(volte, None) is None


assert ascolta.prova_cavi(SchedaFinta(), out, giri(2), 0) is False
cavi = SchedaFinta()  # il contatto riesce mentre la prova e' in corso
threading.Timer(0.8, lambda: setattr(cavi, "eco", True)).start()
assert ascolta.prova_cavi(cavi, out, giri(5), 0.1) is True
os.unlink(registro)

# Salvataggio: si ferma da solo in programmazione e accetta solo una copia intera.
s = SchedaFinta(); s.coda += NORMALE
threading.Timer(2.0, lambda: s.coda.extend(PROGR)).start()
out = ascolta.Uscita(os.devnull)
assert ascolta.ascolta(s, out, fermati_in_programmazione=True) is True
with tempfile.TemporaryDirectory() as d:
    dest = os.path.join(d, "o.bin")

    def finto(contenuto, codice=0):
        def esegui(cmd):
            assert "read-flash" in cmd and not any("write" in x or "erase" in x for x in cmd)
            open(cmd[-1], "wb").write(contenuto)
            return codice
        return esegui
    intera = b"\xe9" + bytes(ascolta.GRANDEZZA - 1)
    assert not ascolta.salva_originale("p", out, finto(intera, 2), dest) and not os.path.exists(dest)
    assert not ascolta.salva_originale("p", out, finto(intera[:-1]), dest) and not os.path.exists(dest)
    assert ascolta.salva_originale("p", out, finto(intera), dest) and ascolta.valido(dest)
print("ascolto: tutto a posto")
