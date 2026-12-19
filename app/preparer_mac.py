"""
preparer_mac.py - Suite de PREPARER_MAC.command : bibliotheques et outils du kit pour macOS.

Tout est installe dans le dossier du kit (python_mac/ et outils_mac/) : rien
n'est installe sur le Mac. Les dossiers Windows (python/, outils/) ne sont pas
touches : une meme cle USB peut servir sur les deux systemes.

Usage : python_mac/bin/python3.12 app/preparer_mac.py [--leger]
"""

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

APP = Path(__file__).resolve().parent
RACINE = APP.parent
OUTILS = RACINE / "outils_mac"

# Utilisee si GitHub refuse de donner la liste des versions (limite de demandes par adresse Internet)
C2PATOOL_SECOURS = {
    "name": "c2patool-v0.27.23-universal-apple-darwin.zip",
    "browser_download_url": "https://github.com/contentauth/c2pa-rs/releases/download/c2patool-v0.27.23/"
                            "c2patool-v0.27.23-universal-apple-darwin.zip",
    "digest": "sha256:380647e657ed16bb7e61982bd52f6c0b49a1cd92f09dbef49febd0f4c439a673"}

LANCEUR = '''
on lancer(arguments)
    set kit to do shell script "dirname " & quoted form of POSIX path of (path to me)
    do shell script "cd " & quoted form of kit & " && nohup ./python_mac/bin/python3.12 app/fenetre.py" & arguments & " > outils_mac/journal_fenetre.txt 2>&1 &"
end lancer
on run
    lancer("")
end run
on open fichiers
    set arguments to ""
    repeat with f in fichiers
        set arguments to arguments & " " & quoted form of POSIX path of f
    end repeat
    lancer(arguments)
end open
'''


def etape(texte):
    print(f"\n=== {texte} ===", flush=True)


def pip(*args):
    return subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                           *args]).returncode == 0


def telecharger(url, agent="kit-marquage"):
    # Le Python portable n'a pas toujours de liste d'autorites HTTPS : on prend celle de certifi
    import ssl
    import certifi
    contexte = ssl.create_default_context(cafile=certifi.where())
    demande = urllib.request.Request(url, headers={"User-Agent": agent})
    for essai in (1, 2, 3):
        try:
            with urllib.request.urlopen(demande, timeout=120, context=contexte) as r:
                return r.read()
        except OSError as e:  # coupure, serveur occupe
            if essai == 3:
                raise
            print(f"  {e} : nouvel essai / retrying...", flush=True)
            time.sleep(5 * essai)


def bibliotheques():
    # --only-binary : jamais de compilation (elle demanderait les outils de developpement d'Apple)
    if not pip("--upgrade", "--only-binary=:all:", "pillow", "cryptography", "asn1crypto", "mutagen",
               "certifi", "tkinterdnd2"):
        sys.exit("Echec de l'installation des bibliotheques / library installation failed (see above).")


def filigrane():
    """PyTorch + TrustMark. Renvoie False en cas d'echec : le kit fonctionne alors sans filigrane."""
    if platform.machine() == "arm64":
        paquets = ["torch", "torchvision"]
        contraintes = []
    else:
        # derniere version de PyTorch publiee pour les Mac Intel
        paquets = ["torch==2.2.2", "torchvision==0.17.2"]
        contraintes = ["numpy<2"]
    return (pip(*paquets, *contraintes) and pip("trustmark", *paquets, *contraintes)
            and subprocess.run([sys.executable, "-c", "from trustmark import TrustMark; "
                                "TrustMark(verbose=False, model_type='Q'); print('TrustMark OK')"]).returncode == 0)


def exiftool():
    if (OUTILS / "exiftool").exists() and (OUTILS / "lib").exists():
        print("Deja present / already present.")
        return
    rss = telecharger("https://sourceforge.net/projects/exiftool/rss?path=/").decode("utf-8", "replace")
    trouve = re.search(r"Image-ExifTool-[\d.]+\.tar\.gz", rss)
    if not trouve:
        sys.exit("ExifTool introuvable / not found on SourceForge.")
    nom = trouve.group(0)
    print("Version :", nom, flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / nom
        archive.write_bytes(telecharger(f"https://sourceforge.net/projects/exiftool/files/{nom}/download", "Wget"))
        with tarfile.open(archive) as t:
            t.extractall(tmp, filter="data")
        dossier = Path(tmp) / nom.removesuffix(".tar.gz")
        # version Perl : macOS fournit /usr/bin/perl ; "lib" doit rester a cote du script
        shutil.copytree(dossier / "lib", OUTILS / "lib", dirs_exist_ok=True)
        shutil.copyfile(dossier / "exiftool", OUTILS / "exiftool")
    (OUTILS / "exiftool").chmod(0o755)


def c2patool():
    if (OUTILS / "c2patool").exists():
        print("Deja present / already present.")
        return
    try:
        versions = json.loads(telecharger("https://api.github.com/repos/contentauth/c2pa-rs/releases?per_page=60"))
    except (OSError, ValueError):
        versions = []
    fichier = next((f for v in versions if v["tag_name"].startswith("c2patool") and not v["prerelease"]
                    for f in v["assets"] if f["name"].endswith("universal-apple-darwin.zip")), C2PATOOL_SECOURS)
    print("Version :", fichier["name"], flush=True)
    donnees = telecharger(fichier["browser_download_url"])
    attendu = fichier.get("digest") or ""
    if attendu.startswith("sha256:") and hashlib.sha256(donnees).hexdigest() != attendu[7:]:
        sys.exit("c2patool : telechargement abime / corrupted download. Relancez / run again.")
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "c2patool.zip"
        archive.write_bytes(donnees)
        with zipfile.ZipFile(archive) as z:
            nom = next(n for n in z.namelist() if n.rsplit("/", 1)[-1] == "c2patool")
            (OUTILS / "c2patool").write_bytes(z.read(nom))
    (OUTILS / "c2patool").chmod(0o755)


def application():
    """Petite application a double-cliquer (accepte aussi des fichiers deposes sur son icone)."""
    cible = RACINE / "MARQUAGE_MAC.app"
    if cible.exists():
        shutil.rmtree(cible)  # creee par ce script, refaite a chaque preparation
    r = subprocess.run(["osacompile", "-o", str(cible), "-e", LANCEUR], capture_output=True, text=True)
    if r.returncode != 0:
        print("Application non creee : utilisez MARQUAGE_MAC.command / app not created: use MARQUAGE_MAC.command\n"
              + r.stderr.strip())


def main():
    if sys.platform != "darwin":
        sys.exit("Ce script est pour macOS / this script is for macOS.")
    leger = "--leger" in sys.argv
    OUTILS.mkdir(exist_ok=True)

    etape("2/6 Bibliotheques Python / Python libraries")
    bibliotheques()
    etape("3/6 Filigrane TrustMark / TrustMark watermark")
    avec_filigrane = False
    if leger:
        print("Ignore (version legere) / skipped (light version).")
    else:
        avec_filigrane = filigrane()
    etape("4/6 ExifTool")
    exiftool()
    etape("5/6 c2patool + liste de confiance C2PA / C2PA trust list")
    c2patool()
    import certifi
    if subprocess.run([sys.executable, str(APP / "certificats.py"), "liste"],
                      env=dict(os.environ, SSL_CERT_FILE=certifi.where())).returncode != 0:
        print("Liste non telechargee : mettez-la a jour plus tard (Gerer la signature) / "
              "list not downloaded: update it later (Manage signature).")
    etape("6/6 Application et verification / app and check")
    application()
    ok = all([subprocess.run([str(OUTILS / "exiftool"), "-ver"]).returncode == 0,
              subprocess.run([str(OUTILS / "c2patool"), "--version"]).returncode == 0])
    if not ok:
        sys.exit("\nUn outil ne demarre pas (voir ci-dessus) / a tool does not start (see above).")
    if not leger and not avec_filigrane:
        print("\n[!] Le filigrane TrustMark n'a pas pu etre installe : les images seront marquees sans filigrane."
              "\n[!] The TrustMark watermark could not be installed: images will be marked without watermark.")
    print("\nKit ready. Open MARQUAGE_MAC and drop your files in the window."
          "\nKit pret. Ouvrez MARQUAGE_MAC et glissez vos fichiers dans la fenetre.")


if __name__ == "__main__":
    main()
