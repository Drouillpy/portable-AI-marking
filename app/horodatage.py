r"""
horodatage.py (kit portable v4) - Horodatage RFC 3161 / RFC 3161 timestamping

Prouve qu'un fichier precis existait a une date donnee, avec une heure
certifiee par un tiers (service d'horodatage). Seule l'empreinte SHA-256 du
fichier est envoyee, jamais le fichier.

Pour un fichier "nom.ext", on enregistre a cote :
  nom.ext.tsr               reponse du service (jeton RFC 3161, format standard)
  nom.ext.horodatage.txt    resume lisible + commande de verification

Tout est optionnel et non bloquant : sans Internet, on le dit et on continue.

Commandes :
  python horodatage.py fichier [--tsa URL1;URL2]      horodater un fichier
  python horodatage.py dossier CHEMIN [--tsa ...]     zip date + horodatage
  python horodatage.py verifier fichier               controler le jeton .tsr
"""

import argparse
import datetime
import hashlib
import secrets
import sys
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from langue import T  # noqa: E402

# Services gratuits : le premier par defaut, le second en secours
SERVICES = ["http://timestamp.digicert.com", "https://freetsa.org/tsr"]
DELAI = 15  # secondes par service

ALGOS = {"sha256": hashlib.sha256, "sha384": hashlib.sha384, "sha512": hashlib.sha512, "sha1": hashlib.sha1}


def log(msg=""):
    print(msg, flush=True)


def services(texte):
    """'url1;url2' -> liste ; vide -> services par defaut."""
    liste = [u.strip() for u in (texte or "").replace(",", ";").split(";") if u.strip()]
    return liste or list(SERVICES)


def empreinte(chemin, algo="sha256"):
    h = ALGOS[algo]()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.digest()


def chemins_preuve(chemin):
    chemin = Path(chemin)
    return Path(str(chemin) + ".tsr"), Path(str(chemin) + ".horodatage.txt")


def date_texte(d):
    return d.astimezone(datetime.timezone.utc).strftime("%d/%m/%Y %H:%M:%S UTC")


# ---------------------------------------------------------------- demande

def demander(digest, url):
    """Envoie l'empreinte a un service RFC 3161. Renvoie (reponse DER, date)."""
    from asn1crypto import tsp
    nonce = secrets.randbits(63)
    requete = tsp.TimeStampReq({
        "version": 1,
        "message_imprint": {"hash_algorithm": {"algorithm": "sha256"}, "hashed_message": digest},
        "nonce": nonce,
        "cert_req": True,
    }).dump()
    req = urllib.request.Request(url, data=requete, method="POST", headers={
        "Content-Type": "application/timestamp-query", "User-Agent": "kit-marquage-ia"})
    with urllib.request.urlopen(req, timeout=DELAI) as r:
        donnees = r.read()
    reponse = tsp.TimeStampResp.load(donnees)
    statut = reponse["status"]["status"].native
    if statut not in ("granted", "granted_with_mods"):
        raise RuntimeError(T(f"le service a refuse la demande ({statut})", f"the service refused the request ({statut})"))
    info = reponse["time_stamp_token"]["content"]["encap_content_info"]["content"].parsed
    if info["message_imprint"]["hashed_message"].native != digest:
        raise RuntimeError(T("le jeton recu ne correspond pas au fichier", "the token received does not match the file"))
    if info["nonce"].native != nonce:
        raise RuntimeError(T("reponse invalide (nonce)", "invalid answer (nonce)"))
    return donnees, info["gen_time"].native


def horodater(chemin, liste_services=None):
    """Horodate un fichier. Renvoie un dict {etat, texte, ...} ; ne leve pas d'exception."""
    chemin = Path(chemin)
    digest = empreinte(chemin)
    erreurs = []
    for url in liste_services or SERVICES:
        try:
            donnees, date = demander(digest, url)
        except Exception as e:  # hors ligne, service indisponible, reponse invalide
            erreurs.append(f"{url} : {e.__class__.__name__}")
            continue
        tsr, txt = chemins_preuve(chemin)
        tsr.write_bytes(donnees)
        ecrire_resume(chemin, txt, digest.hex(), date, url)
        log(T(f"  Horodatage : {date_texte(date)} ({url})", f"  Timestamp: {date_texte(date)} ({url})"))
        log(T(f"      jeton : {tsr.name}", f"      token: {tsr.name}"))
        return {"etat": "present", "texte": f"{date_texte(date)}", "date": date.isoformat(), "service": url}
    log(T("  [info] Fichier non horodate (pas de connexion ou service indisponible) : ",
          "  [info] File not timestamped (no connection or service unavailable): ") + "; ".join(erreurs))
    return {"etat": "absent", "texte": T("non horodate (pas de connexion)", "not timestamped (no connection)")}


def _commande_openssl(nom, url):
    """Lignes 'verifier avec OpenSSL' adaptees au service qui a signe le jeton."""
    verif = f"openssl ts -verify -data \"{nom}\" -in \"{nom}.tsr\""
    u = url.lower()
    if "digicert" in u and sys.platform == "darwin":
        export = ("security find-certificate -c \"DigiCert Trusted Root G4\" -p "
                  "/System/Library/Keychains/SystemRootCertificates.keychain > DigiCertTrustedRootG4.pem")
        # l'OpenSSL de macOS ne lit pas lui-meme les certificats joints au jeton
        chaine = (f"openssl ts -reply -in \"{nom}.tsr\" -token_out | "
                  "openssl pkcs7 -inform DER -print_certs -out chaine.pem")
        return T(
            ["  - avec OpenSSL (present sur Mac) et le certificat racine DigiCert Trusted Root G4,",
             "    deja present dans macOS. Dans le Terminal, 1) l'exporter :",
             f"    {export}",
             "    2) Extraire les certificats intermediaires du jeton :",
             f"    {chaine}",
             "    3) Verifier :",
             f"    {verif} -CAfile DigiCertTrustedRootG4.pem -untrusted chaine.pem"],
            ["  - with OpenSSL (included in macOS) and the DigiCert Trusted Root G4 root",
             "    certificate, already in macOS. In the Terminal, 1) export it:",
             f"    {export}",
             "    2) Extract the intermediate certificates from the token:",
             f"    {chaine}",
             "    3) Check:",
             f"    {verif} -CAfile DigiCertTrustedRootG4.pem -untrusted chaine.pem"])
    if "digicert" in u:
        export = ("Get-ChildItem Cert:\\LocalMachine\\Root | Where-Object Subject -like "
                  "'CN=DigiCert Trusted Root G4,*' | ForEach-Object { '-----BEGIN CERTIFICATE-----'; "
                  "[Convert]::ToBase64String($_.RawData,'InsertLineBreaks'); '-----END CERTIFICATE-----' } | "
                  "Set-Content DigiCertTrustedRootG4.pem -Encoding ascii")
        return T(
            ["  - avec OpenSSL (fourni avec Git for Windows) et le certificat racine DigiCert",
             "    Trusted Root G4, deja present dans Windows. 1) L'exporter (PowerShell) :",
             f"    {export}",
             "    2) Verifier :",
             f"    {verif} -CAfile DigiCertTrustedRootG4.pem"],
            ["  - with OpenSSL (shipped with Git for Windows) and the DigiCert Trusted Root G4",
             "    root certificate, already in Windows. 1) Export it (PowerShell):",
             f"    {export}",
             "    2) Check:",
             f"    {verif} -CAfile DigiCertTrustedRootG4.pem"])
    if "freetsa" in u:
        return T(
            ["  - avec OpenSSL et les certificats de FreeTSA, a telecharger sur",
             "    https://freetsa.org/files/cacert.pem et https://freetsa.org/files/tsa.crt :",
             f"    {verif} -CAfile cacert.pem -untrusted tsa.crt"],
            ["  - with OpenSSL and FreeTSA's certificates, to download from",
             "    https://freetsa.org/files/cacert.pem and https://freetsa.org/files/tsa.crt:",
             f"    {verif} -CAfile cacert.pem -untrusted tsa.crt"])
    return T(
        [f"  - avec OpenSSL et le certificat racine du service ({url}), en .pem :",
         f"    {verif} -CAfile racine_du_service.pem"],
        [f"  - with OpenSSL and the service's root certificate ({url}), as .pem:",
         f"    {verif} -CAfile service_root.pem"])


def ecrire_resume(chemin, txt, sha, date, url):
    nom = chemin.name
    lignes = T(
        ["PREUVE D'HORODATAGE (RFC 3161)",
         "",
         f"Fichier      : {nom}",
         f"SHA-256      : {sha}",
         f"Date (UTC)   : {date_texte(date)}",
         f"Service      : {url}",
         f"Jeton        : {nom}.tsr",
         "",
         "Ce jeton prouve que ce fichier exact existait a cette date. La moindre",
         "modification du fichier (meme un octet) annule la preuve : gardez-le intact.",
         "Il ne prouve pas qui est l'auteur, ni que l'oeuvre est originale.",
         "",
         "Verifier :",
         "  - avec le kit : bouton \"Verifier un fichier...\" ;"],
        ["TIMESTAMP PROOF (RFC 3161)",
         "",
         f"File         : {nom}",
         f"SHA-256      : {sha}",
         f"Date (UTC)   : {date_texte(date)}",
         f"Service      : {url}",
         f"Token        : {nom}.tsr",
         "",
         "This token proves that this exact file existed at this date. Any change",
         "to the file (even one byte) voids the proof: keep it untouched.",
         "It does not prove who the author is, nor that the work is original.",
         "",
         "Check:",
         "  - with the kit: \"Check a file...\" button;"])
    lignes += _commande_openssl(nom, url)
    # write_text convertit deja "\n" en fin de ligne Windows
    txt.write_text("\n".join(lignes) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- verification

def _signataire(contenu, info_sig):
    """Certificat du service qui a signe le jeton (parmi ceux joints au jeton)."""
    sid = info_sig["sid"]
    for c in contenu["certificates"] or []:
        c = c.chosen
        if sid.name == "issuer_and_serial_number":
            if c.issuer == sid.chosen["issuer"] and c.serial_number == sid.chosen["serial_number"].native:
                return c
        elif c.key_identifier == sid.chosen.native:
            return c
    return None


def _verifier_signature(jeton):
    """Verifie la signature du service sur le jeton. Renvoie (ok, nom du service)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
    contenu = jeton["content"]
    info_sig = contenu["signer_infos"][0]
    algo = info_sig["digest_algorithm"]["algorithm"].native
    tst = contenu["encap_content_info"]["content"].contents
    attrs = info_sig["signed_attrs"]
    digest_attendu = next(a["values"][0].native for a in attrs if a["type"].native == "message_digest")
    if ALGOS[algo](tst).digest() != digest_attendu:
        return False, ""
    cert_asn1 = _signataire(contenu, info_sig)
    if cert_asn1 is None:
        return False, ""
    cert = x509.load_der_x509_certificate(cert_asn1.dump())
    donnees = b"\x31" + attrs.dump()[1:]  # les attributs signes sont signes comme un SET
    h = {"sha256": hashes.SHA256(), "sha384": hashes.SHA384(), "sha512": hashes.SHA512(), "sha1": hashes.SHA1()}[algo]
    cle = cert.public_key()
    signature = info_sig["signature"].native
    try:
        if isinstance(cle, rsa.RSAPublicKey):
            if info_sig["signature_algorithm"].signature_algo == "rsassa_pss":
                cle.verify(signature, donnees, padding.PSS(padding.MGF1(h), padding.PSS.AUTO), h)
            else:
                cle.verify(signature, donnees, padding.PKCS1v15(), h)
        elif isinstance(cle, ec.EllipticCurvePublicKey):
            cle.verify(signature, donnees, ec.ECDSA(h))
        else:
            return False, ""
    except Exception:
        return False, ""
    return True, cert_asn1.subject.native.get("common_name", "") or cert_asn1.subject.human_friendly


def verifier(chemin):
    """Controle le jeton .tsr place a cote du fichier. Renvoie {etat, texte}."""
    tsr, _ = chemins_preuve(chemin)
    if not tsr.exists():
        return {"etat": "absent", "texte": T("aucun jeton .tsr", "no .tsr token")}
    try:
        from asn1crypto import cms, tsp
        donnees = tsr.read_bytes()
        try:
            jeton = tsp.TimeStampResp.load(donnees)["time_stamp_token"]
            jeton["content"]  # force la lecture
        except Exception:
            jeton = cms.ContentInfo.load(donnees)  # jeton seul (sans enveloppe de reponse)
        info = jeton["content"]["encap_content_info"]["content"].parsed
        algo = info["message_imprint"]["hash_algorithm"]["algorithm"].native
        attendu = info["message_imprint"]["hashed_message"].native
        date = info["gen_time"].native
    except Exception as e:
        return {"etat": "erreur", "texte": T(f"jeton .tsr illisible ({e.__class__.__name__})",
                                             f"unreadable .tsr token ({e.__class__.__name__})")}
    if empreinte(chemin, algo) != attendu:
        return {"etat": "altere", "texte": T("Le fichier ne correspond plus au jeton (modifie apres horodatage)",
                                             "The file no longer matches the token (modified after timestamping)"),
                "date": date.isoformat()}
    ok, service = _verifier_signature(jeton)
    if not ok:
        return {"etat": "altere", "texte": T("jeton .tsr invalide (signature du service incorrecte)",
                                             "invalid .tsr token (wrong service signature)")}
    return {"etat": "present", "texte": T(f"valide : {date_texte(date)} ({service})", f"valid: {date_texte(date)} ({service})"),
            "date": date.isoformat()}


# ---------------------------------------------------------------- dossier

def zipper(dossier, destination=None):
    """Cree NomDuDossier_AAAA-MM-JJ_HHMM.zip a cote du dossier (sans le modifier)."""
    dossier = Path(dossier).resolve()
    destination = Path(destination) if destination else dossier.parent
    base = f"{dossier.name}_{datetime.datetime.now():%Y-%m-%d_%H%M}"
    zip_ = destination / f"{base}.zip"
    n = 2
    while zip_.exists():
        zip_ = destination / f"{base}_{n}.zip"
        n += 1
    nb = 0
    with zipfile.ZipFile(zip_, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for f in sorted(dossier.rglob("*")):
            if f.is_file() and f.resolve() != zip_.resolve():
                z.write(f, Path(dossier.name) / f.relative_to(dossier))
                nb += 1
    return zip_, nb


def horodater_dossier(dossier, liste_services=None, destination=None):
    log(T(f"\n> Dossier de projet : {Path(dossier).name}", f"\n> Project folder: {Path(dossier).name}"))
    zip_, nb = zipper(dossier, destination)
    log(T(f"  Archive creee : {zip_.name} ({nb} fichiers, dossier d'origine non modifie)",
          f"  Archive created: {zip_.name} ({nb} files, original folder not modified)"))
    resultat = horodater(zip_, liste_services)
    if resultat["etat"] == "present":
        log(T("  Gardez ce zip intact : la moindre modification annule la preuve.",
              "  Keep this zip untouched: any change voids the proof."))
    return zip_, nb, resultat


def main():
    sys.stderr = sys.stdout
    p = argparse.ArgumentParser()
    p.add_argument("commande", help="fichier a horodater, 'dossier' ou 'verifier'")
    p.add_argument("cible", nargs="?")
    p.add_argument("--tsa", default="")
    a = p.parse_args()
    if a.commande == "verifier":
        r = verifier(a.cible)
        log(r["texte"])
        sys.exit(0 if r["etat"] == "present" else 1)
    if a.commande == "dossier":
        _, _, r = horodater_dossier(a.cible, services(a.tsa))
    else:
        r = horodater(a.commande, services(a.tsa))
    sys.exit(0 if r["etat"] == "present" else 1)


if __name__ == "__main__":
    main()
