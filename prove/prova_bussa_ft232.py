"""bussa_ft232.py contro un FT232R e un U1 finti, campione per campione."""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import bussa_ft232 as b  # noqa: E402

COMANDI_AMMESSI = {0x00, 0x03, 0x09, 0x0B}  # azzera, velocita', latenza, modalita' dei piedini


class U1:
    """Dispositivo I2C che risponde solo ad alcuni indirizzi e registra ogni byte passato sul filo."""
    def __init__(self, risponde=()):
        self.risponde, self.visti, self.ack = set(risponde), [], False
        self.d = self.c = True
        self.dentro, self.n, self.byte, self.quanti = False, 0, 0, 0

    def linee(self, d, c):
        if self.c and c and self.d != d:
            self.dentro, self.n, self.byte, self.quanti = not d, 0, 0, 0
        elif self.dentro and c and not self.c:
            if self.n < 8:
                self.byte = self.byte << 1 | d
            self.n += 1
        elif self.dentro and not c and self.c:
            if self.n == 8:
                self.quanti += 1
                self.visti.append(self.byte)
                self.ack = self.quanti == 1 and not self.byte & 1 and self.byte >> 1 in self.risponde
            elif self.n == 9:
                self.ack, self.n, self.byte = False, 0, 0
        self.d, self.c = d, c


class FT232:
    """Bit-bang sincrono: ogni byte scritto ne restituisce uno, letto PRIMA di applicarlo."""
    def __init__(self, u1, corto=False):
        self.u1, self.corto, self.maschera, self.uscita, self.coda = u1, corto, 0, 0, bytearray()
        self.scontri = 0

    def stato(self):
        v = 0
        for bit in (b.SDA, b.SCL):
            if not self.maschera & bit or self.uscita & bit:  # libero = alto, per la resistenza interna
                v |= bit
        if self.u1.ack:
            self.scontri += bool(self.maschera & b.SDA and self.uscita & b.SDA)  # due uscite contrapposte
            v &= ~b.SDA
        return (v & ~b.SDA if self.corto else v) | b.CORRENTE

    def applica(self):
        v = self.stato()
        self.u1.linee(bool(v & b.SDA), bool(v & b.SCL))

    def comando(self, r, v):
        assert r in COMANDI_AMMESSI, hex(r)
        if r == 0x0B:
            assert v >> 8 in (0, 4)
            self.maschera = v & 0xFF
            self.applica()

    def piedini(self):
        return self.stato()

    def scrivi(self, dati):
        assert len(dati) <= 128
        for x in dati:
            self.coda.append(self.stato())
            self.uscita = x
            self.applica()

    def leggi(self):
        r = bytes(self.coda[:62])
        del self.coda[:62]
        return r


def prova(risponde=(), corto=False, giri=1):
    ft = FT232(U1(risponde), corto)
    t = iter([0.0] + [0.0] * giri + [0.25] + [99.0] * 5)
    e = b.bussa(b.Fili(ft), 3.0, lambda: next(t))
    assert ft.maschera == b.INGRESSI, "alla fine i piedini devono tornare liberi"
    return ft, e


ft, e = prova((0x7E, 0x7C, 0x7D, 0x2D))
assert "U1 RISPONDE" in b.giudizio(e) and e["prove"] == 1 and e["quando"] == [250], e
# Sul filo sono passati solo indirizzi in scrittura, uno per messaggio: nessun byte di comando.
assert ft.u1.visti == [x << 1 for x in (0x7E, 0x7C, 0x7D, 0x2D, 0x50)], ft.u1.visti
assert ft.scontri == 0, "FT232 e U1 non devono mai spingere uno contro l'altro"
ft, e = prova()
assert b.giudizio(e) == "Nessuna risposta." and e["prove"] % 10 == 0 and not e["quando"]
assert set(ft.u1.visti) == {0x7E << 1, 0x7C << 1}
assert "U1 RISPONDE" in b.giudizio(prova((0x7C,))[1])  # come il chip vero: 7D e 2D tacciono
assert "FINTE" in b.giudizio(prova(corto=True)[1])


class Ballerino(FT232):
    """Alla prima apertura sparisce mentre si legge, alla seconda l'utente preme Ctrl+C."""
    aperture = 0

    def __init__(self):
        super().__init__(U1())
        Ballerino.aperture += 1
        self.letture = 0

    def piedini(self):
        self.letture += 1
        if self.letture > 3:
            raise OSError("LIBUSB_ERROR_PIPE") if Ballerino.aperture == 1 else KeyboardInterrupt
        return super().piedini()

    def comando(self, r, v):
        if self.letture > 3:
            raise OSError("LIBUSB_ERROR_OTHER")
        super().comando(r, v)

    def chiudi(self):
        pass


righe = []
assert b.main(Ballerino, righe.append, 0) == 0 and Ballerino.aperture == 2
assert "perso" in "".join(righe) and righe[-1] == "Fine."
print("bussa con FT232: tutto a posto")
