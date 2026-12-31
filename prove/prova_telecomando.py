"""Prova nice.py e ascolta_telecomando.py senza rete."""
import os
import random
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from ascolta_telecomando import Ascolto  # noqa: E402
from nice import Nice  # noqa: E402

n = Nice()
for _ in range(20000):
    s, c, t, r = random.getrandbits(28), random.getrandbits(16), random.choice((1, 2, 4, 8)), random.getrandbits(4)
    assert n.decifra(n.codifica(s, c, t, r)) == {"seriale": s, "contatore": c, "tasto": t, "ripetizione": r}
a, b = n.decifra(0x1724A7D9A522F), n.decifra(0x1424A7D9A522F)  # trame vere pubblicate da Flipper Zero
assert (a["tasto"], a["ripetizione"], b["ripetizione"]) == (1, 9, 10) and a["seriale"] == b["seriale"]

righe, salvate = [], []
x = Ascolto(n, righe.append, salvate.append)
x.riga("[I][nice:070]: STATO su=30 g3=0/0/0")
x.riga("\x1b[0;32m[I][nice:070]: STATO su=31 g3=5210/1/33\x1b[0m")
x.riga("[I][nice:070]: STATO su=2 g3=12/1/0")
x.riga("[I][altro:001]: riga che non c'entra")
for c in (100, 101, 103):
    for _ in range(2):  # la stessa pressione spezzata in due conta una volta
        x.riga(f"\x1b[0;32m[I][nice:062]: NICE pin=3 bit=72 trame=11 dati={n.codifica(0x0ABCDEF, c, 1, 1):013X} coda=899D6\x1b[0m")
testo = "\n".join(righe)
assert "0 fronti" in testo and "disturbata" in testo and "riaccesa" in testo
assert testo.count("seriale 0x0ABCDEF, tasto 1") == 3 and testo.count("CONFERMATO") == 1
assert [v["contatore"] for v in salvate] == [100, 101, 103] and salvate[0]["coda"] == "899D6"
y = Ascolto(n, righe.append)  # contatore che non sale: nessuna conferma
righe.clear()
for c in (100, 100, 50):
    y.pressione(4, 52, 5, n.codifica(1, c, 1, 1), 0)
assert "CONFERMATO" not in "\n".join(righe)
print("telecomando: tutto a posto")
