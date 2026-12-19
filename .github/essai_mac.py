"""Essais automatiques du kit sur Mac : moteur, signature, horodatage, fenetre. Fichiers fabriques ici."""
import json
import math
import stat
import struct
import subprocess
import sys
import time
import wave
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KIT / "app"))
import fenetre as F  # noqa: E402
from PIL import Image, PngImagePlugin  # noqa: E402

LEGER = "--leger" in sys.argv
D = KIT / "essais_mac"
D.mkdir(exist_ok=True)
echecs = []


def verifier(nom, ok, info=""):
    print(("OK    " if ok else "ECHEC ") + nom, info, flush=True)
    if not ok:
        echecs.append(nom)


def moteur(*args):
    r = subprocess.run([sys.executable, str(KIT / "app/marquer_ia.py"), *map(str, args)], env=F.environnement(),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8")
    print(r.stdout, flush=True)
    return [json.loads(x[2:]) for x in r.stdout.splitlines() if x.startswith("@@")]


# fichiers d'essai, avec des donnees de production IA
image = Image.effect_mandelbrot((512, 512), (-2, -1.5, 1, 1.5), 60).convert("RGB")
textes = PngImagePlugin.PngInfo()
textes.add_text("prompt", '{"3": {"class_type": "KSampler", "inputs": {"seed": 1}}}')
image.save(D / "été image.png", pnginfo=textes)
image.save(D / "photo.jpg", quality=92)
with wave.open(str(D / "son.wav"), "wb") as w:
    w.setparams((1, 2, 44100, 0, "NONE", ""))
    w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i / 20))) for i in range(44100)))
d = (D / "son.wav").read_bytes()
bloc = b'{"prompt": "a test sound", "num_inference_steps": 20, "seed": 42}'
d += b"json" + struct.pack("<I", len(bloc)) + bloc + b"\0" * (len(bloc) % 2)
(D / "son.wav").write_bytes(d[:4] + struct.pack("<I", len(d) - 8) + d[8:])
sources = [D / "été image.png", D / "photo.jpg", D / "son.wav"]

r = F.lancer_certif("creer", "--nom=Essai Mac")
verifier("autorite maison", r["ok"] and r["etat"]["mode"] == "maison", r["lignes"])
cle = KIT / "certificats/autorite/ca_cle.pem"
verifier("cle privee protegee", stat.S_IMODE(cle.stat().st_mode) == 0o600)
(KIT / "certificats/confiance/importees/._x.pem").write_bytes(b"\0\5\26\7")  # fichier cache de macOS
verifier("liste officielle", F.lancer_certif("etat")["etat"]["officielle"] > 10)

resultats = moteur(*sources, "--nettoyer", "--tdm=interdire", "--licence=by", "--auteur=Hélène", "--horodater",
                   "--tsa=http://timestamp.digicert.com;https://freetsa.org/tsr")
verifier("trois resultats", len(resultats) == 3)
for x in resultats:
    v = x["verif"] or {}
    verifier(f"marquage {x['fichier']}", x["statut"] == "marque", x["statut"])
    verifier(f"horodatage {x['fichier']}", v.get("horodatage", {}).get("etat") == "present")
    if not x["fichier"].endswith(".wav"):
        verifier(f"filigrane {x['fichier']}", v["trustmark"]["etat"] == ("indispo" if LEGER else "present"),
                 v["trustmark"]["texte"])
marques = [Path(x["chemin"]) for x in resultats]
verifier("deja marque refuse", all(x["statut"] == "deja_marque" for x in moteur(*marques)))

# la commande OpenSSL de la fiche d'horodatage doit marcher telle quelle
fiche = Path(str(marques[0]) + ".horodatage.txt").read_text(encoding="utf-8")
commandes = [x.strip() for x in fiche.splitlines() if x.strip().startswith(("security ", "openssl "))]
# avec l'OpenSSL du PATH, puis celui livre avec macOS (LibreSSL)
commandes += [c.replace("openssl ", "/usr/bin/openssl ") for c in commandes if c.startswith("openssl ")]
verifier("fiche complete", len(commandes) == 5)
for c in commandes:
    o = subprocess.run(c, shell=True, cwd=D, capture_output=True, text=True)
    verifier("fiche : " + c[:30], o.returncode == 0, (o.stdout + o.stderr).strip()[-200:])

# fenetre
F.REGLAGES = D / "reglages_essai.json"
f = F.Fenetre()
verifier("glisser-deposer charge", f.glisser)
f.racine.update()
for s in F.SECTIONS:
    if s not in f.ouvertes:
        f.basculer(s)
f.traiter([sources[1]])
while f.occupe:
    f.racine.update()
    time.sleep(0.02)
verifier("fenetre : une ligne", len(f.tableau.lignes) == 1)
verifier("fenetre : orange", f.tableau.lignes and f.tableau.lignes[0][5]["bg"] == "#ffbe5a")
f.racine.lift()
for nom in ("fenetre_en", "fenetre_fr"):
    f.racine.update()
    time.sleep(1)
    f.racine.update()
    subprocess.run(["screencapture", "-x", str(D / f"{nom}.png")])
    f.changer_langue()
f.fermer()
print("Tk", F.tk.TkVersion, "| echecs :", echecs or "aucun")
sys.exit(1 if echecs else 0)
