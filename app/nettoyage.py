r"""
nettoyage.py (kit portable v5) - AI production data: find it, remove it
(donnees de production IA : les trouver, les retirer).

"Production data" = what generation tools write in the files: ComfyUI
workflow and prompt, Forge / A1111 parameters, WanGP settings, seeds,
samplers, LoRA lists... Everything else is kept: EXIF (camera, date...),
IPTC, author, copyright, color profile, ordinary comments.

A field is removed when its NAME is one used by a generation tool, or when
its CONTENT looks like generation settings. So an EXIF comment written by a
person is kept, and the same EXIF field holding a Forge prompt is removed.

Only the working copy is modified, never the original.
"""

import json
import mmap
import re
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# Noms de champs propres aux outils de generation (minuscules, sans separateurs)
NOMS_PRODUCTION = {
    "prompt", "workflow", "parameters", "negativeprompt", "generationdata",
    "sdmetadata", "dream", "invokeaimetadata", "invokeaigraph", "invokeaiworkflow",
    "fooocusscheme", "suiimageparams", "swarmuiparams", "comfyuiworkflow",
}

# Cles JSON : une seule suffit...
CLES_SURES = {
    "class_type", "num_inference_steps", "sampler_name", "cfg_scale", "guidance_scale",
    "sui_image_params", "activated_loras", "loras_multipliers", "flow_shift",
    "sample_solver", "last_node_id", "negative_prompt", "denoising_strength",
}
# ... ou au moins deux parmi celles-ci (trop courantes pour etre sures isolement)
CLES_INDICES = {"prompt", "seed", "steps", "sampler", "scheduler", "cfg", "nodes", "links",
                "lora", "loras", "uc"}

TEXTE_PRODUCTION = re.compile(
    r"\bSteps: ?\d+,.*\b(Sampler|Seed|CFG scale|Schedule type)\b"  # Forge / A1111
    r"|\bNegative prompt: "
    r"|\bJob ID: ?[0-9a-f]{8}-[0-9a-f]{4}"                         # Midjourney
    r"|<lora:[^>]+>",
    re.IGNORECASE | re.DOTALL)

# Filet de securite : marqueurs cherches dans les octets du fichier final
MARQUEURS = ['"class_type"', '"num_inference_steps"', '"last_node_id"', '"sampler_name"',
             "Negative prompt: ", "CFG scale: "]

# Groupes ExifTool qui decrivent le fichier ou nos marquages, jamais une note de production
GROUPES_IGNORES = ("ExifTool", "System", "File", "Composite", "JUMBF", "CBOR", "C2PA", "JSON",
                   "XMP-iptcExt", "XMP-plus", "XMP-cc", "XMP-xmpRights", "ICC", "Track")


def _normaliser(nom):
    return re.sub(r"[^a-z0-9]", "", nom.lower())


def _cles(objet, profondeur=0):
    if profondeur > 4:
        return set()
    r = set()
    if isinstance(objet, dict):
        for k, v in objet.items():
            r.add(str(k).lower())
            r |= _cles(v, profondeur + 1)
    elif isinstance(objet, list):
        for v in objet[:50]:
            r |= _cles(v, profondeur + 1)
    return r


def contenu_production(valeur):
    """Le contenu ressemble-t-il a des reglages de generation ?"""
    if isinstance(valeur, (list, dict)):
        cles = _cles(valeur)
        return bool(cles & CLES_SURES) or len(cles & CLES_INDICES) >= 2
    texte = str(valeur).strip("\x00 \r\n\t")
    if TEXTE_PRODUCTION.search(texte):
        return True
    # JSON seul, ou precede d'un nom ("prompt:{...}", "workflow:{...}" : WEBP de ComfyUI)
    m = re.match(r"(?:[\w \-]{1,40}:)?\s*([\[{].*)\Z", texte, re.DOTALL)
    if not m:
        return False
    try:
        return contenu_production(json.loads(m.group(1)))
    except ValueError:  # JSON tronque ou invalide (ComfyUI ecrit parfois NaN mal forme)
        trouvees = {c.lower() for c in re.findall(r'"([\w ]+)"\s*:', m.group(1))}
        return bool(trouvees & CLES_SURES) or len(trouvees & CLES_INDICES) >= 2


def est_production(nom, valeur):
    return _normaliser(nom) in NOMS_PRODUCTION or contenu_production(valeur)


# ---------------------------------------------------------------- PNG

SIGNATURE_PNG = b"\x89PNG\r\n\x1a\n"
BLOCS_TEXTE = (b"tEXt", b"zTXt", b"iTXt")


def blocs_png(fichier):
    d = Path(fichier).read_bytes()
    if d[:8] != SIGNATURE_PNG:
        raise ValueError("PNG")
    p, blocs = 8, []
    while p + 12 <= len(d):
        n = struct.unpack(">I", d[p:p + 4])[0]
        blocs.append((d[p + 4:p + 8], d[p + 8:p + 8 + n]))
        p += 12 + n
    return blocs


def ecrire_png(fichier, blocs):
    with open(fichier, "wb") as f:
        f.write(SIGNATURE_PNG)
        for t, c in blocs:
            f.write(struct.pack(">I", len(c)) + t + c + struct.pack(">I", zlib.crc32(t + c) & 0xFFFFFFFF))


def texte_png(type_, contenu):
    """(cle, texte) d'un bloc texte PNG."""
    cle, _, reste = contenu.partition(b"\0")
    nom = cle.decode("latin-1")
    try:
        if type_ == b"tEXt":
            return nom, reste.decode("utf-8", errors="replace")
        if type_ == b"zTXt":
            return nom, zlib.decompress(reste[1:]).decode("utf-8", errors="replace")
        compresse, reste = reste[0], reste[2:]
        _, _, reste = reste.partition(b"\0")   # langue
        _, _, reste = reste.partition(b"\0")   # cle traduite
        return nom, (zlib.decompress(reste) if compresse else reste).decode("utf-8", errors="replace")
    except (zlib.error, IndexError):
        return nom, ""


def _bloc_production(type_, contenu):
    if type_ not in BLOCS_TEXTE:
        return None
    nom, texte = texte_png(type_, contenu)
    # le XMP est traite champ par champ avec ExifTool
    return nom if nom != "XML:com.adobe.xmp" and est_production(nom, texte) else None


def recopier_textes_png(source, cible):
    """Remet les blocs texte de l'original (perdus quand l'image est reecrite)."""
    textes = [b for b in blocs_png(source)
              if b[0] in BLOCS_TEXTE and not b[1].startswith(b"XML:com.adobe.xmp\0")]
    if textes:
        blocs = blocs_png(cible)
        ecrire_png(cible, blocs[:1] + textes + blocs[1:])


# ---------------------------------------------------------------- WAV

def _blocs_riff(d, p, fin):
    blocs = []
    while p + 8 <= fin:
        n = struct.unpack("<I", d[p + 4:p + 8])[0]
        blocs.append((d[p:p + 4], d[p + 8:min(p + 8 + n, fin)]))
        p += 8 + n + (n & 1)
    return blocs


def _assembler_riff(blocs):
    return b"".join(t + struct.pack("<I", len(c)) + c + (b"\0" if len(c) & 1 else b"") for t, c in blocs)


# blocs standard, jamais retires en entier (son, reperes, infos de diffusion, XMP, ID3, C2PA)
BLOCS_WAV = (b"fmt ", b"data", b"fact", b"cue ", b"smpl", b"inst", b"PEAK", b"bext", b"iXML",
             b"_PMX", b"id3 ", b"ID3 ", b"C2PA")


def ecrire_xmp_audio(fichier, xmp):
    """Place un paquet XMP dans un MP3 (ID3, cadre PRIV "XMP") ou un WAV (bloc "_PMX"),
    emplacements prevus par la norme XMP et qu'ExifTool sait lire mais pas ecrire."""
    if Path(fichier).suffix.lower() == ".mp3":
        from mutagen.id3 import ID3, PRIV, ID3NoHeaderError
        try:
            tags = ID3(fichier)
        except ID3NoHeaderError:
            tags = ID3()
        for cadre in tags.getall("PRIV"):
            if cadre.owner == "XMP":
                del tags[cadre.HashKey]
        tags.add(PRIV(owner="XMP", data=xmp))
        tags.save(fichier, v2_version=tags.version[1] if tags.version[1] in (3, 4) else 3)
        return
    d = Path(fichier).read_bytes()
    if d[:4] != b"RIFF" or d[8:12] != b"WAVE":
        raise ValueError("WAV")
    blocs = [b for b in _blocs_riff(d, 12, len(d)) if b[0] != b"_PMX"] + [(b"_PMX", xmp)]
    corps = b"WAVE" + _assembler_riff(blocs)
    Path(fichier).write_bytes(b"RIFF" + struct.pack("<I", len(corps)) + corps)


def _wav(fichier, retirer):
    """Champs LIST/INFO et blocs propres aux outils ("json" de WanGP) d'un WAV.
    Renvoie les noms trouves (et les retire si demande)."""
    d = Path(fichier).read_bytes()
    if d[:4] != b"RIFF" or d[8:12] != b"WAVE":
        return []
    trouves, sortie = [], []
    for t, c in _blocs_riff(d, 12, len(d)):
        if t == b"LIST" and c[:4] == b"INFO":
            gardes = []
            for nt, nc in _blocs_riff(c, 4, len(c)):
                if contenu_production(nc.decode("utf-8", errors="replace")):
                    trouves.append("RIFF:" + nt.decode("latin-1"))
                else:
                    gardes.append((nt, nc))
            if not gardes:
                continue
            c = b"INFO" + _assembler_riff(gardes)
        elif t not in BLOCS_WAV and len(c) < 20_000_000 and \
                contenu_production(c.decode("utf-8", errors="replace")):
            trouves.append("RIFF:" + t.decode("latin-1").strip())
            continue
        sortie.append((t, c))
    if trouves and retirer:
        corps = b"WAVE" + _assembler_riff(sortie)
        Path(fichier).write_bytes(b"RIFF" + struct.pack("<I", len(corps)) + corps)
    return trouves


# ---------------------------------------------------------------- MP3, FLAC, OGG, WAV (ID3)

AUDIO = {".mp3", ".flac", ".ogg", ".opus", ".wav"}


def _audio(fichier, retirer):
    try:
        import mutagen
    except ImportError:
        return []
    f = mutagen.File(fichier)
    if f is None or not f.tags:
        return []
    trouves = []
    for cle in list(f.tags.keys()):
        v = f.tags[cle]
        if isinstance(v, list):
            texte = "\n".join(map(str, v))
        else:
            texte = "\n".join(map(str, getattr(v, "text", None) or [str(v)])) \
                if not isinstance(getattr(v, "text", None), str) else v.text
        nom = cle.split(":", 1)[1] if ":" in cle else cle   # TXXX:workflow
        if est_production(nom, texte):
            trouves.append(cle if len(cle) < 40 else cle[:40])
            if retirer:
                del f.tags[cle]
    if trouves and retirer:
        f.save()
    return trouves


# ---------------------------------------------------------------- Tous formats (ExifTool)

def _exif(fichier, exiftool):
    """[(groupe, champ, valeur)] des champs de production vus par ExifTool."""
    r = exiftool("-j", "-a", "-G1", "-struct", "-api", "LargeFileSupport=1", fichier)
    try:
        donnees = json.loads(r.stdout)[0]
    except (ValueError, IndexError):
        raise RuntimeError((r.stderr.strip().splitlines() or ["ExifTool"])[-1][:120])
    trouves = []
    for cle, valeur in donnees.items():
        groupe, _, nom = cle.partition(":")
        if not nom or (groupe.startswith(GROUPES_IGNORES) and cle != "File:Comment"):
            continue
        if est_production(nom, valeur):
            trouves.append((groupe, nom))
    return trouves


def _scan_brut(fichier):
    if Path(fichier).stat().st_size == 0:
        return []
    with open(fichier, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
        return [t for t in MARQUEURS
                if any(m.find(t.encode(e)) >= 0 for e in ("utf-8", "utf-16-le", "utf-16-be"))]


# ---------------------------------------------------------------- Fonctions du kit

def chercher(fichier, exiftool):
    """Noms des champs qui contiennent des donnees de production IA (rien n'est modifie)."""
    fichier = Path(fichier)
    ext = fichier.suffix.lower()
    noms = []
    if ext == ".png":
        noms += ["PNG:" + n for n in (_bloc_production(*b) for b in blocs_png(fichier)) if n]
    if ext == ".wav":
        noms += _wav(fichier, False)
    if ext in AUDIO:
        noms += _audio(fichier, False)
    # champs deja lus ci-dessus : ne pas les citer deux fois
    deja_lus = ("PNG", "RIFF", "ID3", "Vorbis") if noms else ()
    noms += [f"{g}:{n}" for g, n in _exif(fichier, exiftool) if not g.startswith(deja_lus)]
    if not noms and _scan_brut(fichier):
        noms.append("?")   # present dans le fichier, a un endroit non reconnu
    return list(dict.fromkeys(noms))


def nettoyer(fichier, exiftool):
    """Retire les donnees de production de la copie de travail.
    Renvoie (champs retires, champs restants)."""
    fichier = Path(fichier)
    ext = fichier.suffix.lower()
    avant = chercher(fichier, exiftool)
    if not avant:
        return [], []
    if ext == ".png":
        blocs = blocs_png(fichier)
        ecrire_png(fichier, [b for b in blocs if not _bloc_production(*b)])
    if ext == ".wav":
        _wav(fichier, True)
    if ext in AUDIO:
        _audio(fichier, True)
    champs = _exif(fichier, exiftool)
    if champs:
        # champs "Keys" libres des MP4 (ComfyUI) : ExifTool ne sait retirer que le groupe
        # entier ; on le retire puis on remet les champs connus qui ne sont pas de la production
        autres = [(g, n) for g, n in champs if g != "Keys"]
        if autres:
            exiftool("-overwrite_original", "-m", *[f"-{g}:{n}=" for g, n in autres], fichier)
        if any(g == "Keys" for g, _ in champs):
            exclus = [f"--Keys:{n}" for g, n in champs if g == "Keys"]
            exiftool("-overwrite_original", "-m", "-Keys:all=", "-TagsFromFile", "@", "-Keys:all", *exclus, fichier)
    apres = chercher(fichier, exiftool)
    return [n for n in avant if n not in apres], apres
