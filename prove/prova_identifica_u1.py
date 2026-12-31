"""identifica_u1.py contro un FT232R e un U1 finti, che si comporta come quello vero: 7D e 2D tacciono."""
import prova_bussa_ft232 as p
import identifica_u1 as i


class U1(p.U1):
    AGGANCIO = [0x7C << 1, 0x7D << 1, 0x2D << 1, 0x7E << 1 | 1]

    def __init__(self, sordo=0, protetto=False, tipo=0x0A):
        super().__init__()
        self.sordo, self.protetto, self.tipo = sordo, protetto, tipo
        self.leggo = self.leggera = self.sentito = False

    def linee(self, d, c):
        if self.c and c and self.d != d:
            self.dentro, self.n, self.byte, self.quanti = not d, 0, 0, 0
            self.leggo = self.leggera = self.ack = False
        elif self.dentro and c and not self.c:
            if self.n < 8 and not self.leggo:
                self.byte = self.byte << 1 | d
            if self.n == 8 and self.quanti == 1 and not self.ack and not d:
                self.sentito = False  # risposta di un altro chip: l'aggancio salta
            self.n += 1
        elif self.dentro and not c and self.c:
            if self.n == 9:
                self.n = self.byte = 0
                self.leggo, self.leggera = self.leggera, False
                self.ack = self.leggo and not self.tipo >> 7 & 1
            elif self.leggo:
                self.ack = self.n < 8 and not self.tipo >> 7 - self.n & 1
            elif self.n == 8:
                self.quanti += 1
                self.visti.append(self.byte)
                self.ack = self.risposta(self.byte)
                self.leggera = self.leggera and self.ack  # chi rifiuta la lettura non trasmette
        self.d, self.c = d, c

    def risposta(self, v):
        if self.quanti > 1:
            return True
        self.leggera = bool(v & 1)
        if v >> 1 == 0x7C:
            self.sordo -= 1
            self.sentito = self.sordo < 0
            return self.sentito
        testo = self.visti
        pronto = self.sentito and any(testo[k:k + 4] == self.AGGANCIO for k in range(len(testo)))
        return pronto and (v == (0x7F << 1 | 1) or v >> 1 == 0x7E and (v & 1 or not self.protetto))


def orologio(primi=5):
    t = iter([0.0] * primi + [0.009] * 3 + [99.0] * 9)
    return lambda: next(t)


def prova(modo, **come):
    ft = p.FT232(U1(**come))
    fili = i.Fili(ft)
    nota, g = i.aggancia(fili, modo, 3.0, orologio()), None
    if nota:
        letture, finta = i.identifica(fili, lambda s: None)
        g = i.giudizio(letture, finta)
        assert ft.u1.visti[-1] == 0xA0
    fili.libera()
    assert ft.maschera == 0 and ft.scontri == 0, "FT232 e U1 non devono mai spingere uno contro l'altro"
    comandi = [v for v in ft.u1.visti if v not in U1.AGGANCIO + [0xFC, 0xFF, 0xA0]]
    assert comandi in ([], [0x09, 0x00] * 3), comandi  # mai altro che "leggi configurazione 0"
    return nota, g


for modo in ("veloce", "lento"):
    for sordo in (0, 2):
        nota, g = prova(modo, sordo=sordo)
        assert "IDENTIFICATO" in g and "risposta vera; 7E S, letto 0x0A" in nota, (modo, nota, g)
    assert "IDENTIFICATO" in prova(modo, protetto=True)[1]
    assert "non e' quella attesa" in prova(modo, tipo=0x55)[1]
    assert prova(modo, sordo=10**6) == (None, None)

# SDA tenuta bassa: non va scambiata per una risposta
assert "BLOCCATA" in i.aggancia(i.Fili(p.FT232(U1(sordo=10**6), corto=True)), "lento", 3.0, orologio())

# Il chip finto deve saper fallire come quello vero: con SDA bassa al posto delle risposte non si aggancia.
ft = p.FT232(U1())
stati, fili = [], i.Fili(ft)
assert fili.bussa_vero()
fili._stop()
for a in (0x7D, 0x2D):
    stati += i.INIZIO + i.bit(a << 1) + [0, i.SCL, 0] + i.FINE
fili._veloce(stati)
assert fili.leggi(0x7E)[0] is False
print("identifica U1: tutto a posto")
