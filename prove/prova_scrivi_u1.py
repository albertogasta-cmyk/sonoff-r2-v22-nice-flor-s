"""scrivi_u1.py contro un FT232R e un U1 finti: memoria vera (un bit si puo' solo spegnere),
protezione, SCL tenuto basso mentre lavora, e guasti."""
from itertools import cycle

import prova_identifica_u1 as q
import scrivi_u1 as s
from bussa_ft232 import SCL, SDA


class U1(q.U1):
    def __init__(self, protetto=True, scritture_perse=(), cancella=True, stato=None, dopo=0xFC, resti=None):
        super().__init__()
        self.bloccato, self.cancella, self.stato_finto = protetto, cancella, stato
        self.flash = bytearray(b"\x42" * s.MEMORIA) if protetto else bytearray(b"\xff" * s.MEMORIA)
        self.conf = bytearray(b"\x0a" + b"\xff" * 63)
        self.cmd, self.ind, self.ferma, self.prossima, self.agganciato = [], 0, 0, 0, False
        self.dopo, self.resti = dopo, resti or {}
        for a, v in self.resti.items():
            self.flash[a] = v
        self.perse, self.cancellazioni, self.scritture = set(scritture_perse), 0, 0

    def linee(self, d, c):
        if self.c and not c and self.n == 9 and self.prossima:
            self.ferma, self.prossima = self.prossima, 0
        super().linee(d, c)

    def risposta(self, v):
        if self.quanti == 1:
            self.ind = v
            if not self.agganciato:
                r = super().risposta(v)
                self.agganciato = r and v >> 1 == 0x7E
                self.tipo = 0xCC
                return r
            self.leggera = bool(v & 1)
            if v == 0xFC:
                self.cmd = []
            if v == 0xFF:
                self.tipo = self.esce()
            return v in (0xFC, 0xFE, 0xFF)
        if self.ind == 0xFC:
            if self.bloccato and not self.cmd and v not in (0x02, 0x03):
                return False
            self.cmd.append(v)
            if self.cmd == [0x03]:
                self.cancellazioni += 1
                self.prossima = 50
                if self.cancella:
                    self.flash, self.bloccato = bytearray(b"\xff" * s.MEMORIA), False
                    for a, v in self.resti.items():
                        self.flash[a] = v
            return True
        self.prossima, self.scritture = 2, self.scritture + 1
        if self.cmd[0] == 0x05:
            a = self.cmd[1] << 8 | self.cmd[2]
            if a in self.perse:
                self.perse.discard(a)
            else:
                self.flash[a] &= v
        elif self.cmd[0] == 0x08:
            self.conf[self.cmd[1]] = v
        return True

    def esce(self):
        if self.cmd[0] == 0x02:
            if self.bloccato and self.stato_finto:
                return next(self.stato_finto)
            return 0xCC if self.bloccato else self.dopo
        return self.conf[self.cmd[1]] if self.cmd[0] == 0x09 else self.flash[self.cmd[1] << 8 | self.cmd[2]]


class FT232(q.p.FT232):
    scl_forzato = 0

    def stato(self):
        v = super().stato()
        if self.u1.ferma:
            self.scl_forzato += bool(self.maschera & SCL and self.uscita & SCL)
            v &= ~SCL
        return v

    def piedini(self):
        if self.u1.ferma:
            self.u1.ferma -= 1
            self.applica()
        return self.stato()


def prova(modo=s.DAVVERO, firmware=None, **come):
    ft, detto, errore = FT232(U1(**come)), [], None
    fili = s.Fili(ft)
    assert "7E S" in s.i.aggancia(fili, "veloce", 3.0, q.orologio())
    fili.paziente = True
    try:
        s.lavora(fili, firmware or FW, modo, detto.append)
    except s.Fermo as e:
        errore = str(e)
    assert ft.scontri == 0 and ft.scl_forzato == 0, "mai due uscite contrapposte"
    return ft.u1, "\n".join(detto), errore


with open(s.FIRMWARE) as f:
    testo = f.read()
FW = s.carica_hex(testo)
corto = {a: FW[a] for a in sorted(FW)[:20]}

u, detto, errore = prova()  # tutto il firmware vero
assert errore is None and "RIUSCITO" in detto and u.cancellazioni == 1, (detto, errore)
assert all(u.flash[a] == FW.get(a, 0xFF) for a in range(s.MEMORIA))
assert u.conf[0x12] == 0xF9 and u.conf[0x10] == 0xFF, "la protezione non va riattivata"
print(detto)

u, detto, errore = prova(s.CONTROLLA)  # il solo controllo non cambia nulla
assert "CONTROLLO SUPERATO" in detto and not errore
assert u.cancellazioni == u.scritture == 0 and u.bloccato and u.flash == b"\x42" * s.MEMORIA

u, detto, errore = prova(firmware=corto, stato=cycle([0xDC]))  # come la Sonoff vera
assert errore is None and "0xDC 24 volte" in detto and "RIUSCITO" in detto
for strano in ([0x55], [0xFC], [0xDC] * 9 + [0xCC], [0xDC] * 23 + [0xFF]):  # non si cancella
    u, detto, errore = prova(stato=cycle(strano))
    assert "Non ho cambiato nulla" in errore and u.cancellazioni == 0 and u.flash == b"\x42" * s.MEMORIA, strano
assert s.b.CAMPIONI == 3
u, detto, errore = prova(cancella=False)  # cancellazione ignorata: non si scrive
assert "non scrivo" in errore and u.scritture == 0
u, detto, errore = prova(firmware=corto, dopo=0xEC)  # come la Sonoff vera dopo la cancellazione
assert errore is None and "RIUSCITO" in detto
u, detto, errore = prova(resti={0x1000: 0x12})  # cancellazione a meta'
assert "non vuota in 1 punti" in errore and "1000=12" in errore and u.scritture == 0
# Ripresa: non cancella mai, e scrive solo su un chip vuoto e leggibile.
u, detto, errore = prova(s.CONTINUA, protetto=False, dopo=0xEC)
assert errore is None and "RIUSCITO" in detto and u.cancellazioni == 0
assert all(u.flash[a] == FW.get(a, 0xFF) for a in range(s.MEMORIA))
for guasto in ({"protetto": True}, {"protetto": False, "resti": {0x40: 0}}):
    u, detto, errore = prova(s.CONTINUA, **guasto)
    assert "non scrivo" in errore and u.cancellazioni == u.scritture == 0, guasto
u, detto, errore = prova(firmware=corto, scritture_perse=list(corto)[3:5])  # byte persi: riscritti
assert errore is None and "2 byte diversi" in detto and all(u.flash[a] == v for a, v in corto.items())
assert prova(firmware=corto, protetto=False)[2] is None  # seconda cancellazione su un chip gia' vuoto

for rotto in (testo.replace("AF", "AE", 1), testo.replace(":00000001FF", ""), testo + ":0100000055AA\n"):
    try:
        s.carica_hex(rotto)
    except s.Fermo:
        continue
    raise AssertionError("firmware rovinato accettato")
print("scrivi U1: tutto a posto")
