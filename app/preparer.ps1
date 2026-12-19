# preparer.ps1 - Prepare le kit portable de marquage IA (a lancer UNE fois, avec Internet)
# Tout est installe DANS le dossier du kit (cle USB) : rien n'est installe sur le PC.
param([switch]$SansFiligrane)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$App     = $PSScriptRoot
$Racine  = Split-Path $App -Parent
$Py      = Join-Path $Racine "python"
$Outils  = Join-Path $Racine "outils"
$Tmp     = Join-Path $Racine "_telechargements"
$PyVer   = "3.12.8"
# Force l'UTF-8 dans Python : sinon certains paquets (ex. trustmark) echouent
# a l'installation sous Windows francais (UnicodeDecodeError 'charmap').
$env:PYTHONUTF8 = "1"

function Etape($t) { Write-Host ""; Write-Host "=== $t ===" -ForegroundColor Cyan }
New-Item -ItemType Directory -Force -Path $Py, $Outils, $Tmp | Out-Null

# 1. Python portable (version "embeddable" officielle)
Etape "1/6 Python portable $PyVer"
if (-not (Test-Path "$Py\python.exe")) {
    $zip = "$Tmp\python.zip"
    Invoke-WebRequest "https://www.python.org/ftp/python/$PyVer/python-$PyVer-embed-amd64.zip" -OutFile $zip
    Expand-Archive $zip -DestinationPath $Py -Force
    # Active les bibliotheques installees (site-packages)
    $pth = Get-ChildItem $Py -Filter "python*._pth" | Select-Object -First 1
    (Get-Content $pth.FullName) -replace "^#\s*import site", "import site" | Set-Content $pth.FullName
    Add-Content $pth.FullName "Lib\site-packages"
    Invoke-WebRequest "https://bootstrap.pypa.io/get-pip.py" -OutFile "$Tmp\get-pip.py"
    & "$Py\python.exe" "$Tmp\get-pip.py" --no-warn-script-location
} else { Write-Host "Deja present / already present." }

# 2. Bibliotheques Python
Etape "2/6 Bibliotheques Python / Python libraries"
# pillow : images ; cryptography : certificats de signature C2PA (autorite maison, .p12)
# asn1crypto : jetons d'horodatage RFC 3161 (.tsr) ; mutagen : donnees des fichiers MP3, FLAC, OGG
& "$Py\python.exe" -m pip install --no-warn-script-location --upgrade pillow cryptography asn1crypto mutagen
if ($LASTEXITCODE -ne 0) { throw "Echec de l'installation de pillow / cryptography / asn1crypto / mutagen - installation failed." }
if (-not $SansFiligrane) {
    Write-Host "Installation de PyTorch (version processeur, environ 1 Go) / installing PyTorch (CPU, about 1 GB)..."
    & "$Py\python.exe" -m pip install --no-warn-script-location torch torchvision --index-url https://download.pytorch.org/whl/cpu
    & "$Py\python.exe" -m pip install --no-warn-script-location trustmark
    if ($LASTEXITCODE -ne 0) { throw "Echec de l'installation de TrustMark / TrustMark installation failed (see above)." }
    Write-Host "Telechargement des modeles TrustMark / downloading the TrustMark models..."
    & "$Py\python.exe" -c "from trustmark import TrustMark; TrustMark(verbose=False, model_type='Q'); print('TrustMark pret')"
    if ($LASTEXITCODE -ne 0) { throw "Echec du telechargement des modeles TrustMark / TrustMark model download failed." }
} else { Write-Host "Filigrane TrustMark ignore / TrustMark watermark skipped (-SansFiligrane)." }

# 3. ExifTool (version Windows officielle)
Etape "3/6 ExifTool"
if (-not (Test-Path "$Outils\exiftool.exe")) {
    # Le zip Windows n'est plus sur exiftool.org : il est publie sur SourceForge,
    # parfois avec un peu de retard sur ver.txt. On prend le dernier zip 64 bits
    # reellement present dans la liste des fichiers.
    $rss = (Invoke-WebRequest "https://sourceforge.net/projects/exiftool/rss?path=/" -UseBasicParsing).Content
    $nom = [regex]::Matches($rss, 'exiftool-[\d.]+_64\.zip') | Select-Object -First 1 -ExpandProperty Value
    if (-not $nom) { throw "Aucune version Windows d'ExifTool trouvee / no Windows ExifTool found on SourceForge." }
    Write-Host "Version : $nom"
    $zip = "$Tmp\exiftool.zip"
    Invoke-WebRequest "https://sourceforge.net/projects/exiftool/files/$nom/download" -OutFile $zip -UserAgent "Wget" -UseBasicParsing
    $dest = "$Tmp\exiftool"
    Expand-Archive $zip -DestinationPath $dest -Force
    $exe = Get-ChildItem $dest -Recurse -Filter "exiftool*.exe" | Select-Object -First 1
    Copy-Item $exe.FullName "$Outils\exiftool.exe" -Force
    $files = Get-ChildItem $dest -Recurse -Directory -Filter "exiftool_files" | Select-Object -First 1
    if ($files) { Copy-Item $files.FullName "$Outils\exiftool_files" -Recurse -Force }
} else { Write-Host "Deja present / already present." }

# 4. c2patool (derniere version Windows sur GitHub)
Etape "4/6 c2patool"
if (-not (Test-Path "$Outils\c2patool.exe")) {
    $rels = Invoke-RestMethod "https://api.github.com/repos/contentauth/c2pa-rs/releases?per_page=60" -Headers @{ "User-Agent" = "kit-marquage" }
    $asset = $rels | Where-Object { $_.tag_name -like "c2patool*" -and -not $_.prerelease } |
             ForEach-Object { $_.assets } |
             Where-Object { $_.name -like "*windows*" -and $_.name -like "*.zip" } |
             Select-Object -First 1
    if (-not $asset) { throw "Aucune version Windows de c2patool trouvee / no Windows c2patool found on GitHub." }
    Write-Host "Version : $($asset.name)"
    $zip = "$Tmp\c2patool.zip"
    Invoke-WebRequest $asset.browser_download_url -OutFile $zip
    Expand-Archive $zip -DestinationPath "$Tmp\c2patool" -Force
    $exe = Get-ChildItem "$Tmp\c2patool" -Recurse -Filter "c2patool.exe" | Select-Object -First 1
    Copy-Item $exe.FullName "$Outils\c2patool.exe" -Force
} else { Write-Host "Deja present / already present." }

# 5. Liste de confiance officielle C2PA (pour reconnaitre les signataires)
Etape "5/6 Liste de confiance C2PA / C2PA trust list"
& "$Py\python.exe" "$App\certificats.py" liste
if ($LASTEXITCODE -ne 0) { Write-Host "Liste non telechargee : le kit fonctionne, mettez-la a jour plus tard (Gerer la signature). / List not downloaded: the kit works, update it later (Manage signature)." -ForegroundColor Yellow }

# 6. Nettoyage et test
Etape "6/6 Verification / check"
Remove-Item $Tmp -Recurse -Force -ErrorAction SilentlyContinue
& "$Outils\exiftool.exe" -ver
& "$Outils\c2patool.exe" --version
& "$Py\python.exe" --version

Write-Host ""
Write-Host "Kit pret. Lancez 'Launch the tagging app.bat' et glissez vos fichiers dans la fenetre." -ForegroundColor Green; Write-Host "Kit ready. Run 'Launch the tagging app.bat' and drop your files in the window." -ForegroundColor Green
