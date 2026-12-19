# marquage.ps1 (v5) - Drag-and-drop window: check, then AI marking, with the choice of the
# C2PA signing certificate. English by default, French with the language button.
# Interface glisser-déposer : vérification puis marquage IA. Anglais par défaut, bouton Français.
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$App     = $PSScriptRoot
$Racine  = Split-Path $App -Parent
$Python  = Join-Path $Racine "python\python.exe"
$Outils  = Join-Path $Racine "outils"
$Script  = Join-Path $App "marquer_ia.py"
$ScriptCertif = Join-Path $App "certificats.py"
$Reglage = Join-Path $App "reglages.json"
$global:DernierDossier = $null

# ---------- Réglages mémorisés ----------
$cfg = @{ hybride = $false; id = "XX-IA"; outil = "ComfyUI"; auteur = ""; verifier = $false; langue = "en"; horodater = $false
         nettoyer = $false; tdm = ""; licence = ""
         tsa = @("http://timestamp.digicert.com", "https://freetsa.org/tsr") }
if (Test-Path $Reglage) {
    try { $j = Get-Content $Reglage -Raw -Encoding UTF8 | ConvertFrom-Json
          foreach ($k in @("hybride","id","outil","auteur","verifier","langue","horodater","tsa","nettoyer","tdm","licence")) { if ($null -ne $j.$k) { $cfg[$k] = $j.$k } } } catch {}
}
$global:Langue = if ($cfg.langue -eq "fr") { "fr" } else { "en" }

# Texte dans la langue choisie : L "français" "English"
function L($fr, $en) { if ($global:Langue -eq "fr") { $fr } else { $en } }

function Couleur($r, $g, $b) { [System.Drawing.Color]::FromArgb($r, $g, $b) }
function Point($x, $y) { New-Object System.Drawing.Point($x, $y) }
function Taille($w, $h) { New-Object System.Drawing.Size($w, $h) }

# ---------- Fenêtre ----------
$form = New-Object System.Windows.Forms.Form
# jamais plus haute que l'écran
$form.Size = Taille 920 ([Math]::Min(965, [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea.Height))
$form.StartPosition = "CenterScreen"
$form.Font = New-Object System.Drawing.Font("Segoe UI", 9.5)
$form.MinimumSize = Taille 820 820

$zone = New-Object System.Windows.Forms.Label
$zone.TextAlign = "MiddleCenter"
$zone.Font = New-Object System.Drawing.Font("Segoe UI", 12, [System.Drawing.FontStyle]::Bold)
$zone.ForeColor = Couleur 43 87 151
$zone.BackColor = Couleur 235 241 250
$zone.BorderStyle = "FixedSingle"
$zone.Location = Point 15 15
$zone.Size = Taille 875 95
$zone.Anchor = "Top,Left,Right"
$zone.AllowDrop = $true
$form.Controls.Add($zone)

# Mode
$grpMode = New-Object System.Windows.Forms.GroupBox
$grpMode.Location = Point 15 118
$grpMode.Size = Taille 430 55
$rMarquer = New-Object System.Windows.Forms.RadioButton
$rMarquer.Location = Point 12 22; $rMarquer.AutoSize = $true
$rVerifier = New-Object System.Windows.Forms.RadioButton
$rVerifier.Location = Point 220 22; $rVerifier.AutoSize = $true
if ($cfg.verifier) { $rVerifier.Checked = $true } else { $rMarquer.Checked = $true }
$grpMode.Controls.AddRange(@($rMarquer, $rVerifier))
$form.Controls.Add($grpMode)

# Type de contenu
$grp = New-Object System.Windows.Forms.GroupBox
$grp.Location = Point 460 118
$grp.Size = Taille 430 55
$grp.Anchor = "Top,Left,Right"
$rGen = New-Object System.Windows.Forms.RadioButton
$rGen.Location = Point 12 22; $rGen.AutoSize = $true
$rHyb = New-Object System.Windows.Forms.RadioButton
$rHyb.Location = Point 230 22; $rHyb.AutoSize = $true
if ($cfg.hybride) { $rHyb.Checked = $true } else { $rGen.Checked = $true }
$grp.Controls.AddRange(@($rGen, $rHyb))
$form.Controls.Add($grp)

function Champ($valeur, $y, $max) {
    $l = New-Object System.Windows.Forms.Label
    $l.Location = Point 15 ($y + 3); $l.AutoSize = $true
    $t = New-Object System.Windows.Forms.TextBox
    $t.Text = $valeur; $t.Location = Point 220 $y
    $t.Size = Taille 670 25; $t.Anchor = "Top,Left,Right"
    if ($max) { $t.MaxLength = $max }
    $form.Controls.AddRange(@($l, $t)); return @($l, $t)
}
$lId, $tId         = Champ $cfg.id 183 8
$lOutil, $tOutil   = Champ $cfg.outil 213 0
$lAuteur, $tAuteur = Champ $cfg.auteur 243 0

function Maj-Mode {
    $m = $rMarquer.Checked
    foreach ($c in @($grp, $tId, $tOutil, $tAuteur, $grpDroits)) { if ($c) { $c.Enabled = $m } }
}
$rMarquer.Add_CheckedChanged({ Maj-Mode })
Maj-Mode

# Signature C2PA
$grpSig = New-Object System.Windows.Forms.GroupBox
$grpSig.Text = "C2PA"
$grpSig.Location = Point 15 275
$grpSig.Size = Taille 875 58
$grpSig.Anchor = "Top,Left,Right"
$lSig = New-Object System.Windows.Forms.Label
$lSig.Location = Point 12 25; $lSig.Size = Taille 640 22; $lSig.Anchor = "Top,Left,Right"
$lSig.AutoEllipsis = $true
$bSig = New-Object System.Windows.Forms.Button
$bSig.Location = Point 670 19; $bSig.Size = Taille 195 30; $bSig.Anchor = "Top,Right"
$grpSig.Controls.AddRange(@($lSig, $bSig))
$form.Controls.Add($grpSig)

# Données de production IA, fouille TDM, licence (v5)
$grpDroits = New-Object System.Windows.Forms.GroupBox
$grpDroits.Location = Point 15 339; $grpDroits.Size = Taille 875 58; $grpDroits.Anchor = "Top,Left,Right"
$chkNettoyer = New-Object System.Windows.Forms.CheckBox
$chkNettoyer.Location = Point 12 24; $chkNettoyer.AutoSize = $true; $chkNettoyer.Checked = [bool]$cfg.nettoyer
$lTdm = New-Object System.Windows.Forms.Label
$lTdm.Location = Point 345 26; $lTdm.AutoSize = $true
$cTdm = New-Object System.Windows.Forms.ComboBox
$cTdm.DropDownStyle = "DropDownList"; $cTdm.Location = Point 440 22; $cTdm.Size = Taille 135 25
$lLicence = New-Object System.Windows.Forms.Label
$lLicence.Location = Point 595 26; $lLicence.AutoSize = $true
$cLicence = New-Object System.Windows.Forms.ComboBox
$cLicence.DropDownStyle = "DropDownList"; $cLicence.Location = Point 655 22; $cLicence.Size = Taille 210 25
$cLicence.DropDownWidth = 430
$grpDroits.Controls.AddRange(@($chkNettoyer, $lTdm, $cTdm, $lLicence, $cLicence))
$form.Controls.Add($grpDroits)
$bulle = New-Object System.Windows.Forms.ToolTip; $bulle.AutoPopDelay = 20000
# codes passés au moteur, dans l'ordre des listes
$codesTdm = @("", "autoriser", "interdire")
$codesLicence = @("", "by", "by-sa", "by-nc", "by-nc-sa", "by-nd", "by-nc-nd", "cc0")
$global:ChoixTdm = [Math]::Max(0, [Array]::IndexOf($codesTdm, [string]$cfg.tdm))
$global:ChoixLicence = [Math]::Max(0, [Array]::IndexOf($codesLicence, [string]$cfg.licence))
$cTdm.Add_SelectedIndexChanged({ if ($cTdm.SelectedIndex -ge 0) { $global:ChoixTdm = $cTdm.SelectedIndex } })
$cLicence.Add_SelectedIndexChanged({ if ($cLicence.SelectedIndex -ge 0) { $global:ChoixLicence = $cLicence.SelectedIndex } })
function Remplir-Liste($liste, $textes, $choix) {
    $liste.Items.Clear(); $liste.Items.AddRange([object[]]$textes); $liste.SelectedIndex = $choix
}
Maj-Mode

$bChoisir = New-Object System.Windows.Forms.Button
$bChoisir.Location = Point 15 406; $bChoisir.Size = Taille 180 30
$bOuvrir = New-Object System.Windows.Forms.Button
$bOuvrir.Location = Point 205 406; $bOuvrir.Size = Taille 230 30
$bOuvrir.Enabled = $false
$bVider = New-Object System.Windows.Forms.Button
$bVider.Location = Point 445 406; $bVider.Size = Taille 150 30
# Bouton de langue : affiche la langue vers laquelle on bascule
$bLangue = New-Object System.Windows.Forms.Button
$bLangue.Location = Point 760 406; $bLangue.Size = Taille 130 30; $bLangue.Anchor = "Top,Right"
$bLangue.Font = New-Object System.Drawing.Font("Segoe UI", 9.5, [System.Drawing.FontStyle]::Bold)
$form.Controls.AddRange(@($bChoisir, $bOuvrir, $bVider, $bLangue))

# Horodatage (v4) : case mémorisée, dossier de projet, vérification d'un fichier
$chkHorodater = New-Object System.Windows.Forms.CheckBox
$chkHorodater.Location = Point 18 449; $chkHorodater.AutoSize = $true; $chkHorodater.Checked = [bool]$cfg.horodater
$bDossier = New-Object System.Windows.Forms.Button
$bDossier.Location = Point 300 444; $bDossier.Size = Taille 270 30
$bVerifierFichier = New-Object System.Windows.Forms.Button
$bVerifierFichier.Location = Point 580 444; $bVerifierFichier.Size = Taille 200 30
$form.Controls.AddRange(@($chkHorodater, $bDossier, $bVerifierFichier))

# ---------- Tableau de vérification ----------
$titreGrille = New-Object System.Windows.Forms.Label
$titreGrille.Font = New-Object System.Drawing.Font("Segoe UI", 9.5, [System.Drawing.FontStyle]::Bold)
$titreGrille.Location = Point 15 484; $titreGrille.AutoSize = $true
$form.Controls.Add($titreGrille)

$grille = New-Object System.Windows.Forms.DataGridView
$grille.Location = Point 15 506
$grille.Size = Taille 875 ($form.ClientSize.Height - 506 - 195)
$grille.Anchor = "Top,Bottom,Left,Right"
$grille.ReadOnly = $true
$grille.AllowUserToAddRows = $false
$grille.AllowUserToDeleteRows = $false
$grille.AllowUserToResizeRows = $false
$grille.RowHeadersVisible = $false
$grille.SelectionMode = "FullRowSelect"
$grille.MultiSelect = $false
$grille.BackgroundColor = [System.Drawing.Color]::White
$grille.AutoSizeColumnsMode = "Fill"
$grille.DefaultCellStyle.WrapMode = "True"
$grille.AutoSizeRowsMode = "AllCells"
$grille.ColumnHeadersDefaultCellStyle.Font = New-Object System.Drawing.Font("Segoe UI", 9, [System.Drawing.FontStyle]::Bold)
foreach ($c in @(@("c1", 14), @("c2", 16), @("c3", 12), @("c4", 14), @("c5", 15), @("c6", 14), @("c7", 17))) {
    $i = $grille.Columns.Add($c[0], $c[0]); $grille.Columns[$i].FillWeight = $c[1]
    $grille.Columns[$i].SortMode = "NotSortable"
}
$form.Controls.Add($grille)

# ---------- Journal ----------
$journal = New-Object System.Windows.Forms.TextBox
$journal.Multiline = $true; $journal.ReadOnly = $true; $journal.ScrollBars = "Vertical"
$journal.Font = New-Object System.Drawing.Font("Consolas", 9)
$journal.BackColor = [System.Drawing.Color]::White
$journal.Location = Point 15 ($form.ClientSize.Height - 186)
$journal.Size = Taille 875 135
$journal.Anchor = "Bottom,Left,Right"
$form.Controls.Add($journal)

$info = New-Object System.Windows.Forms.Label
$info.ForeColor = [System.Drawing.Color]::DimGray
$info.Location = Point 15 ($form.ClientSize.Height - 44); $info.Size = Taille 875 36
$info.Anchor = "Bottom,Left,Right"
$form.Controls.Add($info)

# ---------- Textes de la fenêtre (rappelé à chaque changement de langue) ----------
function Texte-Zone { L "Glissez ici vos images, vidéos ou sons`r`n1. vérification   2. marquage s'il n'y en a pas   3. vérification finale" `
                        "Drop your images, videos or sounds here`r`n1. check   2. marking if there is none   3. final check" }

function Appliquer-Langue {
    $form.Text        = L "Marquage IA v5 - vérification, marquage, signature, droits et horodatage" "AI Marking v5 - check, marking, signature, rights and timestamp"
    $chkHorodater.Text = L "Horodater (Internet requis)" "Timestamp (Internet required)"
    $bDossier.Text    = L "Horodater un dossier de projet..." "Timestamp a project folder..."
    $bVerifierFichier.Text = L "Vérifier un fichier..." "Check a file..."
    $grpDroits.Text   = L "Confidentialité et droits (pour le marquage)" "Privacy and rights (for marking)"
    $chkNettoyer.Text = L "Retirer workflow, prompts et réglages IA" "Remove AI workflow, prompts and settings"
    $lTdm.Text        = L "Fouille TDM" "Data mining"
    $lLicence.Text    = L "Licence" "License"
    Remplir-Liste $cTdm @((L "Non précisée" "Not specified"), (L "Autorisée" "Allowed"), (L "Interdite" "Prohibited")) $global:ChoixTdm
    Remplir-Liste $cLicence @((L "Aucune" "None"),
        (L "CC BY 4.0 - créditer l'auteur" "CC BY 4.0 - credit the author"),
        (L "CC BY-SA 4.0 - créditer, partager à l'identique" "CC BY-SA 4.0 - credit, share alike"),
        (L "CC BY-NC 4.0 - créditer, pas d'usage commercial" "CC BY-NC 4.0 - credit, no commercial use"),
        (L "CC BY-NC-SA 4.0 - non commercial, à l'identique" "CC BY-NC-SA 4.0 - non-commercial, share alike"),
        (L "CC BY-ND 4.0 - créditer, pas de modification" "CC BY-ND 4.0 - credit, no derivatives"),
        (L "CC BY-NC-ND 4.0 - non commercial, pas de modification" "CC BY-NC-ND 4.0 - non-commercial, no derivatives"),
        (L "CC0 1.0 - domaine public, aucun droit réservé" "CC0 1.0 - public domain, no rights reserved")) $global:ChoixLicence
    $bulle.SetToolTip($chkNettoyer, (L "Retire de la copie marquée le workflow ComfyUI, les prompts, seeds et réglages (Forge, WanGP...).`r`nLes EXIF, IPTC, l'auteur et le profil couleur sont gardés. L'original n'est pas modifié." `
        "Removes the ComfyUI workflow, prompts, seeds and settings (Forge, WanGP...) from the marked copy.`r`nEXIF, IPTC, author and color profile are kept. The original is not modified."))
    $bulle.SetToolTip($cTdm, (L "Fouille de textes et de données, dont l'entraînement d'IA.`r`n« Interdite » : vous réservez vos droits. C'est une déclaration, pas un blocage technique." `
        "Text and data mining, including AI training.`r`n'Prohibited': you reserve your rights. This is a statement, not a technical lock."))
    $bulle.SetToolTip($cLicence, (L "Une licence Creative Commons est définitive : on ne peut pas la retirer à ceux qui ont déjà le fichier." `
        "A Creative Commons license is final: it cannot be withdrawn from people who already have the file."))
    $zone.Text        = Texte-Zone
    $grpMode.Text     = L "Mode" "Mode"
    $rMarquer.Text    = L "Vérifier puis marquer" "Check, then mark"
    $rVerifier.Text   = L "Vérifier seulement" "Check only"
    $grp.Text         = L "Type de contenu (pour le marquage)" "Content type (for marking)"
    $rGen.Text        = L "Entièrement généré par IA" "Fully AI-generated"
    $rHyb.Text        = L "Hybride (humain + IA)" "Hybrid (human + AI)"
    $lId.Text         = L "Identifiant caché (8 car. max)" "Hidden identifier (8 chars max)"
    $lOutil.Text      = L "Outil / modèle utilisé" "Tool / model used"
    $lAuteur.Text     = L "Auteur" "Author"
    $grpSig.Text      = L "Signature C2PA" "C2PA signature"
    $bSig.Text        = L "Gérer la signature..." "Manage signature..."
    $bChoisir.Text    = L "Choisir des fichiers..." "Choose files..."
    $bOuvrir.Text     = L "Ouvrir le dossier des fichiers" "Open the files folder"
    $bVider.Text      = L "Vider le tableau" "Clear the table"
    $bLangue.Text     = L "English" "Français"
    $titreGrille.Text = L "Vérification des marquages (double-clic sur une ligne pour le détail)" "Mark check (double-click a row for details)"
    $entetes = @((L "Fichier" "File"), (L "Résultat" "Result"), (L "Filigrane TrustMark" "TrustMark watermark"),
                 (L "IPTC (IA déclarée)" "IPTC (declared AI)"), (L "Signature C2PA" "C2PA signature"), (L "Horodatage" "Timestamp"),
                 (L "Données IA et droits" "AI data and rights"))
    for ($i = 0; $i -lt 7; $i++) { $grille.Columns[$i].HeaderText = $entetes[$i] }
    $info.Text = L ("Un fichier déjà marqué n'est jamais modifié : son marquage ne peut être ni remplacé ni retiré. " +
                    "Les originaux restent intacts : une copie « _marque » est créée à côté. Marquez après l'export final.") `
                   ("An already marked file is never modified: its mark can be neither replaced nor removed. " +
                    "Originals stay untouched: a copy '_marked' is created next to them. Mark after the final export.")
}

function Ecrire($t) { $journal.AppendText($t + "`r`n"); [System.Windows.Forms.Application]::DoEvents() }

function Sauver-Reglages {
    @{ hybride = $rHyb.Checked; id = $tId.Text; outil = $tOutil.Text; auteur = $tAuteur.Text
       verifier = $rVerifier.Checked; langue = $global:Langue; horodater = $chkHorodater.Checked; tsa = @($cfg.tsa)
       nettoyer = $chkNettoyer.Checked; tdm = $codesTdm[$global:ChoixTdm]; licence = $codesLicence[$global:ChoixLicence] } |
        ConvertTo-Json | Set-Content $Reglage -Encoding UTF8
}

function Citer($s) { '"' + ($s -replace '"', '\"') + '"' }

# Variables d'environnement communes aux scripts Python du kit
function Preparer-Environnement($psi) {
    $psi.EnvironmentVariables["PATH"] = "$Outils;" + $psi.EnvironmentVariables["PATH"]
    $psi.EnvironmentVariables["PYTHONUTF8"] = "1"
    $psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8"
    $psi.EnvironmentVariables["PYTHONWARNINGS"] = "ignore"
    $psi.EnvironmentVariables["MARQUAGE_LANGUE"] = $global:Langue
}

function Case($couche) {
    if ($null -eq $couche) { return "" }
    switch ($couche.etat) {
        "present" { return "✔ " + $couche.texte }
        "absent"  { return "✘ " + $couche.texte }
        "altere"  { return "⚠ " + $couche.texte }
        "na"      { return "– " + $couche.texte }
        default   { return "? " + $couche.texte }
    }
}

function Statut($code) {
    switch ($code) {
        "marque"      { return @((L "✔ MARQUÉ ET VÉRIFIÉ" "✔ MARKED AND CHECKED"),   (Couleur 220 245 220)) }
        "incomplet"   { return @((L "⚠ MARQUAGE INCOMPLET" "⚠ INCOMPLETE MARKING"),  (Couleur 255 243 205)) }
        "deja_marque" { return @((L "⛔ DÉJÀ MARQUÉ : refusé" "⛔ ALREADY MARKED: refused"), (Couleur 255 228 200)) }
        "non_marque"  { return @((L "○ AUCUN MARQUAGE" "○ NO MARK"),               (Couleur 240 240 240)) }
        "dossier_horodate"     { return @((L "🕒 DOSSIER HORODATÉ" "🕒 FOLDER TIMESTAMPED"), (Couleur 215 230 250)) }
        "dossier_non_horodate" { return @((L "⚠ ZIP CRÉÉ, NON HORODATÉ" "⚠ ZIP CREATED, NOT TIMESTAMPED"), (Couleur 255 243 205)) }
        "erreur"      { return @((L "✘ ERREUR" "✘ ERROR"),                         (Couleur 255 215 215)) }
        default       { return @($code, [System.Drawing.Color]::White) }
    }
}

function Ajouter-Ligne($r) {
    $s = Statut $r.statut
    $resultat = $s[0] + "`r`n" + $r.action
    $v = $r.verif
    if ($v) { $i = $grille.Rows.Add($r.fichier, $resultat, (Case $v.trustmark), (Case $v.iptc), (Case $v.c2pa), (Case $v.horodatage), ((Case $v.droits) -replace "`n", "`r`n")) }
    else    { $i = $grille.Rows.Add($r.fichier, $resultat, "", "", "", "", "") }
    $grille.Rows[$i].DefaultCellStyle.BackColor = $s[1]
    $grille.Rows[$i].DefaultCellStyle.SelectionBackColor = $s[1]
    $grille.Rows[$i].DefaultCellStyle.SelectionForeColor = [System.Drawing.Color]::Black
    $grille.Rows[$i].Tag = "$($r.fichier)`r`n$($s[0])`r`n$($r.action)`r`n`r`n$($r.detail -replace "`n", "`r`n")"
    $grille.FirstDisplayedScrollingRowIndex = $i
    [System.Windows.Forms.Application]::DoEvents()
}

function Kit-Non-Prepare {
    [System.Windows.Forms.MessageBox]::Show(
        (L "Le kit n'est pas préparé.`r`nLancez d'abord 1_PREPARER_LA_CLE.bat (avec Internet)." `
           "The kit is not prepared.`r`nFirst run 1_PREPARER_LA_CLE.bat (Internet required)."),
        (L "Marquage IA" "AI Marking")) | Out-Null
}

function Traiter($fichiers, $verifSeule) {
    if (-not (Test-Path $Python)) { Kit-Non-Prepare; return }
    # fichiers, et dossiers de projet (zippés puis horodatés)
    $fichiers = @($fichiers | Where-Object { Test-Path -LiteralPath $_ })
    if ($fichiers.Count -eq 0) { Ecrire (L "Aucun fichier ou dossier valide." "No valid file or folder."); return }
    Sauver-Reglages
    $zone.Text = if ($rVerifier.Checked) { L "Vérification en cours..." "Checking..." } else { L "Vérification et marquage en cours..." "Checking and marking..." }
    $zone.AllowDrop = $false; $bChoisir.Enabled = $false; $grpMode.Enabled = $false; $bSig.Enabled = $false; $bLangue.Enabled = $false
    $bDossier.Enabled = $false; $bVerifierFichier.Enabled = $false; $chkHorodater.Enabled = $false; $grpDroits.Enabled = $false
    $form.Cursor = "WaitCursor"
    Ecrire ("-" * 70); Ecrire (L "$($fichiers.Count) fichier(s) - chargement des outils..." "$($fichiers.Count) file(s) - loading the tools...")

    $arg = @("-u", (Citer $Script))
    $arg += $fichiers | ForEach-Object { Citer $_ }
    if ($rHyb.Checked) { $arg += "--hybride" }
    if ($rVerifier.Checked -or $verifSeule) { $arg += "--verifier-seulement" }
    if ($chkHorodater.Checked -and -not ($rVerifier.Checked -or $verifSeule)) { $arg += "--horodater" }
    if ($chkNettoyer.Checked) { $arg += "--nettoyer" }
    if ($global:ChoixTdm -gt 0) { $arg += @("--tdm", $codesTdm[$global:ChoixTdm]) }
    if ($global:ChoixLicence -gt 0) { $arg += @("--licence", $codesLicence[$global:ChoixLicence]) }
    $arg += @("--tsa", (Citer (@($cfg.tsa) -join ";")))
    $arg += @("--id", (Citer $tId.Text), "--outil", (Citer $tOutil.Text), "--auteur", (Citer $tAuteur.Text))

    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $Python
    $psi.Arguments = $arg -join " "
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.CreateNoWindow = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    Preparer-Environnement $psi
    try {
        $p = [System.Diagnostics.Process]::Start($psi)
        while (($ligne = $p.StandardOutput.ReadLine()) -ne $null) {
            if ($ligne.StartsWith("@@")) {
                try { Ajouter-Ligne ($ligne.Substring(2) | ConvertFrom-Json) } catch { Ecrire (L "[interface] ligne de résultat illisible" "[window] unreadable result line") }
            } else { Ecrire $ligne }
        }
        $p.WaitForExit()
    } catch { Ecrire ((L "[ERREUR] " "[ERROR] ") + $_.Exception.Message) }

    $global:DernierDossier = Split-Path $fichiers[0] -Parent
    $bOuvrir.Enabled = $true
    $zone.Text = Texte-Zone
    $zone.AllowDrop = $true; $bChoisir.Enabled = $true; $grpMode.Enabled = $true; $bSig.Enabled = $true; $bLangue.Enabled = $true
    $bDossier.Enabled = $true; $bVerifierFichier.Enabled = $true; $chkHorodater.Enabled = $true; Maj-Mode
    $form.Cursor = "Default"
}

# ---------- Signature C2PA ----------
function Lancer-Certif($arguments, $entree) {
    # Lance certificats.py ; $entree (mot de passe) est envoyé sur l'entrée standard, jamais en argument.
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $Python
    $psi.Arguments = (@("-u", (Citer $ScriptCertif)) + $arguments) -join " "
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardInput = $true
    $psi.CreateNoWindow = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    Preparer-Environnement $psi
    $res = @{ lignes = @(); etat = $null; ok = $false }
    try {
        $p = [System.Diagnostics.Process]::Start($psi)
        $octets = [System.Text.Encoding]::UTF8.GetBytes("$entree`n")
        $p.StandardInput.BaseStream.Write($octets, 0, $octets.Length)
        $p.StandardInput.Close()
        while (($l = $p.StandardOutput.ReadLine()) -ne $null) {
            if ($l.StartsWith("@@")) { try { $res.etat = $l.Substring(2) | ConvertFrom-Json } catch {} }
            else { $res.lignes += $l }
        }
        $p.WaitForExit()
        $res.ok = ($p.ExitCode -eq 0)
    } catch { $res.lignes += (L "[ERREUR] " "[ERROR] ") + $_.Exception.Message }
    return $res
}

function Afficher-Etat-Signature($etat) {
    if (-not $etat) { $lSig.Text = L "État de la signature inconnu" "Signature state unknown"; return }
    $lSig.Text = $etat.texte
    $lSig.ForeColor = if ($etat.mode -eq "test") { [System.Drawing.Color]::DarkOrange } else { [System.Drawing.Color]::DarkGreen }
}

function Maj-Signature {
    if (-not (Test-Path $Python)) { $lSig.Text = L "Kit non préparé" "Kit not prepared"; return }
    Afficher-Etat-Signature (Lancer-Certif @("etat") "").etat
}

function Action-Certif($arguments, $entree, $titre) {
    $form.Cursor = "WaitCursor"
    $r = Lancer-Certif $arguments $entree
    $form.Cursor = "Default"
    Afficher-Etat-Signature $r.etat
    foreach ($l in $r.lignes) { Ecrire "[signature] $l" }
    $icone = if ($r.ok) { "Information" } else { "Warning" }
    [System.Windows.Forms.MessageBox]::Show(($r.lignes -join "`r`n"), $titre, "OK", $icone) | Out-Null
    return $r.ok
}

function Demander($titre, $champs, $motDePasse) {
    # Petite boîte de saisie : $champs = liste de @(libellé, valeur par défaut). Renvoie les valeurs ou $null.
    $d = New-Object System.Windows.Forms.Form
    $d.Text = $titre; $d.FormBorderStyle = "FixedDialog"; $d.StartPosition = "CenterParent"
    $d.MaximizeBox = $false; $d.MinimizeBox = $false; $d.Font = $form.Font
    $y = 15; $boites = @()
    foreach ($c in $champs) {
        $l = New-Object System.Windows.Forms.Label; $l.Text = $c[0]; $l.Location = Point 15 ($y + 3); $l.AutoSize = $true
        $t = New-Object System.Windows.Forms.TextBox; $t.Text = $c[1]; $t.Location = Point 170 $y; $t.Size = Taille 300 25
        if ($motDePasse) { $t.UseSystemPasswordChar = $true }
        $d.Controls.AddRange(@($l, $t)); $boites += $t; $y += 32
    }
    $ok = New-Object System.Windows.Forms.Button; $ok.Text = L "Valider" "OK"; $ok.Location = Point 290 ($y + 8); $ok.Size = Taille 85 30
    $ok.DialogResult = "OK"
    $an = New-Object System.Windows.Forms.Button; $an.Text = L "Annuler" "Cancel"; $an.Location = Point 385 ($y + 8); $an.Size = Taille 85 30
    $an.DialogResult = "Cancel"
    $d.Controls.AddRange(@($ok, $an)); $d.AcceptButton = $ok; $d.CancelButton = $an
    $d.ClientSize = Taille 490 ($y + 50)
    if ($d.ShowDialog($form) -ne "OK") { return $null }
    return @($boites | ForEach-Object { $_.Text })
}

function Afficher-Autorites($parent) {
    # Tableau des autorités reconnues : votre autorité, autorités importées, liste officielle C2PA.
    $r = Lancer-Certif @("autorites") ""
    $v = New-Object System.Windows.Forms.Form
    $v.Text = L "Autorités reconnues par ce kit" "Authorities recognized by this kit"
    $v.StartPosition = "CenterParent"; $v.Font = $form.Font
    $v.ClientSize = Taille 900 520; $v.MinimizeBox = $false
    $info = New-Object System.Windows.Forms.Label; $info.Dock = "Top"; $info.Height = 46
    $info.Padding = New-Object System.Windows.Forms.Padding(8, 6, 8, 0)
    $g = New-Object System.Windows.Forms.DataGridView
    $g.Dock = "Fill"; $g.ReadOnly = $true; $g.AllowUserToAddRows = $false; $g.AllowUserToDeleteRows = $false
    $g.RowHeadersVisible = $false; $g.SelectionMode = "FullRowSelect"; $g.AutoSizeColumnsMode = "Fill"
    $g.BackgroundColor = [System.Drawing.Color]::White
    foreach ($c in @(@((L "Origine" "Origin"), 22), @((L "Autorité" "Authority"), 40), @((L "Organisation" "Organization"), 26),
                     @((L "Pays" "Country"), 7), @((L "Valable jusqu'au" "Valid until"), 17))) {
        $i = $g.Columns.Add($c[0], $c[0]); $g.Columns[$i].FillWeight = $c[1] }
    $origines = @{ "maison" = (L "Votre autorité maison" "Your home authority")
                   "importee" = (L "Autorité importée" "Imported authority")
                   "officielle" = (L "Liste officielle C2PA" "Official C2PA list") }
    $n = @{ "maison" = 0; "importee" = 0; "officielle" = 0 }
    foreach ($l in $r.lignes) {
        $p = $l -split "`t"
        if ($p.Count -ge 7 -and $p[0] -eq "AUT") {
            $fin = if ($p[6] -eq "1") { $p[5] + (L " (EXPIRÉE)" " (EXPIRED)") } else { $p[5] }
            $i = $g.Rows.Add($origines[$p[1]], $p[2], $p[3], $p[4], $fin)
            $n[$p[1]] = 1 + [int]$n[$p[1]]
            if ($p[1] -ne "officielle") { $g.Rows[$i].DefaultCellStyle.BackColor = Couleur 220 245 220 }
            if ($p[6] -eq "1") { $g.Rows[$i].DefaultCellStyle.ForeColor = [System.Drawing.Color]::Firebrick }
        }
    }
    $info.Text = (L "Liste officielle C2PA : $($n.officielle)  |  votre autorité maison : $($n.maison)  |  importées : $($n.importee)" `
                    "Official C2PA list: $($n.officielle)  |  your home authority: $($n.maison)  |  imported: $($n.importee)") + "`r`n" +
                 (L "Une signature est « reconnue » si son certificat a été délivré par l'une de ces autorités (en vert : reconnues par ce kit seulement)." `
                    "A signature is 'recognized' if its certificate was issued by one of these authorities (green: recognized by this kit only).")
    if (-not $r.ok) { $info.Text = ($r.lignes -join " ") }
    $fermer = New-Object System.Windows.Forms.Button; $fermer.Text = L "Fermer" "Close"; $fermer.Dock = "Bottom"; $fermer.Height = 32
    $fermer.DialogResult = "Cancel"; $v.CancelButton = $fermer
    $v.Controls.AddRange(@($g, $info, $fermer))
    [void]$v.ShowDialog($parent)
}

function Gerer-Signature {
    if (-not (Test-Path $Python)) { Kit-Non-Prepare; return }
    $d = New-Object System.Windows.Forms.Form
    $d.Text = L "Signature C2PA - certificat" "C2PA signature - certificate"
    $d.FormBorderStyle = "FixedDialog"; $d.StartPosition = "CenterParent"
    $d.MaximizeBox = $false; $d.MinimizeBox = $false; $d.Font = $form.Font; $d.ClientSize = Taille 700 470

    $etat = New-Object System.Windows.Forms.Label
    $etat.Location = Point 15 12; $etat.Size = Taille 670 40; $etat.Font = New-Object System.Drawing.Font("Segoe UI", 9.5, [System.Drawing.FontStyle]::Bold)
    $d.Controls.Add($etat)
    $majEtat = { $r = Lancer-Certif @("etat") ""; if ($r.etat) {
        $etat.Text = (L "Actuellement : " "Currently: ") + $r.etat.texte + "`r`n" +
            (L "Liste officielle : $($r.etat.officielle) autorités | autorités importées : $($r.etat.importees)" `
               "Official list: $($r.etat.officielle) authorities | imported authorities: $($r.etat.importees)")
        $etat.ForeColor = if ($r.etat.mode -eq "test") { [System.Drawing.Color]::DarkOrange } else { [System.Drawing.Color]::DarkGreen } } }
    & $majEtat

    $y = 65
    $ajouter = {
        param($texte, $aide, $action)
        $b = New-Object System.Windows.Forms.Button; $b.Text = $texte; $b.Location = Point 15 $y; $b.Size = Taille 300 50
        $l = New-Object System.Windows.Forms.Label; $l.Text = $aide; $l.Location = Point 325 ($y + 2); $l.Size = Taille 360 52
        $l.ForeColor = [System.Drawing.Color]::DimGray
        $b.Add_Click($action); $d.Controls.AddRange(@($b, $l))
        Set-Variable -Name y -Value ($y + 60) -Scope 1
    }

    & $ajouter (L "Créer / renouveler mon autorité maison..." "Create / renew my home authority...") `
        (L "Crée votre autorité et votre certificat de signature. Vos fichiers seront « reconnus par ce kit ». Si l'autorité existe déjà, elle est gardée." `
           "Creates your authority and your signing certificate. Your files will be 'recognized by this kit'. If the authority already exists, it is kept.") {
        $v = Demander (L "Autorité maison" "Home authority") @(@((L "Votre nom" "Your name"), $tAuteur.Text), @((L "Organisation (facultatif)" "Organization (optional)"), "")) $false
        if ($v -and $v[0].Trim()) {
            Action-Certif @("creer", "--nom", (Citer $v[0]), "--organisation", (Citer $v[1])) "" (L "Autorité maison" "Home authority") | Out-Null; & $majEtat }
    }
    & $ajouter (L "Charger un certificat (.p12, .pfx, .pem)..." "Load a certificate (.p12, .pfx, .pem)...") `
        (L "Certificat obtenu auprès d'une autorité (SSL.com, DigiCert...) ou d'une autre personne. Un essai de signature est fait avant de l'activer." `
           "Certificate obtained from an authority (SSL.com, DigiCert...) or from another person. A test signature is made before enabling it.") {
        $titre = L "Charger un certificat" "Load a certificate"
        $o = New-Object System.Windows.Forms.OpenFileDialog
        $o.Title = L "Choisir le certificat" "Choose the certificate"
        $o.Filter = L "Certificats|*.p12;*.pfx;*.pem;*.crt;*.cer|Tous les fichiers|*.*" "Certificates|*.p12;*.pfx;*.pem;*.crt;*.cer|All files|*.*"
        if ($o.ShowDialog() -ne "OK") { return }
        $ext = [System.IO.Path]::GetExtension($o.FileName).ToLower()
        if ($ext -in ".p12", ".pfx") {
            $mdp = Demander (L "Mot de passe du certificat" "Certificate password") @(,@((L "Mot de passe" "Password"), "")) $true
            if ($null -eq $mdp) { return }
            Action-Certif @("charger", "--fichier", (Citer $o.FileName)) $mdp[0] $titre | Out-Null
        } else {
            $k = New-Object System.Windows.Forms.OpenFileDialog
            $k.Title = L "Choisir la clé privée correspondante (.pem, .key)" "Choose the matching private key (.pem, .key)"
            $k.Filter = L "Clé privée|*.pem;*.key|Tous les fichiers|*.*" "Private key|*.pem;*.key|All files|*.*"
            if ($k.ShowDialog() -ne "OK") { return }
            Action-Certif @("charger", "--cert", (Citer $o.FileName), "--cle", (Citer $k.FileName)) "" $titre | Out-Null
        }
        & $majEtat
    }
    & $ajouter (L "Signer sans mon nom" "Sign without my name") `
        (L "Signe avec un certificat anonyme : la signature prouve que le fichier n'a pas été modifié, mais pas qui l'a signé. Votre autorité maison est conservée." `
           "Signs with an anonymous certificate: the signature proves the file was not modified, but not who signed it. Your home authority is kept.") {
        Action-Certif @("test") "" (L "Signer sans mon nom" "Sign without my name") | Out-Null; & $majEtat
    }
    & $ajouter (L "Importer une autorité de confiance..." "Import a trusted authority...") `
        (L "Ajoute l'autorité d'une autre personne : les fichiers qu'elle a signés deviennent « reconnus » dans ce kit." `
           "Adds another person's authority: the files they signed become 'recognized' in this kit.") {
        $o = New-Object System.Windows.Forms.OpenFileDialog
        $o.Title = L "Choisir le certificat d'autorité à reconnaître" "Choose the authority certificate to recognize"
        $o.Filter = L "Certificat d'autorité|*.pem;*.crt;*.cer|Tous les fichiers|*.*" "Authority certificate|*.pem;*.crt;*.cer|All files|*.*"
        if ($o.ShowDialog() -eq "OK") { Action-Certif @("importer", "--fichier", (Citer $o.FileName)) "" (L "Importer une autorité" "Import an authority") | Out-Null; & $majEtat }
    }
    & $ajouter (L "Exporter mon autorité (à partager)..." "Export my authority (to share)...") `
        (L "Enregistre le certificat PUBLIC de votre autorité (sans clé privée) pour que d'autres kits reconnaissent vos signatures." `
           "Saves the PUBLIC certificate of your authority (without private key) so that other kits recognize your signatures.") {
        $s = New-Object System.Windows.Forms.SaveFileDialog
        $s.Title = L "Enregistrer mon autorité" "Save my authority"
        $s.FileName = L "autorite_maison.pem" "home_authority.pem"; $s.Filter = L "Certificat PEM|*.pem" "PEM certificate|*.pem"
        if ($s.ShowDialog() -eq "OK") { Action-Certif @("exporter", "--fichier", (Citer $s.FileName)) "" (L "Exporter mon autorité" "Export my authority") | Out-Null }
    }
    & $ajouter (L "Mettre à jour la liste officielle C2PA" "Update the official C2PA list") `
        (L "Télécharge la liste des autorités reconnues par la C2PA (Internet requis). Sert à reconnaître les signatures d'Adobe, Google, Samsung, etc." `
           "Downloads the list of authorities recognized by the C2PA (Internet required). Used to recognize signatures from Adobe, Google, Samsung, etc.") {
        Action-Certif @("liste") "" (L "Liste officielle C2PA" "Official C2PA list") | Out-Null; & $majEtat
    }
    & $ajouter (L "Voir les autorités reconnues..." "View recognized authorities...") `
        (L "Affiche toutes les autorités dont les signatures sont « reconnues » : liste officielle C2PA (Adobe, Google, Samsung...), votre autorité, les autorités importées." `
           "Shows every authority whose signatures are 'recognized': official C2PA list (Adobe, Google, Samsung...), your authority, imported authorities.") {
        Afficher-Autorites $d
    }

    $note = New-Object System.Windows.Forms.Label
    $note.Text = L "Les clés privées sont dans le dossier 'certificats' du kit : ne partagez jamais ce dossier, seulement l'autorité exportée." `
                   "Private keys are in the kit's 'certificats' folder: never share this folder, only the exported authority."
    $note.ForeColor = [System.Drawing.Color]::Firebrick; $note.Location = Point 15 ($y + 2); $note.Size = Taille 560 36
    $fermer = New-Object System.Windows.Forms.Button; $fermer.Text = L "Fermer" "Close"; $fermer.Location = Point 595 ($y + 4); $fermer.Size = Taille 90 30
    $fermer.DialogResult = "Cancel"; $d.CancelButton = $fermer
    $d.Controls.AddRange(@($note, $fermer))
    $d.ClientSize = Taille 700 ($y + 50)
    [void]$d.ShowDialog($form)
    Maj-Signature
}

# ---------- Événements ----------
$bSig.Add_Click({ Gerer-Signature })
$bLangue.Add_Click({
    $global:Langue = if ($global:Langue -eq "fr") { "en" } else { "fr" }
    Appliquer-Langue
    Maj-Signature
    Sauver-Reglages
    Ecrire (L "Langue : français." "Language: English.")
})
$zone.Add_DragEnter({ param($s, $e)
    if ($e.Data.GetDataPresent([System.Windows.Forms.DataFormats]::FileDrop)) { $e.Effect = "Copy" } else { $e.Effect = "None" } })
$zone.Add_DragDrop({ param($s, $e) Traiter ($e.Data.GetData([System.Windows.Forms.DataFormats]::FileDrop)) })
$bChoisir.Add_Click({
    $d = New-Object System.Windows.Forms.OpenFileDialog
    $d.Multiselect = $true
    $d.Filter = L "Médias|*.png;*.jpg;*.jpeg;*.webp;*.mp4;*.mov;*.wav;*.mp3;*.m4a;*.flac|Tous les fichiers|*.*" `
                  "Media|*.png;*.jpg;*.jpeg;*.webp;*.mp4;*.mov;*.wav;*.mp3;*.m4a;*.flac|All files|*.*"
    if ($d.ShowDialog() -eq "OK") { Traiter $d.FileNames } })
$bOuvrir.Add_Click({ if ($global:DernierDossier) { Start-Process explorer.exe $global:DernierDossier } })
$bVider.Add_Click({ $grille.Rows.Clear() })
$bDossier.Add_Click({
    $d = New-Object System.Windows.Forms.FolderBrowserDialog
    $d.Description = L "Choisissez le dossier de projet à horodater (il ne sera pas modifié : un zip daté est créé à côté)." `
                       "Choose the project folder to timestamp (it is not modified: a dated zip is created next to it)."
    if ($d.ShowDialog() -eq "OK") { Traiter @($d.SelectedPath) } })
$bVerifierFichier.Add_Click({
    $d = New-Object System.Windows.Forms.OpenFileDialog
    $d.Multiselect = $true
    $d.Title = L "Fichier(s) à vérifier (marquages et jeton d'horodatage)" "File(s) to check (marks and timestamp token)"
    $d.Filter = L "Tous les fichiers|*.*" "All files|*.*"
    if ($d.ShowDialog() -eq "OK") { Traiter $d.FileNames $true } })
$grille.Add_CellDoubleClick({ param($s, $e)
    if ($e.RowIndex -ge 0) {
        [System.Windows.Forms.MessageBox]::Show($grille.Rows[$e.RowIndex].Tag, (L "Détail de la vérification" "Check details")) | Out-Null } })
$form.Add_FormClosing({ Sauver-Reglages })

# Fichiers glissés directement sur MARQUAGE.bat
$depart = @($args)
if ($depart.Count -gt 0) { $form.Add_Shown({ Traiter $depart }) }

Appliquer-Langue
Maj-Signature
Ecrire (L "Prêt. Glissez des fichiers dans la zone bleue." "Ready. Drop files in the blue area.")
[void]$form.ShowDialog()
