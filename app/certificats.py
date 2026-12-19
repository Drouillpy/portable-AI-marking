r"""
certificats.py (kit portable v3) - Gestion de la signature C2PA

Dossier "certificats" du kit :
  signature.json          mode de signature actif (test / maison / charge)
  actif\chaine.pem        certificat de signature + chaine (sauf mode test)
  actif\cle.pem           cle privee de signature (A PROTEGER)
  autorite\ca.pem         certificat de votre autorite maison (a partager)
  autorite\ca_cle.pem     cle privee de l'autorite (A PROTEGER, ne pas partager)
  confiance\officielle.pem   liste de confiance officielle C2PA
  confiance\importees\*.pem  autorites importees (celles d'autres personnes)
  confiance\c2pa-trust-list.pem  fusion des trois, lue par c2patool

Commandes :
  python certificats.py etat
  python certificats.py creer --nom "Prenom Nom" [--organisation "Studio"]
  python certificats.py charger --fichier certificat.p12   (mot de passe sur l'entree standard)
  python certificats.py charger --cert chaine.pem --cle cle.pem
  python certificats.py test
  python certificats.py importer --fichier autorite.pem
  python certificats.py exporter --fichier destination.pem
  python certificats.py liste                 (met a jour la liste officielle, Internet)
  python certificats.py autorites             (affiche toutes les autorites reconnues)

Chaque commande affiche des lignes lisibles puis une ligne "@@{json}" d'etat.
"""

import argparse
import datetime
import json
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

# Le Python portable n'ajoute pas le dossier du script aux imports
sys.path.insert(0, str(Path(__file__).resolve().parent))
from langue import T  # noqa: E402

RACINE = Path(__file__).resolve().parent.parent
DOSSIER = RACINE / "certificats"
ACTIF = DOSSIER / "actif"
AUTORITE = DOSSIER / "autorite"
CONFIANCE = DOSSIER / "confiance"
IMPORTEES = CONFIANCE / "importees"
REGLAGES_C2PA = CONFIANCE / "c2pa.toml"      # c2patool lit c2pa-trust-list.pem a cote
FUSION = CONFIANCE / "c2pa-trust-list.pem"
OFFICIELLE = CONFIANCE / "officielle.pem"
SIGNATURE = DOSSIER / "signature.json"
URL_LISTE = ("https://raw.githubusercontent.com/c2pa-org/conformance-public/"
             "refs/heads/main/trust-list/C2PA-TRUST-LIST.pem")

OID_DOCUMENT_SIGNING = "1.3.6.1.5.5.7.3.36"


def fichiers_importes():
    """Autorites importees, sans les fichiers caches "._nom" que macOS cree sur les cles USB."""
    return sorted(f for f in IMPORTEES.glob("*.pem") if not f.name.startswith("."))


def ecrire_cle(chemin, donnees):
    """Cle privee : lisible par vous seul (sans effet sous Windows et sur une cle USB exFAT)."""
    chemin.write_bytes(donnees)
    chemin.chmod(0o600)


def log(msg=""):
    print(msg, flush=True)


# ---------------------------------------------------------------- etat

def lire_signature():
    try:
        return json.loads(SIGNATURE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"mode": "test"}


def ecrire_signature(info):
    DOSSIER.mkdir(parents=True, exist_ok=True)
    SIGNATURE.write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")


def options_signature():
    """Champs a ajouter au manifeste C2PA (vide = signataire non reconnu, certificat d'essai de c2patool)."""
    info = lire_signature()
    if info.get("mode") in ("maison", "charge") and (ACTIF / "cle.pem").exists():
        opts = {"alg": info["alg"], "private_key": str(ACTIF / "cle.pem"),
                "sign_cert": str(ACTIF / "chaine.pem")}
        if info.get("horodatage"):
            opts["ta_url"] = info["horodatage"]
        return opts
    return {}


def autorites_maison():
    """Certificats des autorites maison connues : la sienne + celles importees."""
    from cryptography import x509
    res = []
    fichiers = [AUTORITE / "ca.pem"] + fichiers_importes()
    for f in fichiers:
        if f.exists():
            try:
                for c in x509.load_pem_x509_certificates(f.read_bytes()):
                    res.append((c, "maison" if f.parent == AUTORITE else "importee"))
            except ValueError:
                pass
    return res


def libelle_genre(genre):
    """Libelle d'une origine d'autorite : maison / importee / officielle."""
    return {"maison": T("votre autorite", "your authority"),
            "importee": T("autorite importee", "imported authority"),
            "officielle": T("liste officielle C2PA", "official C2PA list")}.get(genre, genre)


def nom_certificat(c):
    from cryptography.x509.oid import NameOID
    cn = c.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
    o = c.subject.get_attributes_for_oid(NameOID.ORGANIZATION_NAME)
    nom = cn[0].value if cn else c.subject.rfc4514_string()
    return f"{nom} ({o[0].value})" if o and o[0].value not in nom else nom


def etat():
    info = lire_signature()
    mode = info.get("mode", "test")
    if mode == "test" or not (ACTIF / "cle.pem").exists():
        texte = T("Signataire anonyme : signature valide mais non reconnue (certificat d'essai de c2patool)",
                  "Anonymous signer: valid signature but not recognized (c2patool trial certificate)")
        mode = "test"
    elif mode == "maison":
        texte = T(f"Autorite maison : {info.get('signataire', '?')} (reconnu par ce kit)",
                  f"Home authority: {info.get('signataire', '?')} (recognized by this kit)")
    else:
        texte = T(f"Certificat charge : {info.get('signataire', '?')} - emis par {info.get('emetteur', '?')}",
                  f"Loaded certificate: {info.get('signataire', '?')} - issued by {info.get('emetteur', '?')}")
    if mode != "test" and info.get("expire"):
        texte += T(f" - expire le {info['expire']}", f" - expires {info['expire']}")
    n_off = OFFICIELLE.read_text(encoding="ascii", errors="ignore").count("BEGIN CERTIFICATE") \
        if OFFICIELLE.exists() else 0
    return {"mode": mode, "texte": texte, "autorite": (AUTORITE / "ca.pem").exists(),
            "importees": len(fichiers_importes()),
            "officielle": n_off}


def emettre_etat():
    print("@@" + json.dumps(etat(), ensure_ascii=True), flush=True)


# ---------------------------------------------------------------- confiance

def reconstruire_confiance():
    """Fusionne liste officielle + autorites maison dans le fichier lu par c2patool."""
    CONFIANCE.mkdir(parents=True, exist_ok=True)
    IMPORTEES.mkdir(parents=True, exist_ok=True)
    morceaux = []
    for f in [OFFICIELLE, AUTORITE / "ca.pem", *fichiers_importes()]:
        if f.exists():
            morceaux.append(f.read_text(encoding="ascii", errors="ignore").strip())
    FUSION.write_text("\n".join(m for m in morceaux if m) + "\n", encoding="ascii")
    if not REGLAGES_C2PA.exists():
        REGLAGES_C2PA.write_text("# Reglages c2patool du kit (la liste de confiance est a cote)\n",
                                 encoding="utf-8")


def maj_liste():
    log(T("Telechargement de la liste de confiance officielle C2PA...",
          "Downloading the official C2PA trust list..."))
    with urllib.request.urlopen(URL_LISTE, timeout=30) as r:
        donnees = r.read().decode("ascii", errors="ignore")
    n = donnees.count("BEGIN CERTIFICATE")
    if n == 0:
        raise RuntimeError(T("fichier recu invalide (aucun certificat)", "invalid file received (no certificate)"))
    CONFIANCE.mkdir(parents=True, exist_ok=True)
    OFFICIELLE.write_text(donnees, encoding="ascii")
    reconstruire_confiance()
    log(T(f"Liste officielle a jour : {n} autorites reconnues.",
          f"Official list up to date: {n} recognized authorities."))


# ---------------------------------------------------------------- creation

def _nom(cn, organisation):
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    attrs = [x509.NameAttribute(NameOID.COMMON_NAME, cn)]
    if organisation:
        attrs.append(x509.NameAttribute(NameOID.ORGANIZATION_NAME, organisation))
    attrs.append(x509.NameAttribute(NameOID.COUNTRY_NAME, "FR"))
    return x509.Name(attrs)


def _pem(c):
    from cryptography.hazmat.primitives import serialization
    return c.public_bytes(serialization.Encoding.PEM)


def _cle_pem(cle):
    from cryptography.hazmat.primitives import serialization
    return cle.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption())


def _usages(signature, autorite):
    from cryptography import x509
    return x509.KeyUsage(digital_signature=signature, content_commitment=False, key_encipherment=False,
                         data_encipherment=False, key_agreement=False, key_cert_sign=autorite,
                         crl_sign=autorite, encipher_only=False, decipher_only=False)


def creer(nom, organisation):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    nom = nom.strip()
    organisation = organisation.strip()
    if not nom:
        raise RuntimeError(T("indiquez au moins votre nom", "enter at least your name"))
    # c2patool rejette (claimSignature.mismatch) un certificat sans champ
    # Organisation : sans organisation saisie, on y met le nom.
    organisation = organisation or nom
    maintenant = datetime.datetime.now(datetime.timezone.utc)
    debut = maintenant - datetime.timedelta(minutes=10)

    # 1. Autorite maison : creee une seule fois, puis reutilisee. Ainsi les
    #    fichiers deja signes restent reconnus quand on renouvelle le certificat.
    AUTORITE.mkdir(parents=True, exist_ok=True)
    if (AUTORITE / "ca.pem").exists() and (AUTORITE / "ca_cle.pem").exists():
        ca = x509.load_pem_x509_certificate((AUTORITE / "ca.pem").read_bytes())
        ca_cle = serialization.load_pem_private_key((AUTORITE / "ca_cle.pem").read_bytes(), None)
        log(T(f"Autorite maison existante reutilisee : {nom_certificat(ca)}",
              f"Existing home authority reused: {nom_certificat(ca)}"))
    else:
        ca_cle = ec.generate_private_key(ec.SECP256R1())
        ca_nom = _nom(T(f"Autorite maison - {organisation}", f"Home authority - {organisation}"), organisation)
        ca = (x509.CertificateBuilder().subject_name(ca_nom).issuer_name(ca_nom)
              .public_key(ca_cle.public_key()).serial_number(x509.random_serial_number())
              .not_valid_before(debut).not_valid_after(maintenant + datetime.timedelta(days=20 * 365))
              .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
              .add_extension(_usages(False, True), critical=True)
              .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_cle.public_key()), critical=False)
              .sign(ca_cle, hashes.SHA256()))
        (AUTORITE / "ca.pem").write_bytes(_pem(ca))
        ecrire_cle(AUTORITE / "ca_cle.pem", _cle_pem(ca_cle))
        log(T(f"Autorite maison creee : {nom_certificat(ca)} (valable 20 ans)",
              f"Home authority created: {nom_certificat(ca)} (valid 20 years)"))

    # 2. Certificat de signature delivre par cette autorite
    cle = ec.generate_private_key(ec.SECP256R1())
    fin = min(maintenant + datetime.timedelta(days=5 * 365), ca.not_valid_after_utc)
    cert = (x509.CertificateBuilder().subject_name(_nom(nom, organisation)).issuer_name(ca.subject)
            .public_key(cle.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(debut).not_valid_after(fin)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(_usages(True, False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([x509.ObjectIdentifier(OID_DOCUMENT_SIGNING)]), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(cle.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_cle.public_key()), critical=False)
            .sign(ca_cle, hashes.SHA256()))
    installer(cert, [ca], cle, "maison")
    log(T(f"Certificat de signature cree : {nom_certificat(cert)} (valable jusqu'au {fin:%d/%m/%Y})",
          f"Signing certificate created: {nom_certificat(cert)} (valid until {fin:%d/%m/%Y})"))


# ---------------------------------------------------------------- chargement

def _meme_cle(publique_a, publique_b):
    from cryptography.hazmat.primitives import serialization
    f = (serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return publique_a.public_bytes(*f) == publique_b.public_bytes(*f)


def _alg(cle):
    from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa
    if isinstance(cle, ec.EllipticCurvePrivateKey):
        return {"secp256r1": "es256", "secp384r1": "es384", "secp521r1": "es512"}.get(cle.curve.name)
    if isinstance(cle, rsa.RSAPrivateKey):
        return "ps256"
    if isinstance(cle, ed25519.Ed25519PrivateKey):
        return "ed25519"
    return None


def installer(cert, chaine, cle, mode, horodatage=""):
    """Ecrit le certificat actif, verifie qu'il signe vraiment, puis l'active."""
    alg = _alg(cle)
    if alg is None:
        raise RuntimeError(T("type de cle non pris en charge (EC P-256/384/521, RSA ou Ed25519 attendu)",
                             "unsupported key type (EC P-256/384/521, RSA or Ed25519 expected)"))
    maintenant = datetime.datetime.now(datetime.timezone.utc)
    if cert.not_valid_after_utc < maintenant:
        raise RuntimeError(T(f"certificat expire le {cert.not_valid_after_utc:%d/%m/%Y}",
                             f"certificate expired on {cert.not_valid_after_utc:%d/%m/%Y}"))
    if not _meme_cle(cert.public_key(), cle.public_key()):
        raise RuntimeError(T("la cle privee ne correspond pas au certificat",
                             "the private key does not match the certificate"))

    reconstruire_confiance()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "chaine.pem").write_bytes(_pem(cert) + b"".join(_pem(c) for c in chaine))
        ecrire_cle(tmp / "cle.pem", _cle_pem(cle))
        resultat = essai_signature(tmp / "chaine.pem", tmp / "cle.pem", alg, horodatage)
        ACTIF.mkdir(parents=True, exist_ok=True)
        shutil.copy2(tmp / "chaine.pem", ACTIF / "chaine.pem")
        shutil.copy2(tmp / "cle.pem", ACTIF / "cle.pem")

    from cryptography.x509.oid import NameOID
    emetteur = cert.issuer.get_attributes_for_oid(NameOID.COMMON_NAME)
    ecrire_signature({
        "mode": mode, "alg": alg, "signataire": nom_certificat(cert),
        "emetteur": emetteur[0].value if emetteur else cert.issuer.rfc4514_string(),
        "expire": f"{cert.not_valid_after_utc:%d/%m/%Y}", "horodatage": horodatage,
    })
    log(T(f"Essai de signature : {resultat}", f"Test signature: {resultat}"))


def essai_signature(chaine, cle, alg, horodatage):
    """Signe une petite image avec le certificat : c2patool refuse un certificat inadapte."""
    from PIL import Image
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        Image.new("RGB", (64, 64), (120, 140, 160)).save(tmp / "essai.png")
        manifeste = {"claim_generator": "Essai kit v3", "alg": alg,
                     "private_key": str(cle), "sign_cert": str(chaine),
                     "assertions": [{"label": "c2pa.actions", "data": {"actions": [{
                         "action": "c2pa.created",
                         "digitalSourceType": "http://cv.iptc.org/newscodes/digitalsourcetype/digitalArt"}]}}]}
        if horodatage:
            manifeste["ta_url"] = horodatage
        (tmp / "m.json").write_text(json.dumps(manifeste), encoding="utf-8")
        r = subprocess.run(["c2patool", "--settings", str(REGLAGES_C2PA), str(tmp / "essai.png"),
                            "-m", str(tmp / "m.json"), "-o", str(tmp / "signe.png"), "-f"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            raise RuntimeError(T("c2patool refuse ce certificat : ", "c2patool refuses this certificate: ")
                               + (r.stderr.strip() or r.stdout.strip())[-300:])
        try:
            store = json.loads(r.stdout)
        except ValueError:
            store = {}
    v = store.get("validation_state", "")
    if v == "Invalid":
        codes = [s.get("code", "") for s in store.get("validation_status", [])]
        msg = T("la signature d'essai est invalide : ", "the test signature is invalid: ") + ", ".join(codes)
        if "claimSignature.mismatch" in codes:
            msg += T(" (c2patool exige un champ Organisation (O) dans le certificat de signature)",
                     " (c2patool requires an Organization (O) field in the signing certificate)")
        raise RuntimeError(msg)
    return {"Trusted": T("OK, signataire reconnu", "OK, recognized signer"),
            "Valid": T("OK, mais signataire NON reconnu (autorite absente de la liste de confiance)",
                       "OK, but signer NOT recognized (authority missing from the trust list)")}.get(v, v or "OK")


def charger(fichier=None, cert_pem=None, cle_pem=None, horodatage=""):
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.serialization import pkcs12

    if fichier:
        # PowerShell / .NET peuvent ajouter un BOM invisible en tete : on le retire
        mot_de_passe = sys.stdin.readline().lstrip("﻿").rstrip("\r\n").encode("utf-8")
        donnees = Path(fichier).read_bytes()
        try:
            cle, cert, autres = pkcs12.load_key_and_certificates(donnees, mot_de_passe or None)
        except ValueError:
            raise RuntimeError(T("mot de passe incorrect ou fichier .p12/.pfx invalide",
                                 "wrong password or invalid .p12/.pfx file"))
        if cle is None or cert is None:
            raise RuntimeError(T("le fichier ne contient pas de cle privee et de certificat",
                                 "the file does not contain a private key and a certificate"))
        chaine = list(autres or [])
    else:
        certs = x509.load_pem_x509_certificates(Path(cert_pem).read_bytes())
        cle = serialization.load_pem_private_key(Path(cle_pem).read_bytes(), None)
        # le certificat de la cle en premier, puis le reste de la chaine
        cert = next((c for c in certs if _meme_cle(c.public_key(), cle.public_key())), None)
        if cert is None:
            raise RuntimeError(T("aucun certificat du fichier ne correspond a la cle privee",
                                 "no certificate in the file matches the private key"))
        chaine = [c for c in certs if c is not cert]
    # une autorite racine n'a pas a figurer dans la chaine signee
    chaine = [c for c in chaine if c.subject != c.issuer]
    installer(cert, chaine, cle, "charge", horodatage)
    log(T(f"Certificat charge : {nom_certificat(cert)}", f"Certificate loaded: {nom_certificat(cert)}"))


# ---------------------------------------------------------------- partage

def importer(fichier):
    from cryptography import x509
    donnees = Path(fichier).read_bytes()
    try:
        certs = x509.load_pem_x509_certificates(donnees)
    except ValueError:
        certs = [x509.load_der_x509_certificate(donnees)]  # .cer / .crt binaire
    IMPORTEES.mkdir(parents=True, exist_ok=True)
    for c in certs:
        contraintes = c.extensions.get_extension_for_class(x509.BasicConstraints).value \
            if any(isinstance(e.value, x509.BasicConstraints) for e in c.extensions) else None
        if not (contraintes and contraintes.ca):
            raise RuntimeError(T(f"{nom_certificat(c)} n'est pas une autorite (certificat d'autorite attendu)",
                                 f"{nom_certificat(c)} is not an authority (authority certificate expected)"))
        from cryptography.hazmat.primitives import hashes
        empreinte = c.fingerprint(hashes.SHA256()).hex()[:16]
        (IMPORTEES / f"{empreinte}.pem").write_bytes(_pem(c))
        log(T(f"Autorite de confiance ajoutee : {nom_certificat(c)}", f"Trusted authority added: {nom_certificat(c)}"))
    reconstruire_confiance()


def exporter(destination):
    if not (AUTORITE / "ca.pem").exists():
        raise RuntimeError(T("aucune autorite maison : creez-la d'abord", "no home authority: create it first"))
    shutil.copy2(AUTORITE / "ca.pem", destination)
    log(T(f"Autorite exportee (sans cle privee) : {destination}",
          f"Authority exported (without private key): {destination}"))


def lister_autorites():
    """Une ligne par autorite reconnue : AUT<tab>origine<tab>nom<tab>organisation<tab>pays<tab>fin<tab>expiree.

    origine = maison / importee / officielle ; expiree = 1 ou 0. L'interface traduit.
    """
    from cryptography import x509
    from cryptography.x509.oid import NameOID

    def champ(c, oid):
        v = c.subject.get_attributes_for_oid(oid)
        return str(v[0].value) if v else ""

    sources = [(AUTORITE / "ca.pem", "maison")]
    sources += [(f, "importee") for f in fichiers_importes()]
    sources += [(OFFICIELLE, "officielle")]
    n = 0
    for f, origine in sources:
        if not f.exists():
            continue
        try:
            certs = x509.load_pem_x509_certificates(f.read_bytes())
        except ValueError:
            continue
        for c in certs:
            nom = champ(c, NameOID.COMMON_NAME) or c.subject.rfc4514_string()
            org = champ(c, NameOID.ORGANIZATION_NAME)
            pays = champ(c, NameOID.COUNTRY_NAME)
            fin = c.not_valid_after_utc
            expiree = "1" if fin < datetime.datetime.now(datetime.timezone.utc) else "0"
            print("\t".join(["AUT", origine, nom, org, pays, f"{fin:%d/%m/%Y}", expiree]), flush=True)
            n += 1
    log(T(f"{n} autorites reconnues par ce kit.", f"{n} authorities recognized by this kit."))


def revenir_test():
    info = lire_signature()
    info["mode"] = "test"
    ecrire_signature(info)
    for f in ("chaine.pem", "cle.pem"):
        (ACTIF / f).unlink(missing_ok=True)
    log(T("Signature sans votre nom : signataire anonyme (certificat d'essai de c2patool).",
          "Signing without your name: anonymous signer (c2patool trial certificate)."))


# ---------------------------------------------------------------- main

def main():
    sys.stderr = sys.stdout
    p = argparse.ArgumentParser()
    p.add_argument("commande", choices=["etat", "creer", "charger", "test", "importer", "exporter", "liste", "autorites"])
    p.add_argument("--nom", default="")
    p.add_argument("--organisation", default="")
    p.add_argument("--fichier", default="")
    p.add_argument("--cert", default="")
    p.add_argument("--cle", default="")
    p.add_argument("--horodatage", default="")
    a = p.parse_args()
    ok = True
    try:
        if a.commande == "creer":
            creer(a.nom, a.organisation)
        elif a.commande == "charger":
            if a.fichier:
                charger(fichier=a.fichier, horodatage=a.horodatage)
            else:
                charger(cert_pem=a.cert, cle_pem=a.cle, horodatage=a.horodatage)
        elif a.commande == "test":
            revenir_test()
        elif a.commande == "importer":
            importer(a.fichier)
        elif a.commande == "exporter":
            exporter(a.fichier)
        elif a.commande == "liste":
            maj_liste()
        elif a.commande == "autorites":
            lister_autorites()
        else:
            reconstruire_confiance()
    except Exception as e:
        ok = False
        log(T(f"[ERREUR] {e}", f"[ERROR] {e}"))
    emettre_etat()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
