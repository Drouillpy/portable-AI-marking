"""
fenetre.py - Window of the kit for macOS / fenetre du kit pour macOS.

Meme fenetre que app/marquage.ps1 (Windows), ecrite avec Tkinter. Elle lance
les memes scripts (marquer_ia.py, certificats.py) et partage app/reglages.json.
Le glisser-deposer utilise tkinterdnd2 ; s'il est absent, la zone bleue reste
cliquable pour choisir les fichiers.
"""

import json
import os
import queue
import re
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

APP = Path(__file__).resolve().parent
RACINE = APP.parent
MAC = sys.platform == "darwin"
PYTHON = sys.executable
OUTILS = RACINE / ("outils_mac" if MAC else "outils")
REGLAGES = APP / "reglages.json"

FOND, TEXTE, GRIS, BLEU = "#f0f0f0", "#111111", "#666666", "#2b5797"
VERT, ORANGE_TEXTE, ROUGE_TEXTE = "#006400", "#b85c00", "#b22222"
MEDIAS = "*.png *.jpg *.jpeg *.webp *.mp4 *.mov *.wav *.mp3 *.m4a *.flac"
TDM = ["", "autoriser", "interdire"]
LICENCES = ["", "by", "by-sa", "by-nc", "by-nc-sa", "by-nd", "by-nc-nd", "cc0"]
SECTIONS = ["marquage", "signature", "droits", "horodatage"]
POIDS = [14, 16, 12, 14, 15, 14, 17]  # largeurs relatives des colonnes
DEFAUTS = {"hybride": False, "id": "XX-IA", "outil": "ComfyUI", "auteur": "", "verifier": False,
           "langue": "en", "sections": ["marquage"], "suffixe": "", "horodater": False,
           "nettoyer": False, "tdm": "", "licence": "",
           "tsa": ["http://timestamp.digicert.com", "https://freetsa.org/tsr"]}

langue = "en"


def L(fr, en):
    return fr if langue == "fr" else en


# ---------------------------------------------------------------- reglages et scripts

def lire_reglages():
    cfg = dict(DEFAUTS)
    try:
        lu = json.loads(REGLAGES.read_text(encoding="utf-8-sig"))
        cfg.update({k: v for k, v in lu.items() if k in cfg and v is not None})
    except (OSError, ValueError, AttributeError):
        pass
    for k in ("sections", "tsa"):  # PowerShell peut ecrire une liste d'un element comme un texte
        if isinstance(cfg[k], str):
            cfg[k] = [cfg[k]]
    return cfg


def environnement():
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONWARNINGS="ignore",
               PYTHONDONTWRITEBYTECODE="1", MARQUAGE_LANGUE=langue)
    # /usr/bin : perl, necessaire a ExifTool
    env["PATH"] = os.pathsep.join([str(OUTILS), env.get("PATH", "")] + (["/usr/bin", "/bin"] if MAC else []))
    try:
        import certifi
        env["SSL_CERT_FILE"] = certifi.where()
    except ImportError:
        pass
    return env


def lancer_certif(*arguments, entree=""):
    """Lance certificats.py. entree (mot de passe) passe par l'entree standard, jamais en argument."""
    res = {"lignes": [], "etat": None, "ok": False}
    try:
        r = subprocess.run([PYTHON, "-u", str(APP / "certificats.py"), *arguments], input=entree + "\n",
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8",
                           errors="replace", env=environnement())
    except OSError as e:
        res["lignes"].append(L("[ERREUR] ", "[ERROR] ") + str(e))
        return res
    for ligne in r.stdout.splitlines():
        if ligne.startswith("@@"):
            try:
                res["etat"] = json.loads(ligne[2:])
            except ValueError:
                pass
        else:
            res["lignes"].append(ligne)
    res["ok"] = r.returncode == 0
    return res


# ---------------------------------------------------------------- textes

def textes_licences():
    return [L("Aucune : tous droits réservés", "None: all rights reserved"),
            L("CC BY 4.0 - Attribution : tout est permis si on vous cite",
              "CC BY 4.0 - Attribution: anything goes if you are credited"),
            L("CC BY-SA 4.0 - Attribution, partage dans les mêmes conditions",
              "CC BY-SA 4.0 - Attribution, ShareAlike"),
            L("CC BY-NC 4.0 - Attribution, pas d'utilisation commerciale",
              "CC BY-NC 4.0 - Attribution, NonCommercial"),
            L("CC BY-NC-SA 4.0 - Attribution, non commercial, mêmes conditions",
              "CC BY-NC-SA 4.0 - Attribution, NonCommercial, ShareAlike"),
            L("CC BY-ND 4.0 - Attribution, pas de modification",
              "CC BY-ND 4.0 - Attribution, NoDerivatives"),
            L("CC BY-NC-ND 4.0 - Attribution, non commercial, pas de modification",
              "CC BY-NC-ND 4.0 - Attribution, NonCommercial, NoDerivatives"),
            L("CC0 1.0 - Domaine public : vous renoncez à vos droits",
              "CC0 1.0 - Public domain: you give up your rights")]


def decrire_licence(code):
    if not code:
        return L("Aucune licence n'est écrite dans le fichier. Les autres doivent vous demander "
                 "l'autorisation, sauf exceptions prévues par la loi.",
                 "No license is written in the file. Others must ask you for permission, "
                 "except where the law provides otherwise.")
    citer = L("vous citer, indiquer la licence et signaler les modifications",
              "credit you, name the license and indicate changes")
    citer_nd = L("vous citer et indiquer la licence", "credit you and name the license")
    partage = L(", et garder la même licence pour leurs versions",
                ", and keep the same license for their versions")
    tout = L("copier, diffuser et modifier votre fichier, même pour le vendre",
             "copy, share and modify your file, even to sell it")
    non_com = L("copier, diffuser et modifier votre fichier, sans but commercial",
                "copy, share and modify your file, for non-commercial purposes")
    vente = L("tout usage commercial (vente, publicité...)", "any commercial use (sale, advertising...)")
    permet, condition, interdit = {
        "by": (tout, citer, L("rien de plus, si ces conditions sont respectées",
                              "nothing else, as long as these conditions are met")),
        "by-sa": (tout, citer + partage, L("republier une version modifiée sous une autre licence",
                                           "republishing a modified version under another license")),
        "by-nc": (non_com, citer, vente),
        "by-nc-sa": (non_com, citer + partage, vente),
        "by-nd": (L("copier et diffuser votre fichier tel quel, même pour le vendre",
                    "copy and share your file as is, even to sell it"), citer_nd,
                  L("diffuser une version modifiée (recadrage créatif, remix, montage...)",
                    "sharing a modified version (creative crop, remix, edit...)")),
        "by-nc-nd": (L("copier et diffuser votre fichier tel quel, sans but commercial",
                       "copy and share your file as is, for non-commercial purposes"), citer_nd,
                     L("tout usage commercial, et diffuser une version modifiée",
                       "any commercial use, and sharing a modified version")),
        "cc0": (L("tout faire, même vendre votre fichier, sans vous demander",
                  "do anything, even sell your file, without asking you"),
                L("aucune, pas même vous citer", "none, not even crediting you"),
                L("rien : vous renoncez à vos droits, définitivement",
                  "nothing: you give up your rights, permanently")),
    }[code]
    return (L("Permet de : ", "Others may: ") + permet + "\n" + L("Condition : ", "Condition: ") + condition
            + "\n" + L("Interdit : ", "Not allowed: ") + interdit)


def statut(code):
    return {"marque": (L("✔ MARQUÉ ET VÉRIFIÉ", "✔ MARKED AND CHECKED"), "#dcf5dc"),
            "incomplet": (L("⚠ MARQUAGE INCOMPLET", "⚠ INCOMPLETE MARKING"), "#fff3cd"),
            "deja_marque": (L("⊘ DÉJÀ MARQUÉ : refusé", "⊘ ALREADY MARKED: refused"), "#ffe4c8"),
            "non_marque": (L("○ AUCUN MARQUAGE", "○ NO MARK"), "#f0f0f0"),
            "dossier_horodate": (L("◷ DOSSIER HORODATÉ", "◷ FOLDER TIMESTAMPED"), "#d7e6fa"),
            "dossier_non_horodate": (L("⚠ ZIP CRÉÉ, NON HORODATÉ", "⚠ ZIP CREATED, NOT TIMESTAMPED"), "#fff3cd"),
            "erreur": (L("✘ ERREUR", "✘ ERROR"), "#ffd7d7")}.get(code, (code, "#ffffff"))


def case(couche):
    if not couche:
        return ""
    signe = {"present": "✔ ", "absent": "✘ ", "altere": "⚠ ", "na": "– "}.get(couche["etat"], "? ")
    return signe + couche["texte"]


def suffixe_defaut():
    return L("_marque", "_marked")


# ---------------------------------------------------------------- petits composants

class Bulle:
    """Aide affichee quand la souris reste sur un element."""

    def __init__(self, widget):
        self.widget, self.texte, self.fen, self.attente = widget, "", None, None
        widget.bind("<Enter>", self.prevoir, add="+")
        widget.bind("<Leave>", self.cacher, add="+")
        widget.bind("<ButtonPress>", self.cacher, add="+")

    def prevoir(self, _):
        self.cacher()
        self.attente = self.widget.after(600, self.montrer)

    def montrer(self):
        self.fen = tk.Toplevel(self.widget)
        self.fen.wm_overrideredirect(True)
        self.fen.wm_geometry(f"+{self.widget.winfo_rootx()}+{self.widget.winfo_rooty() + self.widget.winfo_height() + 4}")
        tk.Label(self.fen, text=self.texte, bg="#ffffe1", fg=TEXTE, justify="left", padx=6, pady=4,
                 relief="solid", bd=1, wraplength=460).pack()

    def cacher(self, _=None):
        if self.attente:
            self.widget.after_cancel(self.attente)
            self.attente = None
        if self.fen:
            self.fen.destroy()
            self.fen = None


class Tableau(tk.Frame):
    """Tableau a cellules colorees et texte sur plusieurs lignes."""

    def __init__(self, parent, gras):
        super().__init__(parent, bg="#999999", bd=1)
        self.entete = tk.Frame(self, bg="white")
        self.entete.pack(fill="x")
        self.toile = tk.Canvas(self, bg="white", highlightthickness=0, height=105)
        self.barre = ttk.Scrollbar(self, orient="vertical", command=self.toile.yview)
        self.toile.configure(yscrollcommand=self.barre.set)
        self.barre.pack(side="right", fill="y")
        self.toile.pack(side="left", fill="both", expand=True)
        self.corps = tk.Frame(self.toile, bg="#b0b0b0")
        self.id = self.toile.create_window(0, 0, anchor="nw", window=self.corps)
        self.titres = [tk.Label(self.entete, bg="white", fg=TEXTE, font=gras, anchor="w") for _ in POIDS]
        for i, t in enumerate(self.titres):
            t.grid(row=0, column=i, sticky="ew", padx=(4, 1), pady=2)
        self.lignes = []
        self.toile.bind("<Configure>", self.ajuster)
        self.corps.bind("<Configure>", lambda _: self.toile.configure(scrollregion=self.toile.bbox("all")))
        for evenement in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.toile.bind_all(evenement, self.molette, add="+")

    def molette(self, e):
        survol = str(self.winfo_containing(e.x_root, e.y_root) or "")
        if survol.startswith(str(self.toile)) and self.corps.winfo_height() > self.toile.winfo_height():
            self.toile.yview_scroll(-1 if e.delta > 0 or e.num == 4 else 1, "units")

    def ajuster(self, _=None):
        largeur = self.toile.winfo_width()
        self.toile.itemconfigure(self.id, width=largeur)
        for i, p in enumerate(POIDS):
            w = largeur * p // sum(POIDS)
            self.entete.columnconfigure(i, minsize=w)
            self.corps.columnconfigure(i, minsize=w, weight=p)
            self.titres[i].configure(width=1)
            for ligne in self.lignes:
                ligne[i].configure(wraplength=max(40, w - 12))

    def ajouter(self, cellules, fond, couleurs, au_double_clic):
        ligne = []
        for i, texte in enumerate(cellules):
            c = tk.Label(self.corps, text=texte, bg=couleurs.get(i, fond), fg=TEXTE, justify="left",
                         anchor="w", padx=4, pady=3, width=1)
            c.grid(row=len(self.lignes), column=i, sticky="nsew", padx=(0, 1), pady=(0, 1))
            c.bind("<Double-Button-1>", lambda _: au_double_clic())
            ligne.append(c)
        self.lignes.append(ligne)
        self.ajuster()
        self.update_idletasks()
        self.toile.configure(scrollregion=self.toile.bbox("all"))
        self.toile.yview_moveto(1)

    def vider(self):
        for ligne in self.lignes:
            for c in ligne:
                c.destroy()
        self.lignes = []
        self.corps.configure(height=1)
        self.toile.yview_moveto(0)


# ---------------------------------------------------------------- fenetre

class Fenetre:
    def __init__(self, depart=()):
        global langue
        self.cfg = lire_reglages()
        langue = "fr" if self.cfg["langue"] == "fr" else "en"
        self.glisser = False
        try:
            from tkinterdnd2 import TkinterDnD
            self.racine = TkinterDnD.Tk()
            self.glisser = True
        except (ImportError, RuntimeError, tk.TclError):
            # tkinterdnd2 a pu creer une fenetre avant d'echouer
            if tk._default_root:
                tk._default_root.destroy()
            self.racine = tk.Tk()
        r = self.racine
        # couleurs claires fixees ci-dessous : on demande aussi l'apparence claire des boutons du Mac
        for commande in (("wm", "attributes", ".", "-appearance", "aqua"),
                         ("::tk::unsupported::MacWindowStyle", "appearance", ".", "aqua")):
            try:
                r.tk.call(*commande)
                break
            except tk.TclError:
                pass
        r.configure(bg=FOND)
        for nom, valeur in (("background", FOND), ("foreground", TEXTE), ("highlightBackground", FOND),
                            ("Entry.background", "white"), ("Text.background", "white"),
                            ("insertBackground", TEXTE)):
            r.option_add("*" + nom, valeur)
        self.gras = tkfont.nametofont("TkDefaultFont").copy()
        self.gras.configure(weight="bold")
        self.grand = self.gras.copy()
        self.grand.configure(size=int(self.gras.cget("size") * 1.25))
        self.file = queue.Queue()
        self.occupe = False
        self.demande_horodatage = False
        self.dernier_dossier = None
        self.signature = ("", GRIS)
        self.construire()
        self.appliquer_langue()
        hauteur = min(940, r.winfo_screenheight() - (170 if MAC else 90))  # place pour le Dock du Mac
        r.geometry(f"960x{hauteur}+{max(0, (r.winfo_screenwidth() - 960) // 2)}+30")
        r.minsize(920, min(740, hauteur))
        self.disposer()
        self.hauteur = hauteur
        r.bind("<Configure>", self.redimensionner)
        r.protocol("WM_DELETE_WINDOW", self.fermer)
        if MAC:
            r.createcommand("::tk::mac::Quit", self.fermer)
        self.ecrire(L("Prêt. Glissez des fichiers dans la zone bleue.", "Ready. Drop files in the blue area.")
                    if self.glisser else
                    L("Prêt. Cliquez sur la zone bleue pour choisir des fichiers (glisser-déposer indisponible).",
                      "Ready. Click the blue area to choose files (drag and drop unavailable)."))
        r.after(50, self.maj_signature)
        if depart:
            r.after(400, lambda: self.traiter(list(depart)))

    # ---- construction

    def construire(self):
        r, cfg = self.racine, self.cfg
        self.zone = tk.Label(r, bg="#ebf1fa", fg=BLEU, font=self.grand, relief="solid", bd=1, pady=12, cursor="hand2")
        self.zone.pack(fill="x", padx=15, pady=(12, 6))
        self.zone.bind("<Button-1>", lambda _: self.choisir())
        if self.glisser:
            from tkinterdnd2 import COPY, DND_FILES
            self.zone.drop_target_register(DND_FILES)

            def deposer(e):
                fichiers = r.tk.splitlist(e.data)
                r.after(10, lambda: self.traiter(list(fichiers)))  # rend la main au Finder d'abord
                return COPY
            self.zone.dnd_bind("<<Drop>>", deposer)

        self.mode = tk.BooleanVar(value=bool(cfg["verifier"]))  # vrai = verification seule
        cadre = tk.Frame(r)
        cadre.pack(fill="x", padx=15, pady=(0, 4))
        self.r_marquer = ttk.Radiobutton(cadre, variable=self.mode, value=False, command=self.maj_mode)
        self.r_verifier = ttk.Radiobutton(cadre, variable=self.mode, value=True, command=self.maj_mode)
        self.r_marquer.pack(side="left", padx=(5, 40))
        self.r_verifier.pack(side="left")

        style = ttk.Style()
        for genre in ("TRadiobutton", "TCheckbutton"):
            style.configure(genre, background=FOND, foreground=TEXTE)

        self.entetes, self.panneaux = {}, {}
        self.ouvertes = {s for s in SECTIONS if s in cfg["sections"]}
        for cle in SECTIONS:
            bloc = tk.Frame(r)
            bloc.pack(fill="x", padx=15, pady=1)
            e = tk.Label(bloc, bg="#e1e8f3", fg=TEXTE, font=self.gras, anchor="w", padx=6, pady=4,
                         width=1, cursor="hand2")
            e.pack(fill="x")
            e.bind("<Button-1>", lambda _, c=cle: self.basculer(c))
            self.entetes[cle], self.panneaux[cle] = e, tk.Frame(bloc, padx=5, pady=4)

        # Marquage
        p = self.panneaux["marquage"]
        p.columnconfigure(3, weight=1)
        self.hybride = tk.BooleanVar(value=bool(cfg["hybride"]))
        self.l_type = tk.Label(p, anchor="w")
        self.l_type.grid(row=0, column=0, sticky="w", pady=2)
        choix = tk.Frame(p)
        choix.grid(row=0, column=1, columnspan=3, sticky="w")
        self.r_gen = ttk.Radiobutton(choix, variable=self.hybride, value=False, command=self.maj_entetes)
        self.r_hyb = ttk.Radiobutton(choix, variable=self.hybride, value=True, command=self.maj_entetes)
        self.r_gen.pack(side="left", padx=(0, 30))
        self.r_hyb.pack(side="left")
        self.v_id, self.v_suffixe = tk.StringVar(value=cfg["id"]), tk.StringVar(value=cfg["suffixe"])
        self.v_outil, self.v_auteur = tk.StringVar(value=cfg["outil"]), tk.StringVar(value=cfg["auteur"])
        self.l_id = tk.Label(p, anchor="w")
        self.l_id.grid(row=1, column=0, sticky="w", pady=2, padx=(0, 12))
        tk.Entry(p, textvariable=self.v_id, width=12).grid(row=1, column=1, sticky="w")
        self.l_suffixe = tk.Label(p)
        self.l_suffixe.grid(row=1, column=2, padx=(25, 8))
        droite = tk.Frame(p)
        droite.grid(row=1, column=3, sticky="ew")
        champ = tk.Entry(droite, textvariable=self.v_suffixe, width=18)
        champ.pack(side="left")
        champ.bind("<FocusOut>", lambda _: self.v_suffixe.set(self.suffixe()))
        self.l_exemple = tk.Label(droite, fg=GRIS)
        self.l_exemple.pack(side="left", padx=8)
        self.l_outil, self.l_auteur = tk.Label(p, anchor="w"), tk.Label(p, anchor="w")
        for i, (l, v) in enumerate(((self.l_outil, self.v_outil), (self.l_auteur, self.v_auteur)), start=2):
            l.grid(row=i, column=0, sticky="w", pady=2)
            tk.Entry(p, textvariable=v).grid(row=i, column=1, columnspan=3, sticky="ew")
        self.v_id.trace_add("write", lambda *_: self.v_id.set(self.v_id.get()[:8]) if len(self.v_id.get()) > 8 else None)
        self.v_suffixe.trace_add("write", self.maj_suffixe)

        # Signature C2PA
        p = self.panneaux["signature"]
        self.b_sig = ttk.Button(p, command=self.gerer_signature)
        self.b_sig.pack(side="right")
        self.l_sig = tk.Label(p, anchor="w", width=1)
        self.l_sig.pack(side="left", fill="x", expand=True)

        # Donnees IA, TDM, licence
        p = self.panneaux["droits"]
        p.columnconfigure(1, weight=1)
        self.nettoyer = tk.BooleanVar(value=bool(cfg["nettoyer"]))
        haut = tk.Frame(p)
        haut.grid(row=0, column=0, columnspan=3, sticky="ew", pady=2)
        self.c_nettoyer = ttk.Checkbutton(haut, variable=self.nettoyer, command=self.maj_entetes)
        self.c_nettoyer.pack(side="left")
        self.c_tdm = ttk.Combobox(haut, state="readonly", width=14)
        self.c_tdm.pack(side="right")
        self.l_tdm = tk.Label(haut)
        self.l_tdm.pack(side="right", padx=8)
        self.l_licence = tk.Label(p, anchor="w")
        self.l_licence.grid(row=1, column=0, sticky="w", padx=(0, 12), pady=2)
        self.c_licence = ttk.Combobox(p, state="readonly")
        self.c_licence.grid(row=1, column=1, sticky="ew")
        self.lien = tk.Label(p, fg="#0645ad", cursor="hand2")
        self.lien.grid(row=1, column=2, padx=(12, 0))
        self.lien.bind("<Button-1>", lambda _: self.lire_licence())
        self.l_description = tk.Label(p, fg="#3c3c3c", justify="left", anchor="nw", height=3, wraplength=880)
        self.l_description.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(2, 0))
        self.choix_tdm = TDM.index(cfg["tdm"]) if cfg["tdm"] in TDM else 0
        self.choix_licence = LICENCES.index(cfg["licence"]) if cfg["licence"] in LICENCES else 0
        self.c_tdm.bind("<<ComboboxSelected>>", self.listes_changees)
        self.c_licence.bind("<<ComboboxSelected>>", self.listes_changees)
        self.bulles = [Bulle(self.c_nettoyer), Bulle(self.c_tdm), Bulle(self.c_licence)]

        # Horodatage
        p = self.panneaux["horodatage"]
        self.horodater = tk.BooleanVar(value=bool(cfg["horodater"]))
        self.c_horodater = ttk.Checkbutton(p, variable=self.horodater, command=self.maj_entetes)
        self.c_horodater.pack(side="left")
        self.b_dossier = ttk.Button(p, command=self.choisir_dossier)
        self.b_dossier.pack(side="right")

        # Boutons
        barre = tk.Frame(r)
        barre.pack(fill="x", padx=15, pady=(6, 4))
        self.b_choisir = ttk.Button(barre, command=self.choisir)
        self.b_verifier = ttk.Button(barre, command=lambda: self.choisir(True))
        self.b_ouvrir = ttk.Button(barre, command=self.ouvrir_dossier, state="disabled")
        self.b_vider = ttk.Button(barre, command=lambda: self.tableau.vider())
        for b in (self.b_choisir, self.b_verifier, self.b_ouvrir, self.b_vider):
            b.pack(side="left", padx=(0, 6))
        self.b_langue = ttk.Button(barre, command=self.changer_langue)
        self.b_langue.pack(side="right")

        # Bas de fenetre d'abord, puis le tableau prend toute la place restante
        self.l_info = tk.Label(r, fg=GRIS, justify="left", anchor="w", wraplength=900)
        self.l_info.pack(side="bottom", fill="x", padx=15, pady=(2, 8))
        cadre = tk.Frame(r)
        cadre.pack(side="bottom", fill="x", padx=15)
        self.journal = tk.Text(cadre, height=6, state="disabled", font="TkFixedFont", relief="solid", bd=1, wrap="word")
        barre = ttk.Scrollbar(cadre, command=self.journal.yview)
        self.journal.configure(yscrollcommand=barre.set)
        barre.pack(side="right", fill="y")
        self.journal.pack(side="left", fill="both", expand=True)
        self.l_titre = tk.Label(r, font=self.gras, anchor="w")
        self.l_titre.pack(fill="x", padx=15)
        self.tableau = Tableau(r, self.gras)
        self.tableau.pack(fill="both", expand=True, padx=15, pady=(2, 6))
        self.maj_mode()

    # ---- textes

    def texte_zone(self):
        debut = (L("Glissez ici vos images, vidéos ou sons (ou cliquez)", "Drop your images, videos or sounds here (or click)")
                 if self.glisser else L("Cliquez ici pour choisir vos images, vidéos ou sons",
                                        "Click here to choose your images, videos or sounds"))
        return debut + "\n" + L("1. vérification   2. marquage s'il n'y en a pas   3. vérification finale",
                                "1. check   2. marking if there is none   3. final check")

    def appliquer_langue(self):
        self.racine.title(L("Marquage IA v5 - vérification, marquage, signature, droits et horodatage",
                            "AI Marking v5 - check, marking, signature, rights and timestamp"))
        self.zone["text"] = self.texte_zone()
        for widget, fr, en in (
                (self.r_marquer, "Vérifier puis marquer", "Check, then mark"),
                (self.r_verifier, "Vérifier seulement", "Check only"),
                (self.l_type, "Type de contenu", "Content type"),
                (self.r_gen, "Entièrement généré par IA", "Fully AI-generated"),
                (self.r_hyb, "Hybride (humain + IA)", "Hybrid (human + AI)"),
                (self.l_id, "Identifiant caché (8 car. max)", "Hidden identifier (8 chars max)"),
                (self.l_suffixe, "Ajouté au nom du fichier", "Added to the file name"),
                (self.l_outil, "Outil / modèle utilisé", "Tool / model used"),
                (self.l_auteur, "Auteur", "Author"),
                (self.b_sig, "Gérer la signature...", "Manage signature..."),
                (self.c_nettoyer, "Retirer workflow, prompts et réglages IA", "Remove AI workflow, prompts and settings"),
                (self.l_tdm, "Fouille de données (TDM), entraînement d'IA", "Data mining (TDM), AI training"),
                (self.l_licence, "Licence Creative Commons", "Creative Commons license"),
                (self.lien, "Lire la licence", "Read the license"),
                (self.c_horodater, "Horodater (Internet requis)", "Timestamp (Internet required)"),
                (self.b_dossier, "Horodater un dossier de projet...", "Timestamp a project folder..."),
                (self.b_choisir, "Choisir des fichiers...", "Choose files..."),
                (self.b_verifier, "Vérifier un fichier...", "Check a file..."),
                (self.b_ouvrir, "Ouvrir le dossier des fichiers", "Open the files folder"),
                (self.b_vider, "Vider le tableau", "Clear the table"),
                (self.b_langue, "English", "Français"),
                (self.l_titre, "Vérification des marquages (double-clic sur une ligne pour le détail)",
                 "Mark check (double-click a row for details)"),
                (self.l_info, "Un fichier déjà marqué n'est jamais modifié : son marquage ne peut être ni remplacé ni "
                              "retiré. Les originaux restent intacts : une copie est créée à côté. Marquez après l'export final.",
                 "An already marked file is never modified: its mark can be neither replaced nor removed. "
                 "Originals stay untouched: a copy is created next to them. Mark after the final export.")):
            widget["text"] = L(fr, en)
        self.titres = {"marquage": L("Marquage", "Marking"), "signature": L("Signature C2PA", "C2PA signature"),
                       "droits": L("Confidentialité, fouille TDM et licence", "Privacy, data mining and license"),
                       "horodatage": L("Horodatage", "Timestamp")}
        self.c_tdm["values"] = [L("Non précisée", "Not specified"), L("Autorisée", "Allowed"), L("Interdite", "Prohibited")]
        self.c_licence["values"] = textes_licences()
        self.c_tdm.current(self.choix_tdm)
        self.c_licence.current(self.choix_licence)
        self.bulles[0].texte = L(
            "Retire de la copie marquée le workflow ComfyUI, les prompts, seeds et réglages (Forge, WanGP...).\n"
            "Les EXIF, IPTC, l'auteur et le profil couleur sont gardés. L'original n'est pas modifié.",
            "Removes the ComfyUI workflow, prompts, seeds and settings (Forge, WanGP...) from the marked copy.\n"
            "EXIF, IPTC, author and color profile are kept. The original is not modified.")
        self.bulles[1].texte = L(
            "Fouille de textes et de données, dont l'entraînement d'IA.\n"
            "« Interdite » : vous réservez vos droits. C'est une déclaration, pas un blocage technique.",
            "Text and data mining, including AI training.\n"
            "'Prohibited': you reserve your rights. This is a statement, not a technical lock.")
        self.bulles[2].texte = L(
            "Une licence Creative Commons est définitive : on ne peut pas la retirer à ceux qui ont déjà le fichier.",
            "A Creative Commons license is final: it cannot be withdrawn from people who already have the file.")
        for t, (fr, en) in zip(self.tableau.titres, (
                ("Fichier", "File"), ("Résultat", "Result"), ("Filigrane", "Watermark"),
                ("IPTC (IA)", "IPTC (AI)"), ("Signature C2PA", "C2PA signature"), ("Horodatage", "Timestamp"),
                ("Données IA, droits", "AI data, rights"))):
            t["text"] = L(fr, en)
        if self.v_suffixe.get() in ("", "_marque", "_marked"):  # texte par defaut : suit la langue
            self.v_suffixe.set(suffixe_defaut())
        self.maj_suffixe()
        self.maj_licence()

    def suffixe(self):
        return self.v_suffixe.get().strip() or suffixe_defaut()

    def maj_suffixe(self, *_):
        # memes caracteres interdits que sous Windows : le fichier doit pouvoir y etre ouvert
        propre = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", self.v_suffixe.get())[:40]
        if propre != self.v_suffixe.get():
            self.v_suffixe.set(propre)
        self.l_exemple["text"] = f"→ photo{self.suffixe()}.png"

    def listes_changees(self, _=None):
        self.choix_tdm, self.choix_licence = self.c_tdm.current(), self.c_licence.current()
        self.c_tdm.selection_clear()
        self.c_licence.selection_clear()
        self.maj_licence()

    def maj_licence(self):
        code = LICENCES[self.choix_licence]
        self.l_description["text"] = decrire_licence(code)
        if code:
            self.lien.grid()
        else:
            self.lien.grid_remove()
        self.maj_entetes()

    def lire_licence(self):
        code = LICENCES[self.choix_licence]
        chemin = "publicdomain/zero/1.0" if code == "cc0" else f"licenses/{code}/4.0"
        webbrowser.open(f"https://creativecommons.org/{chemin}/deed.{langue}")

    # ---- sections repliables

    def maj_entetes(self):
        resumes = {
            "marquage": " | ".join([self.r_hyb["text"] if self.hybride.get() else self.r_gen["text"], self.v_id.get(),
                                    self.suffixe(), self.v_outil.get(), self.v_auteur.get()]),
            "signature": self.signature[0],
            "droits": " | ".join([
                L("réglages IA retirés", "AI settings removed") if self.nettoyer.get()
                else L("réglages IA conservés", "AI settings kept"),
                L("TDM : ", "TDM: ") + self.c_tdm.get().lower(),
                self.c_licence.get().split(" - ")[0] if self.choix_licence else L("aucune licence", "no license")]),
            "horodatage": L("activé", "on") if self.horodater.get() else L("désactivé", "off")}
        for cle in SECTIONS:
            self.entetes[cle]["text"] = (f"▼  {self.titres[cle]}" if cle in self.ouvertes
                                         else f"►  {self.titres[cle]}   ({resumes[cle]})")

    def disposer(self, priorite=None):
        """Affiche les sections ouvertes ; si l'ecran est trop petit, replie les autres."""
        for cle in SECTIONS:
            if cle in self.ouvertes:
                self.panneaux[cle].pack(fill="x")
            else:
                self.panneaux[cle].pack_forget()
        self.racine.update_idletasks()
        disponible = max(self.racine.winfo_height(), getattr(self, "hauteur", 0)) \
            if self.racine.winfo_height() < 100 else self.racine.winfo_height()
        for cle in SECTIONS:
            if self.racine.winfo_reqheight() <= disponible:
                break
            if cle != priorite and cle in self.ouvertes:
                self.ouvertes.discard(cle)
                self.panneaux[cle].pack_forget()
                self.racine.update_idletasks()
        self.maj_entetes()

    def basculer(self, cle):
        self.ouvertes ^= {cle}
        self.disposer(cle)

    def redimensionner(self, e):
        if e.widget is self.racine and e.height != self.hauteur:
            self.hauteur = e.height
            self.racine.after_idle(self.disposer)

    # ---- etat des controles

    def activer(self, widget, actif):
        for w in widget.winfo_children():
            self.activer(w, actif)
        try:
            etat = "disabled" if not actif else "readonly" if isinstance(widget, ttk.Combobox) else "normal"
            widget.configure(state=etat)
        except tk.TclError:
            pass  # un cadre n'a pas d'etat

    def maj_mode(self):
        # en verification seule, les options de marquage ne servent pas
        actif = not self.occupe and not self.mode.get()
        for w in (self.panneaux["marquage"], self.panneaux["droits"], self.c_horodater):
            self.activer(w, actif)
        for w in (self.r_marquer, self.r_verifier, self.b_sig, self.b_langue, self.b_dossier,
                  self.b_choisir, self.b_verifier, self.b_vider):
            self.activer(w, not self.occupe)
        self.racine.configure(cursor="watch" if self.occupe else "")

    def ecrire(self, texte):
        self.journal.configure(state="normal")
        self.journal.insert("end", texte + "\n")
        self.journal.configure(state="disabled")
        self.journal.see("end")

    def sauver(self):
        s = self.suffixe()
        donnees = {"hybride": self.hybride.get(), "id": self.v_id.get(), "outil": self.v_outil.get(),
                   "auteur": self.v_auteur.get(), "verifier": self.mode.get(), "langue": langue,
                   "horodater": self.horodater.get(), "tsa": self.cfg["tsa"], "nettoyer": self.nettoyer.get(),
                   "tdm": TDM[self.choix_tdm], "licence": LICENCES[self.choix_licence],
                   "suffixe": "" if s == suffixe_defaut() else s,
                   "sections": [c for c in SECTIONS if c in self.ouvertes]}
        try:
            REGLAGES.write_text(json.dumps(donnees, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError as e:
            self.ecrire(L(f"[info] Réglages non enregistrés : {e}", f"[info] Settings not saved: {e}"))

    def changer_langue(self):
        global langue
        langue = "en" if langue == "fr" else "fr"
        self.appliquer_langue()
        self.maj_signature()
        self.sauver()
        self.ecrire(L("Langue : français.", "Language: English."))

    def fermer(self):
        if self.occupe and not messagebox.askyesno(
                L("Marquage IA", "AI Marking"),
                L("Un marquage est en cours. Fermer quand même ?", "Marking is in progress. Close anyway?")):
            return
        self.sauver()
        self.racine.destroy()

    # ---- traitement

    def choisir(self, verif_seule=False):
        if self.occupe:
            return
        options = {"title": L("Fichier(s) à vérifier (marquages et jeton d'horodatage)",
                              "File(s) to check (marks and timestamp token)")} if verif_seule else \
                  {"filetypes": [(L("Médias", "Media"), MEDIAS), (L("Tous les fichiers", "All files"), "*")]}
        fichiers = filedialog.askopenfilenames(parent=self.racine, **options)
        if fichiers:
            self.traiter(list(fichiers), verif_seule)

    def choisir_dossier(self):
        d = filedialog.askdirectory(parent=self.racine, mustexist=True, title=L(
            "Dossier de projet à horodater (non modifié : un zip daté est créé à côté)",
            "Project folder to timestamp (not modified: a dated zip is created next to it)"))
        if d:
            self.traiter([d])

    def commande(self, fichiers, verif_seule):
        seule = self.mode.get() or verif_seule
        self.demande_horodatage = self.horodater.get() and not seule
        cmd = [PYTHON, "-u", str(APP / "marquer_ia.py"), *fichiers]
        for actif, option in ((self.hybride.get(), "--hybride"), (seule, "--verifier-seulement"),
                              (self.demande_horodatage, "--horodater"), (self.nettoyer.get(), "--nettoyer")):
            if actif:
                cmd.append(option)
        # forme --option=valeur : une valeur qui commence par un tiret reste une valeur
        return cmd + [f"--tdm={TDM[self.choix_tdm]}", f"--licence={LICENCES[self.choix_licence]}",
                      f"--suffixe={self.suffixe()}", f"--tsa={';'.join(self.cfg['tsa'])}",
                      f"--id={self.v_id.get()}", f"--outil={self.v_outil.get()}", f"--auteur={self.v_auteur.get()}"]

    def traiter(self, fichiers, verif_seule=False):
        if self.occupe:
            return
        fichiers = [str(f) for f in fichiers if os.path.exists(f)]
        if not fichiers:
            self.ecrire(L("Aucun fichier ou dossier valide.", "No valid file or folder."))
            return
        self.sauver()
        commande = self.commande(fichiers, verif_seule)
        self.occupe = True
        self.maj_mode()
        self.zone["text"] = (L("Vérification en cours...", "Checking...") if self.mode.get() or verif_seule
                             else L("Vérification et marquage en cours...", "Checking and marking..."))
        self.ecrire("-" * 70)
        self.ecrire(L(f"{len(fichiers)} fichier(s) - chargement des outils...",
                      f"{len(fichiers)} file(s) - loading the tools..."))
        self.dernier_dossier = str(Path(fichiers[0]).parent)
        threading.Thread(target=self.executer, args=(commande, environnement()), daemon=True).start()
        self.racine.after(50, self.relever)

    def executer(self, commande, env):
        """Hors du fil de la fenetre : lit le moteur ligne a ligne."""
        try:
            with subprocess.Popen(commande, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", env=env) as p:
                for ligne in p.stdout:
                    self.file.put(ligne.rstrip("\r\n"))
        except OSError as e:
            self.file.put(L("[ERREUR] ", "[ERROR] ") + str(e))
        self.file.put(None)

    def relever(self):
        while True:
            try:
                ligne = self.file.get_nowait()
            except queue.Empty:
                self.racine.after(50, self.relever)
                return
            if ligne is None:
                break
            if ligne.startswith("@@"):
                try:
                    self.ajouter_ligne(json.loads(ligne[2:]))
                except (ValueError, KeyError):
                    self.ecrire(L("[interface] ligne de résultat illisible", "[window] unreadable result line"))
            else:
                self.ecrire(ligne)
        self.occupe = False
        self.zone["text"] = self.texte_zone()
        self.b_ouvrir.configure(state="normal")
        self.maj_mode()

    def ajouter_ligne(self, r):
        titre, fond = statut(r["statut"])
        v = r.get("verif") or {}
        cellules = [r["fichier"], f"{titre}\n{r['action']}"] + [
            case(v.get(k)) for k in ("trustmark", "iptc", "c2pa", "horodatage", "droits")]
        couleurs = {}
        if (v.get("horodatage") or {}).get("etat") == "absent":
            # aucun jeton .tsr : orange s'il n'etait pas demande, rouge si l'horodatage demande a echoue
            couleurs[5] = "#ffaaaa" if self.demande_horodatage else "#ffbe5a"
            if not self.demande_horodatage:
                cellules[5] = "⚠ " + L("non horodaté\n(aucun jeton .tsr)", "not timestamped\n(no .tsr token)")
        detail = f"{r['fichier']}\n{titre}\n{r['action']}\n\n{r['detail']}"
        self.tableau.ajouter(cellules, fond, couleurs, lambda: self.montrer_detail(detail))

    def boite(self, titre, parent=None):
        d = tk.Toplevel(parent or self.racine, bg=FOND)
        d.title(titre)
        d.transient(parent or self.racine)
        d.bind("<Escape>", lambda _: d.destroy())
        return d

    def montrer_detail(self, texte):
        d = self.boite(L("Détail de la vérification", "Check details"))
        t = tk.Text(d, width=100, height=30, font="TkFixedFont", wrap="word", padx=8, pady=8)
        t.insert("1.0", texte)
        t.configure(state="disabled")
        ttk.Button(d, text=L("Fermer", "Close"), command=d.destroy).pack(side="bottom", pady=8)
        t.pack(fill="both", expand=True)

    def ouvrir_dossier(self):
        if self.dernier_dossier:
            if MAC:
                subprocess.run(["open", self.dernier_dossier])
            else:
                webbrowser.open(Path(self.dernier_dossier).as_uri())

    # ---- signature C2PA

    def maj_signature(self):
        self.afficher_signature(lancer_certif("etat")["etat"])

    def afficher_signature(self, etat):
        if etat:
            self.signature = (etat["texte"], ORANGE_TEXTE if etat["mode"] == "test" else VERT)
        else:
            self.signature = (L("État de la signature inconnu", "Signature state unknown"), GRIS)
        self.l_sig.configure(text=self.signature[0], fg=self.signature[1])
        self.maj_entetes()

    def demander(self, titre, champs, parent, secret=False):
        """Petite saisie : champs = [(libelle, valeur)]. Renvoie les valeurs, ou None si annule."""
        d = self.boite(titre, parent)
        d.resizable(False, False)
        saisies, resultat = [], []
        for i, (libelle, valeur) in enumerate(champs):
            tk.Label(d, text=libelle).grid(row=i, column=0, sticky="w", padx=12, pady=8)
            e = tk.Entry(d, width=34, show="•" if secret else "")
            e.insert(0, valeur)
            e.grid(row=i, column=1, padx=(0, 12))
            saisies.append(e)

        def valider(_=None):
            resultat.extend(e.get() for e in saisies)
            d.destroy()
        boutons = tk.Frame(d)
        boutons.grid(row=len(champs), column=0, columnspan=2, sticky="e", padx=12, pady=(4, 12))
        ttk.Button(boutons, text=L("Annuler", "Cancel"), command=d.destroy).pack(side="left", padx=6)
        ttk.Button(boutons, text=L("Valider", "OK"), command=valider).pack(side="left")
        d.bind("<Return>", valider)
        saisies[0].focus_set()
        d.grab_set()
        (parent or self.racine).wait_window(d)
        return resultat or None

    def action_certif(self, titre, parent, *arguments, entree=""):
        parent.configure(cursor="watch")
        parent.update_idletasks()
        r = lancer_certif(*arguments, entree=entree)
        parent.configure(cursor="")
        self.afficher_signature(r["etat"])
        for ligne in r["lignes"]:
            self.ecrire(f"[signature] {ligne}")
        (messagebox.showinfo if r["ok"] else messagebox.showwarning)(titre, "\n".join(r["lignes"]), parent=parent)

    def gerer_signature(self):
        d = self.boite(L("Signature C2PA - certificat", "C2PA signature - certificate"))
        d.resizable(False, False)
        l_etat = tk.Label(d, font=self.gras, justify="left", anchor="w", wraplength=700)
        l_etat.grid(row=0, column=0, columnspan=2, sticky="w", padx=15, pady=12)
        certificats_ = [(L("Certificats", "Certificates"), "*.p12 *.pfx *.pem *.crt *.cer"),
                        (L("Tous les fichiers", "All files"), "*")]

        def maj():
            e = lancer_certif("etat")["etat"]
            if e:
                l_etat.configure(fg=ORANGE_TEXTE if e["mode"] == "test" else VERT, text=L(
                    f"Actuellement : {e['texte']}\nListe officielle : {e['officielle']} autorités | autorités importées : {e['importees']}",
                    f"Currently: {e['texte']}\nOfficial list: {e['officielle']} authorities | imported authorities: {e['importees']}"))

        def creer():
            titre = L("Autorité maison", "Home authority")
            v = self.demander(titre, [(L("Votre nom", "Your name"), self.v_auteur.get()),
                                      (L("Organisation (facultatif)", "Organization (optional)"), "")], d)
            if v and v[0].strip():
                self.action_certif(titre, d, "creer", f"--nom={v[0]}", f"--organisation={v[1]}")

        def charger():
            titre = L("Charger un certificat", "Load a certificate")
            f = filedialog.askopenfilename(parent=d, title=L("Choisir le certificat", "Choose the certificate"),
                                           filetypes=certificats_)
            if not f:
                return
            if f.lower().endswith((".p12", ".pfx")):
                mdp = self.demander(L("Mot de passe du certificat", "Certificate password"),
                                    [(L("Mot de passe", "Password"), "")], d, secret=True)
                if mdp is not None:
                    self.action_certif(titre, d, "charger", f"--fichier={f}", entree=mdp[0])
                return
            cle = filedialog.askopenfilename(
                parent=d, title=L("Choisir la clé privée correspondante (.pem, .key)",
                                  "Choose the matching private key (.pem, .key)"),
                filetypes=[(L("Clé privée", "Private key"), "*.pem *.key"), (L("Tous les fichiers", "All files"), "*")])
            if cle:
                self.action_certif(titre, d, "charger", f"--cert={f}", f"--cle={cle}")

        def importer():
            f = filedialog.askopenfilename(
                parent=d, title=L("Choisir le certificat d'autorité à reconnaître",
                                  "Choose the authority certificate to recognize"), filetypes=certificats_)
            if f:
                self.action_certif(L("Importer une autorité", "Import an authority"), d, "importer", f"--fichier={f}")

        def exporter():
            f = filedialog.asksaveasfilename(parent=d, title=L("Enregistrer mon autorité", "Save my authority"),
                                             initialfile=L("autorite_maison.pem", "home_authority.pem"),
                                             defaultextension=".pem")
            if f:
                self.action_certif(L("Exporter mon autorité", "Export my authority"), d, "exporter", f"--fichier={f}")

        actions = (
            (creer, "Créer / renouveler mon autorité maison...", "Create / renew my home authority...",
             "Crée votre autorité et votre certificat de signature. Vos fichiers seront « reconnus par ce kit ». "
             "Si l'autorité existe déjà, elle est gardée.",
             "Creates your authority and your signing certificate. Your files will be 'recognized by this kit'. "
             "If the authority already exists, it is kept."),
            (charger, "Charger un certificat (.p12, .pfx, .pem)...", "Load a certificate (.p12, .pfx, .pem)...",
             "Certificat obtenu auprès d'une autorité (SSL.com, DigiCert...) ou d'une autre personne. "
             "Un essai de signature est fait avant de l'activer.",
             "Certificate obtained from an authority (SSL.com, DigiCert...) or from another person. "
             "A test signature is made before enabling it."),
            (lambda: self.action_certif(L("Signer sans mon nom", "Sign without my name"), d, "test"),
             "Signer sans mon nom", "Sign without my name",
             "Signe avec un certificat anonyme : la signature prouve que le fichier n'a pas été modifié, mais pas qui "
             "l'a signé. Votre autorité maison est conservée.",
             "Signs with an anonymous certificate: the signature proves the file was not modified, but not who signed "
             "it. Your home authority is kept."),
            (importer, "Importer une autorité de confiance...", "Import a trusted authority...",
             "Ajoute l'autorité d'une autre personne : les fichiers qu'elle a signés deviennent « reconnus » dans ce kit.",
             "Adds another person's authority: the files they signed become 'recognized' in this kit."),
            (exporter, "Exporter mon autorité (à partager)...", "Export my authority (to share)...",
             "Enregistre le certificat PUBLIC de votre autorité (sans clé privée) pour que d'autres kits reconnaissent "
             "vos signatures.",
             "Saves the PUBLIC certificate of your authority (without private key) so that other kits recognize your "
             "signatures."),
            (lambda: self.action_certif(L("Liste officielle C2PA", "Official C2PA list"), d, "liste"),
             "Mettre à jour la liste officielle C2PA", "Update the official C2PA list",
             "Télécharge la liste des autorités reconnues par la C2PA (Internet requis). Sert à reconnaître les "
             "signatures d'Adobe, Google, Samsung, etc.",
             "Downloads the list of authorities recognized by the C2PA (Internet required). Used to recognize "
             "signatures from Adobe, Google, Samsung, etc."),
            (lambda: self.montrer_autorites(d), "Voir les autorités reconnues...", "View recognized authorities...",
             "Affiche toutes les autorités dont les signatures sont « reconnues » : liste officielle C2PA, votre "
             "autorité, les autorités importées.",
             "Shows every authority whose signatures are 'recognized': official C2PA list, your authority, "
             "imported authorities."))

        def executer(action):
            action()
            if d.winfo_exists():
                maj()
        for i, (action, fr, en, aide_fr, aide_en) in enumerate(actions, start=1):
            ttk.Button(d, text=L(fr, en), width=38, command=lambda a=action: executer(a)).grid(
                row=i, column=0, sticky="ew", padx=(15, 10), pady=5)
            tk.Label(d, text=L(aide_fr, aide_en), fg=GRIS, justify="left", anchor="w", wraplength=400).grid(
                row=i, column=1, sticky="w", padx=(0, 15), pady=5)
        tk.Label(d, fg=ROUGE_TEXTE, justify="left", wraplength=560, text=L(
            "Les clés privées sont dans le dossier « certificats » du kit : ne partagez jamais ce dossier, seulement l'autorité exportée.",
            "Private keys are in the kit's 'certificats' folder: never share this folder, only the exported authority.")
                 ).grid(row=9, column=0, columnspan=2, sticky="w", padx=15, pady=(8, 0))
        ttk.Button(d, text=L("Fermer", "Close"), command=d.destroy).grid(row=10, column=1, sticky="e", padx=15, pady=12)
        maj()
        d.grab_set()
        return d

    def montrer_autorites(self, parent):
        r = lancer_certif("autorites")
        d = self.boite(L("Autorités reconnues par ce kit", "Authorities recognized by this kit"), parent)
        d.geometry("900x500")
        origines = {"maison": L("Votre autorité maison", "Your home authority"),
                    "importee": L("Autorité importée", "Imported authority"),
                    "officielle": L("Liste officielle C2PA", "Official C2PA list")}
        compte = dict.fromkeys(origines, 0)
        colonnes = ((L("Origine", "Origin"), 170), (L("Autorité", "Authority"), 300), (L("Organisation", "Organization"), 190),
                    (L("Pays", "Country"), 50), (L("Valable jusqu'au", "Valid until"), 140))
        t = ttk.Treeview(d, columns=[str(i) for i in range(5)], show="headings")
        for i, (nom, largeur) in enumerate(colonnes):
            t.heading(str(i), text=nom)
            t.column(str(i), width=largeur)
        t.tag_configure("kit", background="#dcf5dc")
        t.tag_configure("expiree", foreground=ROUGE_TEXTE)
        for ligne in r["lignes"]:
            p = ligne.split("\t")
            if len(p) >= 7 and p[0] == "AUT":
                compte[p[1]] += 1
                fin = p[5] + (L(" (EXPIRÉE)", " (EXPIRED)") if p[6] == "1" else "")
                t.insert("", "end", values=(origines[p[1]], p[2], p[3], p[4], fin),
                         tags=[x for x, oui in (("kit", p[1] != "officielle"), ("expiree", p[6] == "1")) if oui])
        tk.Label(d, justify="left", anchor="w", wraplength=870, text=L(
            f"Liste officielle C2PA : {compte['officielle']}  |  votre autorité maison : {compte['maison']}  |  importées : {compte['importee']}\n"
            "Une signature est « reconnue » si son certificat a été délivré par l'une de ces autorités (en vert : reconnues par ce kit seulement).",
            f"Official C2PA list: {compte['officielle']}  |  your home authority: {compte['maison']}  |  imported: {compte['importee']}\n"
            "A signature is 'recognized' if its certificate was issued by one of these authorities (green: recognized by this kit only).")
            if r["ok"] else "\n".join(r["lignes"])).pack(fill="x", padx=10, pady=8)
        ttk.Button(d, text=L("Fermer", "Close"), command=d.destroy).pack(side="bottom", pady=8)
        barre = ttk.Scrollbar(d, command=t.yview)
        t.configure(yscrollcommand=barre.set)
        barre.pack(side="right", fill="y")
        t.pack(fill="both", expand=True, padx=(10, 0))
        return d


if __name__ == "__main__":
    Fenetre(sys.argv[1:]).racine.mainloop()
