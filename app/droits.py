r"""
droits.py (kit portable v5) - Rights: text and data mining (TDM), Creative Commons
(droits : fouille de textes et de donnees, licences Creative Commons).

Each choice is written in two places:
  - XMP metadata, read by search engines and image software:
      plus:DataMining (PLUS / IPTC standard) for TDM,
      cc:license, xmpRights:WebStatement, UsageTerms, Marked for the license;
  - the C2PA manifest, covered by the signature (any later change is detected):
      "cawg.training-mining" for TDM, "cawg.metadata" for the license.
    It is also the only place available for formats ExifTool cannot write (WAV).
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from langue import T  # noqa: E402

PLUS = "http://ns.useplus.org/ldf/vocab/"
TDM = {"autoriser": ("DMI-ALLOWED", "allowed"), "interdire": ("DMI-PROHIBITED", "notAllowed")}
TDM_C2PA = "cawg.training-mining"
USAGES = ("cawg.data_mining", "cawg.ai_training", "cawg.ai_generative_training")

META_C2PA = "cawg.metadata"
CC = "https://creativecommons.org/"
LICENCES = {   # code : (nom court, adresse)
    "by": ("CC BY 4.0", CC + "licenses/by/4.0/"),
    "by-sa": ("CC BY-SA 4.0", CC + "licenses/by-sa/4.0/"),
    "by-nc": ("CC BY-NC 4.0", CC + "licenses/by-nc/4.0/"),
    "by-nc-sa": ("CC BY-NC-SA 4.0", CC + "licenses/by-nc-sa/4.0/"),
    "by-nd": ("CC BY-ND 4.0", CC + "licenses/by-nd/4.0/"),
    "by-nc-nd": ("CC BY-NC-ND 4.0", CC + "licenses/by-nc-nd/4.0/"),
    "cc0": ("CC0 1.0", CC + "publicdomain/zero/1.0/"),
}


def libelle_tdm(code):
    return {"autoriser": T("autorisee", "allowed"), "interdire": T("interdite", "prohibited"),
            "": T("non precisee", "not specified")}.get(code, code)


def libelle_licence(url):
    for nom, adresse in LICENCES.values():
        if url.replace("http://", "https://").rstrip("/") == adresse.rstrip("/"):
            return nom
    return url


def avertissements(tdm, licence, auteur):
    lignes = []
    if licence and tdm == "interdire":
        lignes.append(T(
            "  [attention] Licence Creative Commons ET fouille interdite : la licence autorise deja la copie\n"
            "      du fichier sous ses conditions, la portee de l'interdiction est donc discutable.",
            "  [warning] Creative Commons license AND mining prohibited: the license already allows copying\n"
            "      the file under its conditions, so the effect of the prohibition is debatable."))
    if licence and licence != "cc0" and not auteur:
        lignes.append(T(
            "  [attention] Licence CC sans auteur : remplissez le champ Auteur, sinon personne ne saura qui crediter.",
            "  [warning] CC license without an author: fill in the Author field, or nobody will know whom to credit."))
    return lignes


# ---------------------------------------------------------------- Ecriture

def options_exiftool(tdm, licence, auteur):
    """Arguments ExifTool (XMP) pour les choix de droits."""
    args = []
    if tdm:
        args.append(f"-XMP-plus:DataMining#={TDM[tdm][0]}")
    if licence:
        nom, url = LICENCES[licence]
        args += [f"-XMP-cc:License={url}", f"-XMP-xmpRights:WebStatement={url}",
                 f"-XMP-xmpRights:Marked={'False' if licence == 'cc0' else 'True'}",
                 f"-XMP-xmpRights:UsageTerms={nom} - {url}"]
        if auteur:
            args.append(f"-XMP-cc:AttributionName={auteur}")
    return args


def assertions_c2pa(tdm, licence, auteur):
    r = []
    if tdm:
        r.append({"label": TDM_C2PA, "data": {"entries": {u: {"use": TDM[tdm][1]} for u in USAGES}}})
    if licence:
        data = {"@context": {"cc": "http://creativecommons.org/ns#"}, "cc:license": LICENCES[licence][1]}
        if auteur:
            data["cc:attributionName"] = auteur
        r.append({"label": META_C2PA, "data": data, "kind": "Json"})
    return r


# ---------------------------------------------------------------- Lecture

def lire_exif(donnees):
    """(tdm, adresse de licence) depuis le JSON d'ExifTool."""
    tdm = licence = ""
    for k, v in donnees.items():
        if k.endswith(":DataMining"):
            code = str(v).rsplit("/", 1)[-1]
            tdm = {"DMI-ALLOWED": "autoriser", "DMI-PROHIBITED": "interdire", "DMI-UNSPECIFIED": ""}.get(code, code)
        elif k.endswith(":License"):
            licence = str(v)
    return tdm, licence


def lire_c2pa(assertions):
    tdm = licence = ""
    for a in assertions:
        label, data = a.get("label", ""), a.get("data", {})
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except ValueError:
                continue
        if label.startswith((TDM_C2PA, "c2pa.training-mining")):
            usages = {e.get("use") for e in data.get("entries", {}).values() if isinstance(e, dict)}
            tdm = ("autoriser" if usages == {"allowed"} else "interdire" if usages == {"notAllowed"}
                   else T("selon l'usage", "depends on use") if usages else "")
        elif label.startswith(META_C2PA):
            licence = str(data.get("cc:license", "") or licence)
    return tdm, licence
