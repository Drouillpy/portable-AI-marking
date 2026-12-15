"""
marquer_ia.py (kit portable v3) - Verification puis marquage local des contenus IA

v3 : la signature C2PA utilise le certificat choisi dans le kit (test, autorite
maison ou certificat charge, voir certificats.py) et la verification indique
si le signataire est reconnu (liste officielle C2PA ou autorite maison).

Pour chaque fichier :
  1. VERIFICATION : recherche des marquages deja presents
       - filigrane invisible TrustMark (images),
       - metadonnee IPTC DigitalSourceType (ExifTool),
       - signature C2PA / Content Credentials (c2patool).
  2. DECISION :
       - deja marque (au moins un marquage trouve) : REFUS. Le fichier n'est
         ni modifie, ni re-marque, ni copie : un marquage existant ne doit
         jamais etre remplace ou retire ;
       - aucun marquage : marquage complet sur une copie "_marque".
  3. VERIFICATION FINALE : la copie marquee est relue et chaque marquage
     est controle.

L'original n'est jamais modifie.

Usage :
  python marquer_ia.py fichier1.png fichier2.mp4 [--hybride] [--id FD-IA]
                       [--outil ComfyUI] [--auteur "Nom"] [--dossier SORTIE]
                       [--verifier-seulement]

Chaque resultat est aussi emis sur une ligne "@@{json}" lue par l'interface.
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Le Python portable n'ajoute pas le dossier du script aux imports
sys.path.insert(0, str(Path(__file__).resolve().parent))
import certificats  # noqa: E402

IPTC ="http://cv.iptc.org/newscodes/digitalsourcetype/"
GENERE = IPTC + "trainedAlgorithmicMedia"
HYBRIDE = IPTC + "compositeWithTrainedAlgorithmicMedia"

# Libelles lisibles des valeurs IPTC DigitalSourceType les plus courantes
LIBELLES_IPTC = {
    "trainedAlgorithmicMedia": "genere par IA",
    "compositeWithTrainedAlgorithmicMedia": "hybride (humain + IA)",
    "algorithmicMedia": "cree par algorithme (sans IA)",
    "algorithmicallyEnhanced": "ameliore par algorithme",
    "compositeSynthetic": "composite synthetique",
    "digitalCapture": "capture reelle (appareil)",
    "negativeFilm": "scan de negatif",
    "positiveFilm": "scan de diapositive",
    "print": "scan de tirage",
    "digitalArt": "art numerique (humain)",
    "humanEdits": "retouches humaines",
    "minorHumanEdits": "retouches humaines mineures",
    "compositeCapture": "composite de captures",
    "dataDrivenMedia": "media issu de donnees",
    "virtualRecording": "enregistrement virtuel",
    "screenCapture": "capture d'ecran",
}

IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
SUFFIXE = "_marque"

_trustmark = None


def log(msg=""):
    print(msg, flush=True)


def emettre(resultat):
    """Ligne machine lue par l'interface (tableau de verification)."""
    print("@@" + json.dumps(resultat, ensure_ascii=True), flush=True)


def lancer(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def exiftool(*args):
    """Lance ExifTool avec ses arguments dans un fichier UTF-8 (-@).

    Sous Windows, ExifTool recoit la ligne de commande dans l'encodage du
    systeme : un chemin accentue ("Projet Fierte" avec accent) devient
    illisible et le fichier est "introuvable". Le fichier d'arguments UTF-8
    est la methode prevue par ExifTool pour eviter ce probleme.
    """
    with tempfile.NamedTemporaryFile("w", suffix=".args", delete=False, encoding="utf-8") as f:
        f.write("\n".join(["-charset", "filename=utf8", *map(str, args)]) + "\n")
        chemin = f.name
    try:
        return lancer(["exiftool", "-@", chemin])
    finally:
        Path(chemin).unlink(missing_ok=True)


# ---------------------------------------------------------------- TrustMark

def charger_trustmark():
    """Charge TrustMark une seule fois. Renvoie None s'il n'est pas installe."""
    global _trustmark
    if _trustmark is None:
        try:
            from trustmark import TrustMark
            log("  (chargement du modele de filigrane, 10 a 30 s la premiere fois...)")
            _trustmark = TrustMark(verbose=False, model_type="Q")
        except Exception as e:  # module absent (version legere) ou modele introuvable
            log(f"  [info] TrustMark indisponible ({e.__class__.__name__}) : filigrane non gere.")
            _trustmark = False
    return _trustmark or None


def verifier_trustmark(fichier):
    if fichier.suffix.lower() not in IMAGES:
        return {"etat": "na", "texte": "sans objet"}
    tm = charger_trustmark()
    if tm is None:
        return {"etat": "indispo", "texte": "non verifiable (version legere)"}
    try:
        from PIL import Image
        secret, present, _ = tm.decode(Image.open(fichier).convert("RGB"), MODE="text")
    except Exception as e:
        return {"etat": "erreur", "texte": f"lecture impossible ({e.__class__.__name__})"}
    if present:
        return {"etat": "present", "texte": f"present (id : {secret})" if secret else "present", "valeur": secret}
    return {"etat": "absent", "texte": "absent"}


def poser_trustmark(entree, sortie, identifiant):
    from PIL import Image
    tm = charger_trustmark()
    if tm is None:
        shutil.copy2(entree, sortie)
        return False
    image = Image.open(entree).convert("RGB")
    marquee = tm.encode(image, identifiant, MODE="text")
    if sortie.suffix.lower() in {".jpg", ".jpeg"}:
        marquee.save(sortie, quality=95)
    else:
        marquee.save(sortie)
    log("  Filigrane TrustMark : pose")
    return True


# ---------------------------------------------------------------- IPTC

def libelle_iptc(valeur):
    code = valeur.rstrip("/").rsplit("/", 1)[-1]
    return LIBELLES_IPTC.get(code, code)


def verifier_iptc(fichier):
    r = exiftool("-j", "-G1", "-DigitalSourceType", "-Creator", fichier)
    if r.returncode != 0 and not r.stdout.strip():
        msg = (r.stderr.strip().splitlines() or ["?"])[-1]
        return {"etat": "erreur", "texte": "lecture impossible : " + msg[:120]}
    try:
        donnees = json.loads(r.stdout)[0]
    except (ValueError, IndexError):
        return {"etat": "erreur", "texte": "lecture impossible"}
    valeurs = [str(v) for k, v in donnees.items() if k.endswith(":DigitalSourceType")]
    auteurs = [str(v) for k, v in donnees.items() if k.endswith(":Creator")]
    if not valeurs:
        return {"etat": "absent", "texte": "absent"}
    texte = libelle_iptc(valeurs[0])
    if auteurs:
        texte += f" - auteur : {auteurs[0]}"
    return {"etat": "present", "texte": texte, "valeur": valeurs[0]}


def poser_iptc(fichier, source_type, auteur):
    args = ["-overwrite_original", f"-XMP-iptcExt:DigitalSourceType={source_type}"]
    if auteur:
        args.append(f"-XMP-dc:Creator={auteur}")
    r = exiftool(*args, fichier)
    if r.returncode == 0:
        log("  Metadonnee IPTC : ecrite")
        return True
    # ExifTool ne sait pas ecrire dans tous les formats (ex. WAV) : on continue.
    log("  [info] IPTC non ecrite pour ce format : " + (r.stderr.strip().splitlines() or ["?"])[-1])
    return False


# ---------------------------------------------------------------- C2PA

def c2patool(*args):
    """c2patool avec les reglages du kit : la liste de confiance y est chargee."""
    return lancer(["c2patool", "--settings", str(certificats.REGLAGES_C2PA), *map(str, args)])


def origine_confiance(fichier):
    """Pour un signataire reconnu : vient-il d'une autorite maison ou de la liste officielle ?"""
    try:
        from cryptography import x509
        r = c2patool(fichier, "--certs")
        chaine = x509.load_pem_x509_certificates(r.stdout.encode("ascii", errors="ignore"))
        for autorite, genre in certificats.autorites_maison():
            for c in chaine:
                if c == autorite:
                    return genre, certificats.nom_certificat(autorite)
                try:
                    c.verify_directly_issued_by(autorite)
                    return genre, certificats.nom_certificat(autorite)
                except Exception:
                    pass
    except Exception:
        pass
    return "officielle", ""


def verifier_c2pa(fichier):
    r = c2patool(fichier)
    if r.returncode != 0:
        msg = (r.stderr.strip() or r.stdout.strip()).splitlines()
        msg = msg[-1] if msg else "?"
        if "No claim found" in msg:
            return {"etat": "absent", "texte": "absent"}
        if "unsupported" in msg.lower() or "not supported" in msg.lower():
            return {"etat": "na", "texte": "format non pris en charge"}
        return {"etat": "erreur", "texte": "lecture impossible : " + msg[:120]}
    try:
        store = json.loads(r.stdout)
    except ValueError:
        return {"etat": "erreur", "texte": "reponse illisible"}
    actif = store.get("manifests", {}).get(store.get("active_manifest", ""), {})

    etat_validite = store.get("validation_state", "")
    if not etat_validite:  # anciennes versions : on deduit de validation_status
        codes = [s.get("code", "") for s in store.get("validation_status", [])]
        etat_validite = "Invalid" if any(c and c != "signingCredential.untrusted" for c in codes) else "Valid"

    sources, agents = [], []
    for a in actif.get("assertions", []):
        if a.get("label", "").startswith("c2pa.actions"):
            for act in a.get("data", {}).get("actions", []):
                if act.get("digitalSourceType"):
                    sources.append(act["digitalSourceType"])
                agent = act.get("softwareAgent")
                if isinstance(agent, dict):
                    agent = agent.get("name")
                if agent:
                    agents.append(str(agent))
    generateur = actif.get("claim_generator") or \
        ", ".join(g.get("name", "") for g in actif.get("claim_generator_info", []) if g.get("name"))
    info_sig = actif.get("signature_info", {})
    nom_sig, org_sig = info_sig.get("common_name", ""), info_sig.get("issuer", "")
    signataire = (f"{nom_sig} ({org_sig})" if nom_sig and org_sig and org_sig not in nom_sig
                  else nom_sig or org_sig or "inconnu")

    confiance = ""
    if etat_validite == "Invalid":
        texte = "present mais ALTERE (fichier modifie apres signature)"
    elif etat_validite == "Trusted":
        genre, autorite = origine_confiance(fichier)
        if genre == "officielle":
            texte = "valide, signataire reconnu (liste officielle C2PA)"
            confiance = "liste officielle C2PA"
        else:
            texte = f"valide, signataire reconnu par ce kit ({genre})"
            confiance = f"{genre} : {autorite}"
    else:
        texte = "valide, signataire non reconnu"
    return {
        "etat": "present", "texte": texte, "validite": etat_validite,
        "signataire": signataire, "generateur": generateur, "agent": agents[0] if agents else "",
        "confiance": confiance,
        "source": libelle_iptc(sources[0]) if sources else "",
    }


def poser_c2pa(entree, sortie, source_type, outil):
    manifeste = {
        "claim_generator": "Marquage IA portable v3",
        "assertions": [{
            "label": "c2pa.actions",
            "data": {"actions": [{
                "action": "c2pa.created",
                "digitalSourceType": source_type,
                "softwareAgent": outil,
            }]},
        }],
    }
    manifeste.update(certificats.options_signature())  # certificat maison ou charge
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(manifeste, f)
        chemin = f.name
    try:
        r = c2patool(entree, "-m", chemin, "-o", sortie, "-f")
    finally:
        Path(chemin).unlink(missing_ok=True)
    if r.returncode == 0:
        info = certificats.lire_signature()
        quoi = info.get("signataire", "") if "sign_cert" in manifeste else "signataire anonyme"
        log(f"  Signature C2PA : posee ({quoi})")
        return True
    log("  [ERREUR] C2PA : " + (r.stderr.strip() or r.stdout.strip())[-300:])
    shutil.copy2(entree, sortie)  # on garde au moins filigrane + IPTC
    return False


# ---------------------------------------------------------------- Verification

def verifier(fichier):
    v = {"trustmark": verifier_trustmark(fichier),
         "iptc": verifier_iptc(fichier),
         "c2pa": verifier_c2pa(fichier)}
    v["marque"] = any(x["etat"] == "present" for x in v.values() if isinstance(x, dict))
    return v


def detail(v):
    lignes = [f"  Filigrane TrustMark : {v['trustmark']['texte']}",
              f"  IPTC (IA declaree)  : {v['iptc']['texte']}",
              f"  Signature C2PA      : {v['c2pa']['texte']}"]
    c = v["c2pa"]
    if c["etat"] == "present":
        lignes.append(f"      signataire : {c['signataire']} | signe avec : {c['generateur'] or '?'}")
        if c.get("confiance"):
            lignes.append(f"      reconnu par : {c['confiance']}")
        if c["agent"] or c["source"]:
            lignes.append(f"      outil declare : {c['agent'] or '?'}"
                          + (f" | source : {c['source']}" if c["source"] else ""))
    return lignes


def afficher(titre, v):
    log(f"  {titre}")
    for ligne in detail(v):
        log(ligne)


# ---------------------------------------------------------------- Marquage

def nom_libre(dossier, stem, suffix):
    """Nom de sortie qui n'ecrase jamais un fichier existant (deja marque peut-etre)."""
    sortie = dossier / f"{stem}{SUFFIXE}{suffix}"
    n = 2
    while sortie.exists():
        sortie = dossier / f"{stem}{SUFFIXE}_{n}{suffix}"
        n += 1
    return sortie


def marquer(entree, dossier, source_type, identifiant, outil, auteur):
    """Pose les trois marquages sur une copie. Renvoie (sortie, couches attendues)."""
    dossier = dossier or entree.parent
    dossier.mkdir(parents=True, exist_ok=True)
    sortie = nom_libre(dossier, entree.stem, entree.suffix)
    attendu = {"trustmark": False, "iptc": False, "c2pa": False}
    with tempfile.TemporaryDirectory() as tmp:
        travail = Path(tmp) / f"travail{entree.suffix}"
        if entree.suffix.lower() in IMAGES:
            attendu["trustmark"] = poser_trustmark(entree, travail, identifiant)
        else:
            shutil.copy2(entree, travail)
        attendu["iptc"] = poser_iptc(travail, source_type, auteur)
        attendu["c2pa"] = poser_c2pa(travail, sortie, source_type, outil)
    return sortie, attendu


def controler(v, attendu, identifiant, source_type):
    """Compare la verification finale a ce qui devait etre pose."""
    problemes = []
    if attendu["trustmark"]:
        t = v["trustmark"]
        if t["etat"] != "present" or t.get("valeur") != identifiant:
            problemes.append("filigrane non relu")
    if attendu["iptc"] and v["iptc"].get("valeur") != source_type:
        problemes.append("IPTC non relue")
    if attendu["c2pa"]:
        if v["c2pa"]["etat"] != "present" or v["c2pa"].get("validite") == "Invalid":
            problemes.append("signature C2PA invalide")
    else:
        problemes.append("signature C2PA absente")
    return problemes


def resume(v):
    return {k: {"etat": v[k]["etat"], "texte": v[k]["texte"]} for k in ("trustmark", "iptc", "c2pa")}


def traiter(chemin, a, source_type, identifiant, dossier):
    log(f"\n> {chemin.name}")
    log("  [1] Verification des marquages existants")
    avant = verifier(chemin)
    for ligne in detail(avant):
        log(ligne)

    if avant["marque"]:
        log("  [2] DEJA MARQUE : marquage refuse. Le fichier n'est pas modifie,")
        log("      un marquage existant ne peut etre ni remplace ni retire.")
        emettre({"fichier": chemin.name, "chemin": str(chemin), "statut": "deja_marque",
                 "action": "fichier laisse intact", "verif": resume(avant),
                 "detail": "\n".join(detail(avant))})
        return "deja_marque"

    if a.verifier_seulement:
        log("  [2] Aucun marquage trouve (mode verification seule : rien n'est modifie).")
        emettre({"fichier": chemin.name, "chemin": str(chemin), "statut": "non_marque",
                 "action": "aucune (verification seule)", "verif": resume(avant),
                 "detail": "\n".join(detail(avant))})
        return "non_marque"

    log("  [2] Aucun marquage trouve : marquage")
    sortie, attendu = marquer(chemin, dossier, source_type, identifiant, a.outil, a.auteur)

    log(f"  [3] Verification du fichier marque : {sortie.name}")
    apres = verifier(sortie)
    for ligne in detail(apres):
        log(ligne)
    problemes = controler(apres, attendu, identifiant, source_type)
    if problemes:
        log("  RESULTAT : marquage INCOMPLET (" + ", ".join(problemes) + ")")
        statut = "incomplet"
    else:
        log("  RESULTAT : marquage verifie, OK")
        statut = "marque"
    emettre({"fichier": chemin.name, "chemin": str(sortie), "statut": statut,
             "action": f"marque -> {sortie.name}", "verif": resume(apres),
             "detail": "Avant :\n" + "\n".join(detail(avant)) +
                       f"\n\nApres ({sortie.name}) :\n" + "\n".join(detail(apres)) +
                       ("\n\nProblemes : " + ", ".join(problemes) if problemes else "")})
    return statut


def main():
    sys.stderr = sys.stdout  # un seul flux, lu en direct par l'interface
    p = argparse.ArgumentParser()
    p.add_argument("fichiers", nargs="+")
    p.add_argument("--hybride", action="store_true")
    p.add_argument("--id", default="FD-IA")
    p.add_argument("--outil", default="ComfyUI")
    p.add_argument("--auteur", default="")
    p.add_argument("--dossier", default="")
    p.add_argument("--verifier-seulement", action="store_true")
    a = p.parse_args()

    for outil in ("exiftool", "c2patool"):
        if shutil.which(outil) is None:
            sys.exit(f"[ERREUR] {outil} introuvable : relancez 1_PREPARER_LA_CLE.bat")

    if not certificats.FUSION.exists():
        certificats.reconstruire_confiance()
    log("Signature : " + certificats.etat()["texte"])

    identifiant = a.id.strip()[:8] or "IA"
    source_type = HYBRIDE if a.hybride else GENERE
    dossier = Path(a.dossier) if a.dossier else None
    if a.verifier_seulement:
        log("Mode : verification seule (aucun fichier n'est modifie)")
    else:
        log(f"Mode : verification puis marquage | type : "
            f"{'creation hybride' if a.hybride else 'entierement genere'} | identifiant : {identifiant}")

    compte = {}
    for f in a.fichiers:
        chemin = Path(f)
        if not chemin.is_file():
            log(f"\n[ignore] {chemin.name} : ce n'est pas un fichier")
            continue
        try:
            statut = traiter(chemin, a, source_type, identifiant, dossier)
        except Exception as e:
            statut = "erreur"
            log(f"  [ERREUR] {e}")
            emettre({"fichier": chemin.name, "chemin": str(chemin), "statut": "erreur",
                     "action": "erreur", "verif": None, "detail": str(e)})
        compte[statut] = compte.get(statut, 0) + 1

    noms = {"marque": "marque(s) et verifie(s)", "incomplet": "marquage incomplet",
            "deja_marque": "deja marque(s), refuse(s)", "non_marque": "sans marquage",
            "erreur": "en erreur"}
    log("\nTermine : " + (", ".join(f"{n} {noms[s]}" for s, n in compte.items()) or "aucun fichier"))


if __name__ == "__main__":
    main()
