"""
marquer_ia.py (portable kit v5) - Check, then mark AI content locally
(verification puis marquage local des contenus IA).

Messages are in English or French (see langue.py).

For each file / pour chaque fichier :
  1. CHECK: look for existing marks
       - TrustMark invisible watermark (images),
       - IPTC DigitalSourceType metadata (ExifTool),
       - C2PA signature / Content Credentials (c2patool).
  2. DECISION:
       - already marked (at least one mark found): REFUSED. The file is not
         modified, re-marked or copied: an existing mark must never be
         replaced or removed;
       - no mark: full marking on a copy "_marked" ("_marque" in French).
  3. FINAL CHECK: the marked copy is read back and each mark is checked.

The original is never modified.
The C2PA signature uses the certificate chosen in the kit (anonymous, home
authority or loaded certificate, see certificats.py); the check tells whether
the signer is recognized (official C2PA list or home authority).

v4 - timestamping (optional, never blocking, see horodatage.py):
  --horodater : the C2PA signature is timestamped (ta_url) and an RFC 3161
  token "name_marked.ext.tsr" is saved next to the final file. A folder
  given instead of a file is zipped (NameOfFolder_YYYY-MM-DD_HHMM.zip) and
  the zip is timestamped. The check also controls the .tsr token if present.

v5:
  --nettoyer : AI production data (workflow, prompt, seeds, settings) is
  removed from the marked copy; EXIF, IPTC and the rest are kept
  (see nettoyage.py).
  --tdm, --licence : text and data mining allowed or prohibited, Creative
  Commons license, written in XMP and in the C2PA manifest (see droits.py).

Usage :
  python marquer_ia.py file1.png file2.mp4 FOLDER [--hybride] [--id XX-IA]
                       [--outil ComfyUI] [--auteur "Name"] [--dossier OUTPUT]
                       [--verifier-seulement] [--horodater] [--tsa URL1;URL2]
                       [--nettoyer] [--tdm autoriser|interdire]
                       [--licence by|by-sa|by-nc|by-nc-sa|by-nd|by-nc-nd|cc0]
                       [--suffixe=_marked]   (text added to the file name)

Each result is also emitted as a "@@{json}" line read by the window.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Le Python portable n'ajoute pas le dossier du script aux imports
sys.path.insert(0, str(Path(__file__).resolve().parent))
import certificats  # noqa: E402
import droits  # noqa: E402
import horodatage  # noqa: E402
import nettoyage  # noqa: E402
from langue import T  # noqa: E402

IPTC = "http://cv.iptc.org/newscodes/digitalsourcetype/"
GENERE = IPTC + "trainedAlgorithmicMedia"
HYBRIDE = IPTC + "compositeWithTrainedAlgorithmicMedia"

# Libelles lisibles des valeurs IPTC DigitalSourceType les plus courantes
LIBELLES_IPTC = {
    "trainedAlgorithmicMedia": T("genere par IA", "AI-generated"),
    "compositeWithTrainedAlgorithmicMedia": T("hybride (humain + IA)", "hybrid (human + AI)"),
    "algorithmicMedia": T("cree par algorithme (sans IA)", "algorithmic (no AI)"),
    "algorithmicallyEnhanced": T("ameliore par algorithme", "algorithmically enhanced"),
    "compositeSynthetic": T("composite synthetique", "synthetic composite"),
    "digitalCapture": T("capture reelle (appareil)", "real capture (camera)"),
    "negativeFilm": T("scan de negatif", "negative film scan"),
    "positiveFilm": T("scan de diapositive", "slide scan"),
    "print": T("scan de tirage", "print scan"),
    "digitalArt": T("art numerique (humain)", "digital art (human)"),
    "humanEdits": T("retouches humaines", "human edits"),
    "minorHumanEdits": T("retouches humaines mineures", "minor human edits"),
    "compositeCapture": T("composite de captures", "composite of captures"),
    "dataDrivenMedia": T("media issu de donnees", "data-driven media"),
    "virtualRecording": T("enregistrement virtuel", "virtual recording"),
    "screenCapture": T("capture d'ecran", "screen capture"),
}

IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
SUFFIXE = T("_marque", "_marked")
# Formats ou ni ExifTool ni le kit ne savent ecrire la declaration IPTC
SANS_IPTC = {".flac", ".ogg", ".opus", ".aac", ".aiff", ".aif", ".webm", ".mkv"}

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


def illisible(detail=""):
    return T("lecture impossible", "cannot be read") + (f" : {detail}" if detail else "")


# ---------------------------------------------------------------- TrustMark

def charger_trustmark():
    """Charge TrustMark une seule fois. Renvoie None s'il n'est pas installe."""
    global _trustmark
    if _trustmark is None:
        try:
            from trustmark import TrustMark
            log(T("  (chargement du modele de filigrane, 10 a 30 s la premiere fois...)",
                  "  (loading the watermark model, 10 to 30 s the first time...)"))
            _trustmark = TrustMark(verbose=False, model_type="Q")
        except Exception as e:  # module absent (version legere) ou modele introuvable
            log(T(f"  [info] TrustMark indisponible ({e.__class__.__name__}) : filigrane non gere.",
                  f"  [info] TrustMark unavailable ({e.__class__.__name__}): no watermark."))
            _trustmark = False
    return _trustmark or None


def verifier_trustmark(fichier):
    if fichier.suffix.lower() not in IMAGES:
        return {"etat": "na", "texte": T("sans objet", "not applicable")}
    tm = charger_trustmark()
    if tm is None:
        return {"etat": "indispo", "texte": T("non verifiable (version legere)", "cannot check (light version)")}
    try:
        from PIL import Image
        secret, present, _ = tm.decode(Image.open(fichier).convert("RGB"), MODE="text")
    except Exception as e:
        return {"etat": "erreur", "texte": f"{illisible()} ({e.__class__.__name__})"}
    if present:
        texte = T("present", "present") + (T(f" (id : {secret})", f" (id: {secret})") if secret else "")
        return {"etat": "present", "texte": texte, "valeur": secret}
    return {"etat": "absent", "texte": T("absent", "absent")}


def poser_trustmark(entree, sortie, identifiant):
    from PIL import Image
    tm = charger_trustmark()
    if tm is None:
        shutil.copy2(entree, sortie)
        return False
    source = Image.open(entree)
    alpha = None
    if sortie.suffix.lower() in {".png", ".webp"} and (
            source.mode in ("RGBA", "LA", "PA") or "transparency" in source.info):
        alpha = source.convert("RGBA").getchannel("A")
    marquee = tm.encode(source.convert("RGB"), identifiant, MODE="text")
    if alpha is not None:
        marquee.putalpha(alpha)  # le filigrane ne touche pas a la transparence
    if sortie.suffix.lower() in {".jpg", ".jpeg"}:
        marquee.save(sortie, quality=95)
    else:
        marquee.save(sortie)
    recopier_metadonnees(entree, sortie, icc=source.mode in ("RGB", "RGBA", "P", "PA"))
    log(T("  Filigrane TrustMark : pose", "  TrustMark watermark: added"))
    return True


def recopier_metadonnees(source, cible, icc):
    """Le filigrane reecrit l'image : on remet ensuite EXIF, IPTC, XMP, textes PNG et profil couleur."""
    args = ["-overwrite_original", "-m", "-TagsFromFile", source, "-all:all"]
    if icc:
        args.append("-ICC_Profile")
    r = exiftool(*args, cible)
    if r.returncode != 0 and "Warning" not in r.stderr:
        log(T("  [info] Metadonnees d'origine non recopiees : ", "  [info] Original metadata not copied: ")
            + (r.stderr.strip().splitlines() or ["?"])[-1])
    if cible.suffix.lower() == ".png":
        # ExifTool a recopie les textes PNG qu'il connait : on repart des blocs exacts de l'original
        nettoyage.ecrire_png(cible, [b for b in nettoyage.blocs_png(cible)
                                     if b[0] not in nettoyage.BLOCS_TEXTE
                                     or b[1].startswith(b"XML:com.adobe.xmp\0")])
        nettoyage.recopier_textes_png(source, cible)


# ---------------------------------------------------------------- IPTC

def libelle_iptc(valeur):
    code = valeur.rstrip("/").rsplit("/", 1)[-1]
    return LIBELLES_IPTC.get(code, code)


def verifier_iptc(fichier):
    r = exiftool("-j", "-G1", "-DigitalSourceType", "-Creator", "-XMP-plus:DataMining#",
                 "-XMP-cc:License", fichier)
    if r.returncode != 0 and not r.stdout.strip():
        msg = (r.stderr.strip().splitlines() or ["?"])[-1]
        return {"etat": "erreur", "texte": illisible(msg[:120])}
    try:
        donnees = json.loads(r.stdout)[0]
    except (ValueError, IndexError):
        return {"etat": "erreur", "texte": illisible()}
    valeurs = [str(v) for k, v in donnees.items() if k.endswith(":DigitalSourceType")]
    auteurs = [str(v) for k, v in donnees.items() if k.endswith(":Creator")]
    tdm, licence = droits.lire_exif(donnees)
    if not valeurs and fichier.suffix.lower() in SANS_IPTC:
        return {"etat": "na", "texte": T("impossible dans ce format (voir C2PA)", "not possible in this format (see C2PA)"),
                "tdm": tdm, "licence": licence}
    if not valeurs:
        return {"etat": "absent", "texte": T("absent", "absent"), "tdm": tdm, "licence": licence}
    texte = libelle_iptc(valeurs[0])
    if auteurs:
        texte += T(f" - auteur : {auteurs[0]}", f" - author: {auteurs[0]}")
    return {"etat": "present", "texte": texte, "valeur": valeurs[0], "tdm": tdm, "licence": licence}


def poser_xmp_audio(fichier, args):
    """MP3, WAV : ExifTool prepare le XMP (en gardant l'existant), le kit le place dans le fichier."""
    with tempfile.TemporaryDirectory() as tmp:
        xmp = Path(tmp) / "a.xmp"
        exiftool("-m", "-TagsFromFile", fichier, "-XMP:all", "-o", xmp)
        r = exiftool(*args, xmp) if xmp.exists() else exiftool(*args[1:], "-o", xmp)
        if r.returncode == 0:
            nettoyage.ecrire_xmp_audio(fichier, xmp.read_bytes())
    return r


def poser_iptc(fichier, source_type, auteur, tdm="", licence=""):
    ext = fichier.suffix.lower()
    if ext in SANS_IPTC:
        log(T("  [info] IPTC impossible dans ce format : la declaration IA est dans la signature C2PA",
              "  [info] IPTC not possible in this format: the AI declaration is in the C2PA signature"))
        return False
    args = ["-overwrite_original", f"-XMP-iptcExt:DigitalSourceType={source_type}"]
    if auteur:
        args.append(f"-XMP-dc:Creator={auteur}")
    args += droits.options_exiftool(tdm, licence, auteur)
    if ext in {".mp3", ".wav"}:
        r = poser_xmp_audio(fichier, args)
    else:
        r = exiftool(*args, fichier)
    if r.returncode == 0:
        log(T("  Metadonnee IPTC : ecrite", "  IPTC metadata: written"))
        return True
    # ExifTool ne sait pas ecrire dans tous les formats (ex. WAV) : on continue.
    log(T("  [info] IPTC non ecrite pour ce format : ", "  [info] IPTC not written for this format: ")
        + (r.stderr.strip().splitlines() or ["?"])[-1])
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
            return {"etat": "absent", "texte": T("absent", "absent")}
        if "unsupported" in msg.lower() or "not supported" in msg.lower():
            return {"etat": "na", "texte": T("format non pris en charge", "format not supported")}
        return {"etat": "erreur", "texte": illisible(msg[:120])}
    try:
        store = json.loads(r.stdout)
    except ValueError:
        return {"etat": "erreur", "texte": T("reponse illisible", "unreadable answer")}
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
                  else nom_sig or org_sig or T("inconnu", "unknown"))

    confiance = ""
    if etat_validite == "Invalid":
        texte = T("present mais ALTERE (fichier modifie apres signature)",
                  "present but ALTERED (file modified after signing)")
    elif etat_validite == "Trusted":
        genre, autorite = origine_confiance(fichier)
        if genre == "officielle":
            texte = T("valide, signataire reconnu (liste officielle C2PA)",
                      "valid, recognized signer (official C2PA list)")
            confiance = T("liste officielle C2PA", "official C2PA list")
        else:
            libelle = certificats.libelle_genre(genre)
            texte = T(f"valide, signataire reconnu par ce kit ({libelle})",
                      f"valid, signer recognized by this kit ({libelle})")
            confiance = T(f"{libelle} : {autorite}", f"{libelle}: {autorite}")
    else:
        texte = T("valide, signataire non reconnu", "valid, signer not recognized")
    tdm, licence = droits.lire_c2pa(actif.get("assertions", []))
    return {
        "tdm": tdm, "licence": licence,
        "etat": "present", "texte": texte, "validite": etat_validite,
        "signataire": signataire, "generateur": generateur, "agent": agents[0] if agents else "",
        "confiance": confiance,
        "source": libelle_iptc(sources[0]) if sources else "",
        # heure certifiee par un service d'horodatage (vide si la signature n'est pas horodatee)
        "horodatage": info_sig.get("time", "") or "",
    }


def _signer_c2pa(entree, sortie, manifeste):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(manifeste, f)
        chemin = f.name
    try:
        return c2patool(entree, "-m", chemin, "-o", sortie, "-f")
    finally:
        Path(chemin).unlink(missing_ok=True)


def poser_c2pa(entree, sortie, source_type, outil, tsa=None, assertions=()):
    """Signe en C2PA. Avec tsa (liste d'URL), la signature est horodatee ;
    si aucun service ne repond, on signe sans horodatage (jamais bloquant)."""
    manifeste = {
        "claim_generator": "Marquage IA portable v5",
        "assertions": [{
            "label": "c2pa.actions",
            "data": {"actions": [{
                "action": "c2pa.created",
                "digitalSourceType": source_type,
                "softwareAgent": outil,
            }]},
        }, *assertions],
    }
    manifeste.update(certificats.options_signature())  # certificat maison ou charge
    manifeste.pop("ta_url", None)
    info = certificats.lire_signature()
    quoi = info.get("signataire", "") if "sign_cert" in manifeste else T("signataire anonyme", "anonymous signer")

    r = None
    for url in tsa or []:
        r = _signer_c2pa(entree, sortie, dict(manifeste, ta_url=url))
        if r.returncode == 0:
            log(T(f"  Signature C2PA : posee et horodatee ({quoi}, {url})",
                  f"  C2PA signature: added and timestamped ({quoi}, {url})"))
            return True
    if tsa:
        log(T("  [info] C2PA signe sans horodatage (pas de connexion)",
              "  [info] C2PA signed without timestamp (no connection)"))
    r = _signer_c2pa(entree, sortie, manifeste)
    if r.returncode == 0:
        log(T(f"  Signature C2PA : posee ({quoi})", f"  C2PA signature: added ({quoi})"))
        return True
    log(T("  [ERREUR] C2PA : ", "  [ERROR] C2PA: ") + (r.stderr.strip() or r.stdout.strip())[-300:])
    shutil.copy2(entree, sortie)  # on garde au moins filigrane + IPTC
    return False


# ---------------------------------------------------------------- Verification

def verifier_droits(fichier, iptc, c2pa):
    """Donnees de production IA encore presentes, fouille TDM, licence."""
    try:
        production = nettoyage.chercher(fichier, exiftool)
        erreur = ""
    except Exception as e:
        production, erreur = [], illisible(str(e)[:80])
    tdm = iptc.get("tdm") or c2pa.get("tdm") or ""
    licence = iptc.get("licence") or c2pa.get("licence") or ""
    texte_prod = erreur or (T("PRESENTES", "PRESENT") if production else T("aucune", "none"))
    return {"etat": "erreur" if erreur else "altere" if production else "present",
            "production": production, "tdm": tdm, "licence": licence, "texte_production": texte_prod,
            "texte": T(f"donnees de production : {texte_prod}\nfouille TDM : {droits.libelle_tdm(tdm)}\nlicence : ",
                       f"production data: {texte_prod}\nTDM: {droits.libelle_tdm(tdm)}\nlicense: ")
                     + (droits.libelle_licence(licence) if licence else T("aucune", "none"))}


def verifier(fichier):
    v = {"trustmark": verifier_trustmark(fichier),
         "iptc": verifier_iptc(fichier),
         "c2pa": verifier_c2pa(fichier)}
    # un jeton .tsr n'est pas un marquage : il n'entre pas dans la decision
    v["marque"] = any(v[k]["etat"] == "present" for k in ("trustmark", "iptc", "c2pa"))
    try:
        v["horodatage"] = horodatage.verifier(fichier)
    except Exception as e:
        v["horodatage"] = {"etat": "erreur", "texte": illisible(e.__class__.__name__)}
    # donnees de production, TDM et licence : informations, pas des marquages IA
    v["droits"] = verifier_droits(fichier, v["iptc"], v["c2pa"])
    return v


def detail(v):
    lignes = [T("  Filigrane TrustMark : ", "  TrustMark watermark : ") + v["trustmark"]["texte"],
              T("  IPTC (IA declaree)  : ", "  IPTC (declared AI)  : ") + v["iptc"]["texte"],
              T("  Signature C2PA      : ", "  C2PA signature      : ") + v["c2pa"]["texte"]]
    c = v["c2pa"]
    if c["etat"] == "present":
        lignes.append(T(f"      signataire : {c['signataire']} | signe avec : {c['generateur'] or '?'}",
                        f"      signer: {c['signataire']} | signed with: {c['generateur'] or '?'}"))
        if c.get("confiance"):
            lignes.append(T(f"      reconnu par : {c['confiance']}", f"      recognized by: {c['confiance']}"))
        if c["agent"] or c["source"]:
            lignes.append(T("      outil declare : ", "      declared tool: ") + (c["agent"] or "?")
                          + (T(f" | source : {c['source']}", f" | source: {c['source']}") if c["source"] else ""))
        quand = T("aucun (heure du PC seulement)", "none (PC clock only)")
        if c["horodatage"]:
            try:
                import datetime
                quand = horodatage.date_texte(datetime.datetime.fromisoformat(c["horodatage"]))
            except ValueError:
                quand = c["horodatage"]
        lignes.append(T("      horodatage C2PA : ", "      C2PA timestamp: ") + quand)
    if "horodatage" in v:
        lignes.append(T("  Jeton d'horodatage  : ", "  Timestamp token     : ") + v["horodatage"]["texte"])
    d = v["droits"]
    lignes.append(T("  Donnees production  : ", "  Production data     : ") + d["texte_production"]
                  + (f" ({', '.join(d['production'][:6])})" if d["production"] else ""))
    lignes.append(T("  Fouille (TDM)       : ", "  Data mining (TDM)   : ") + droits.libelle_tdm(d["tdm"]))
    lignes.append(T("  Licence             : ", "  License             : ")
                  + (droits.libelle_licence(d["licence"]) if d["licence"] else T("aucune", "none")))
    return lignes


# ---------------------------------------------------------------- Marquage

_suffixe = SUFFIXE   # texte ajoute au nom, reglable avec --suffixe


def nettoyer_suffixe(texte):
    """Retire les caracteres interdits par Windows ; vide = texte par defaut."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", texte).strip()[:40] or SUFFIXE


def nom_libre(dossier, stem, suffix):
    """Nom de sortie qui n'ecrase jamais un fichier existant (deja marque peut-etre)."""
    sortie = dossier / f"{stem}{_suffixe}{suffix}"
    n = 2
    while sortie.exists():
        sortie = dossier / f"{stem}{_suffixe}_{n}{suffix}"
        n += 1
    return sortie


def marquer(entree, dossier, source_type, identifiant, outil, auteur, tsa=None, nettoyer=False, tdm="", licence=""):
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
        if nettoyer:
            retires, restants = nettoyage.nettoyer(travail, exiftool)
            log(T("  Donnees de production IA : ", "  AI production data: ")
                + (T("retirees (", "removed (") + ", ".join(retires[:8]) + ")" if retires
                   else T("aucune trouvee", "none found") if not restants
                   else T("impossible a retirer dans ce format", "cannot be removed in this format")))
        attendu["iptc"] = poser_iptc(travail, source_type, auteur, tdm, licence)
        attendu["c2pa"] = poser_c2pa(travail, sortie, source_type, outil, tsa,
                                     droits.assertions_c2pa(tdm, licence, auteur))
    attendu.update(nettoyer=nettoyer, tdm=tdm, licence=licence)
    return sortie, attendu


def controler(v, attendu, identifiant, source_type):
    """Compare la verification finale a ce qui devait etre pose."""
    problemes = []
    if attendu["trustmark"]:
        t = v["trustmark"]
        if t["etat"] != "present" or t.get("valeur") != identifiant:
            problemes.append(T("filigrane non relu", "watermark not read back"))
    if attendu["iptc"] and v["iptc"].get("valeur") != source_type:
        problemes.append(T("IPTC non relue", "IPTC not read back"))
    if attendu["c2pa"]:
        if v["c2pa"]["etat"] != "present" or v["c2pa"].get("validite") == "Invalid":
            problemes.append(T("signature C2PA invalide", "invalid C2PA signature"))
    else:
        problemes.append(T("signature C2PA absente", "C2PA signature missing"))
    d = v["droits"]
    if attendu["nettoyer"] and d["etat"] != "present":
        problemes.append(T("donnees de production IA encore presentes", "AI production data still present"))
    if attendu["tdm"] and d["tdm"] != attendu["tdm"]:
        problemes.append(T("choix TDM non relu", "TDM choice not read back"))
    if attendu["licence"] and d["licence"] != droits.LICENCES[attendu["licence"]][1]:
        problemes.append(T("licence non relue", "license not read back"))
    return problemes


def resume(v):
    r = {k: {"etat": v[k]["etat"], "texte": v[k]["texte"]}
         for k in ("trustmark", "iptc", "c2pa", "horodatage", "droits") if k in v}
    if v["c2pa"].get("validite") == "Invalid":
        r["c2pa"]["etat"] = "altere"  # affichage seulement : le fichier reste "deja marque"
    return r


def traiter(chemin, a, source_type, identifiant, dossier):
    log(f"\n> {chemin.name}")
    log(T("  [1] Verification des marquages existants", "  [1] Checking existing marks"))
    avant = verifier(chemin)
    for ligne in detail(avant):
        log(ligne)

    if avant["marque"]:
        log(T("  [2] DEJA MARQUE : marquage refuse. Le fichier n'est pas modifie,",
              "  [2] ALREADY MARKED: marking refused. The file is not modified,"))
        log(T("      un marquage existant ne peut etre ni remplace ni retire.",
              "      an existing mark can be neither replaced nor removed."))
        emettre({"fichier": chemin.name, "chemin": str(chemin), "statut": "deja_marque",
                 "action": T("fichier laisse intact", "file left untouched"), "verif": resume(avant),
                 "detail": "\n".join(detail(avant))})
        return "deja_marque"

    if a.verifier_seulement:
        log(T("  [2] Aucun marquage trouve (mode verification seule : rien n'est modifie).",
              "  [2] No mark found (check-only mode: nothing is modified)."))
        emettre({"fichier": chemin.name, "chemin": str(chemin), "statut": "non_marque",
                 "action": T("aucune (verification seule)", "none (check only)"), "verif": resume(avant),
                 "detail": "\n".join(detail(avant))})
        return "non_marque"

    log(T("  [2] Aucun marquage trouve : marquage", "  [2] No mark found: marking"))
    tsa = horodatage.services(a.tsa) if a.horodater else None
    sortie, attendu = marquer(chemin, dossier, source_type, identifiant, a.outil, a.auteur, tsa,
                              a.nettoyer, a.tdm, a.licence)
    if not (attendu["trustmark"] or attendu["iptc"] or attendu["c2pa"]):
        sortie.unlink()  # copie creee ci-dessus : ne pas laisser un "_marque" sans aucun marquage
        raise RuntimeError(T(
            f"format {chemin.suffix} non pris en charge : aucun marquage possible, aucune copie creee. "
            "Exportez en WAV, MP3, M4A ou FLAC pour un son, en MP4 ou MOV pour une video.",
            f"{chemin.suffix} format not supported: no mark possible, no copy created. "
            "Export to WAV, MP3, M4A or FLAC for a sound, to MP4 or MOV for a video."))
    if a.nettoyer and re.search(r"seed[ _-]?\d{3,}|\d{6,}.*[A-Za-z]+[ _][A-Za-z]+[ _][A-Za-z]+[ _][A-Za-z]+", chemin.stem, re.IGNORECASE):
        log(T("  [attention] Le NOM du fichier semble contenir un prompt ou une seed : renommez l'original avant\n"
              "      de le marquer si vous ne voulez pas les diffuser.",
              "  [warning] The file NAME seems to contain a prompt or a seed: rename the original before\n"
              "      marking it if you do not want to share them."))
    if tsa:
        # jeton RFC 3161 sur le fichier FINAL (apres C2PA) : rien ne doit plus le modifier
        horodatage.horodater(sortie, tsa)

    log(T(f"  [3] Verification du fichier marque : {sortie.name}", f"  [3] Checking the marked file: {sortie.name}"))
    apres = verifier(sortie)
    for ligne in detail(apres):
        log(ligne)
    problemes = controler(apres, attendu, identifiant, source_type)
    if problemes:
        log(T("  RESULTAT : marquage INCOMPLET (", "  RESULT: INCOMPLETE marking (") + ", ".join(problemes) + ")")
        statut = "incomplet"
    else:
        log(T("  RESULTAT : marquage verifie, OK", "  RESULT: marking checked, OK"))
        statut = "marque"
    emettre({"fichier": chemin.name, "chemin": str(sortie), "statut": statut,
             "action": T(f"marque -> {sortie.name}", f"marked -> {sortie.name}"), "verif": resume(apres),
             "detail": T("Avant :\n", "Before:\n") + "\n".join(detail(avant)) +
                       T(f"\n\nApres ({sortie.name}) :\n", f"\n\nAfter ({sortie.name}):\n") + "\n".join(detail(apres)) +
                       (T("\n\nProblemes : ", "\n\nProblems: ") + ", ".join(problemes) if problemes else "")})
    return statut


def traiter_dossier(chemin, a):
    """Dossier de projet : zip date a cote du dossier (non modifie) + jeton RFC 3161 du zip."""
    try:
        zip_, nb, r = horodatage.horodater_dossier(chemin, horodatage.services(a.tsa))
    except Exception as e:
        log(T(f"  [ERREUR] {e}", f"  [ERROR] {e}"))
        emettre({"fichier": chemin.name, "chemin": str(chemin), "statut": "erreur",
                 "action": T("erreur", "error"), "verif": None, "detail": str(e)})
        return "erreur"
    statut = "dossier_horodate" if r["etat"] == "present" else "dossier_non_horodate"
    action = T(f"{nb} fichiers -> {zip_.name}", f"{nb} files -> {zip_.name}")
    detail_ = T(f"Dossier : {chemin}\nArchive : {zip_}\nJeton d'horodatage : {r['texte']}",
                f"Folder: {chemin}\nArchive: {zip_}\nTimestamp token: {r['texte']}")
    if r["etat"] == "present":
        detail_ += T("\n\nGardez ce zip intact : la moindre modification annule la preuve.",
                     "\n\nKeep this zip untouched: any change voids the proof.")
    emettre({"fichier": chemin.name, "chemin": str(zip_), "statut": statut, "action": action,
             "verif": {"horodatage": {"etat": r["etat"], "texte": r["texte"]}}, "detail": detail_})
    return statut


def main():
    sys.stderr = sys.stdout  # un seul flux, lu en direct par l'interface
    p = argparse.ArgumentParser()
    p.add_argument("fichiers", nargs="+")
    p.add_argument("--hybride", action="store_true")
    p.add_argument("--id", default="XX-IA")
    p.add_argument("--outil", default="ComfyUI")
    p.add_argument("--auteur", default="")
    p.add_argument("--dossier", default="")
    p.add_argument("--verifier-seulement", action="store_true")
    p.add_argument("--horodater", action="store_true")
    p.add_argument("--tsa", default="")
    p.add_argument("--nettoyer", action="store_true")
    p.add_argument("--suffixe", default="")
    p.add_argument("--tdm", default="", choices=["", *droits.TDM])
    p.add_argument("--licence", default="", choices=["", *droits.LICENCES])
    a = p.parse_args()
    global _suffixe
    _suffixe = nettoyer_suffixe(a.suffixe)

    for outil in ("exiftool", "c2patool"):
        if shutil.which(outil) is None:
            script = "PREPARER_MAC.command" if sys.platform == "darwin" else "1_PREPARER_LA_CLE.bat"
            sys.exit(T(f"[ERREUR] {outil} introuvable : relancez {script}",
                       f"[ERROR] {outil} not found: run {script} again"))

    if not certificats.FUSION.exists():
        certificats.reconstruire_confiance()
    log(T("Signature : ", "Signature: ") + certificats.etat()["texte"])

    identifiant = a.id.strip()[:8] or "IA"
    source_type = HYBRIDE if a.hybride else GENERE
    dossier = Path(a.dossier) if a.dossier else None
    if a.verifier_seulement:
        log(T("Mode : verification seule (aucun fichier n'est modifie)", "Mode: check only (no file is modified)"))
    else:
        genre = T("creation hybride", "hybrid creation") if a.hybride else T("entierement genere", "fully generated")
        log(T(f"Mode : verification puis marquage | type : {genre} | identifiant : {identifiant}",
              f"Mode: check then mark | type: {genre} | identifier: {identifiant}"))
        log(T("Horodatage : ", "Timestamping: ")
            + (T("oui (Internet requis)", "yes (Internet required)") if a.horodater else T("non", "no")))
        log(T("Donnees de production IA : ", "AI production data: ")
            + (T("retirees", "removed") if a.nettoyer else T("conservees", "kept"))
            + T(" | fouille TDM : ", " | TDM: ") + droits.libelle_tdm(a.tdm)
            + T(" | licence : ", " | license: ")
            + (droits.LICENCES[a.licence][0] if a.licence else T("aucune", "none")))
        for ligne in droits.avertissements(a.tdm, a.licence, a.auteur):
            log(ligne)

    compte = {}
    for f in a.fichiers:
        chemin = Path(f)
        if chemin.is_dir():
            statut = traiter_dossier(chemin, a)
            compte[statut] = compte.get(statut, 0) + 1
            continue
        if chemin.name.lower().endswith((".tsr", ".horodatage.txt")):
            log(T(f"\n[ignore] {chemin.name} : c'est une preuve d'horodatage ; deposez le fichier horodate lui-meme.",
                  f"\n[skipped] {chemin.name}: this is a timestamp proof; drop the timestamped file itself."))
            continue
        if not chemin.is_file():
            log(T(f"\n[ignore] {chemin.name} : ce n'est pas un fichier", f"\n[skipped] {chemin.name}: not a file"))
            continue
        try:
            statut = traiter(chemin, a, source_type, identifiant, dossier)
        except Exception as e:
            statut = "erreur"
            log(T(f"  [ERREUR] {e}", f"  [ERROR] {e}"))
            emettre({"fichier": chemin.name, "chemin": str(chemin), "statut": "erreur",
                     "action": T("erreur", "error"), "verif": None, "detail": str(e)})
        compte[statut] = compte.get(statut, 0) + 1

    noms = {"marque": T("marque(s) et verifie(s)", "marked and checked"),
            "incomplet": T("marquage incomplet", "incomplete marking"),
            "deja_marque": T("deja marque(s), refuse(s)", "already marked, refused"),
            "non_marque": T("sans marquage", "without marks"),
            "dossier_horodate": T("dossier(s) horodate(s)", "folder(s) timestamped"),
            "dossier_non_horodate": T("dossier(s) zippe(s) sans horodatage", "folder(s) zipped without timestamp"),
            "erreur": T("en erreur", "with errors")}
    log(T("\nTermine : ", "\nDone: ")
        + (", ".join(f"{n} {noms[s]}" for s, n in compte.items()) or T("aucun fichier", "no file")))


if __name__ == "__main__":
    main()
