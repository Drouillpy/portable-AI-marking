# Portable AI marking kit v5 (Windows 10 / 11, macOS)

A portable kit that **checks, then marks** images, videos and sounds made with AI, without installing anything on the computer. Everything stays in the kit's folder (a USB stick works).

The window is in **English by default**. The **Français** button switches it to French, and the choice is remembered.

## What the kit does

Each dropped file goes through three steps:

1. **Check**: the kit looks for existing marks:
   - TrustMark invisible watermark (images),
   - IPTC `DigitalSourceType` metadata,
   - C2PA signature (Content Credentials), including those added by Adobe, Google, a camera…
2. **Decision**:
   - no mark found: full marking on a copy named `name_marked.ext` (the added text can be changed in the **Marking** section);
   - already marked: **refused**. The file is neither modified nor copied. An existing mark can be neither replaced nor removed, even if it is altered.
3. **Final check**: the marked copy is read back and each mark is checked.

The result is shown in a coloured table:

| Colour | Meaning |
|---|---|
| green | marked and checked |
| orange | already marked, refused |
| yellow | incomplete marking |
| red | error |

In the **Timestamp** column, an orange cell means the file has no `.tsr` token and none was requested. A red cell means a timestamp was requested but could not be obtained.

Double-click a row for details (signer, declared tool, source type). The **Check only** mode reads the marks without writing anything.

### The three marks

| Mark | Files | Tool |
|---|---|---|
| TrustMark invisible watermark, survives compression | PNG, JPG, WEBP (full version only) | [TrustMark](https://github.com/adobe/trustmark) |
| IPTC `DigitalSourceType` (AI-generated or hybrid) and author | images, MP4 / MOV videos, MP3, WAV and M4A sounds (not FLAC) | [ExifTool](https://exiftool.org) |
| C2PA signature | all supported formats | [c2patool](https://github.com/contentauth/c2pa-rs) |

## Installation on Windows

1. Download or clone this repository onto a USB stick or into a folder.
2. On a PC with Internet, run once:
   - `1_PREPARER_LA_CLE.bat`: full version, with watermark (about 1.2 GB);
   - or `1b_PREPARER_VERSION_LEGERE.bat`: without TrustMark watermark (about 100 MB).

   The script downloads into the kit's folder: the official portable Python, the libraries, ExifTool, c2patool and the official C2PA trust list. Nothing is installed on Windows.
3. Run `MARQUAGE.bat`, then drop your files in the blue area (or onto the `.bat` icon).

After setup, the kit works offline.

## Installation on a Mac

For Apple Silicon and Intel Macs. The full version needs macOS 14 or later on Apple Silicon.

1. Download or clone this repository into a folder.
2. With Internet, run `PREPARER_MAC.command` once and choose the full version (with watermark, about 1 GB) or the light one (about 200 MB).

   These scripts are not signed by Apple, so macOS may refuse to open the file downloaded from GitHub. Two ways around it:
   - open **Terminal**, type `bash ` (with a space), drop `PREPARER_MAC.command` onto the window, press Enter;
   - or, after the refusal: **System Settings > Privacy & Security > Open Anyway**.
3. Open `MARQUAGE_MAC.app`, created by the setup, then drop your files in the blue area (or onto the app's icon). If the app does not open, `MARQUAGE_MAC.command` opens the same window and shows any error in Terminal.

macOS asks for permission the first time the kit reads the Desktop, Documents or a USB stick: accept, otherwise it cannot read your files.

**One USB stick for both systems**: Windows uses `python/` and `outils/`, the Mac uses `python_mac/` and `outils_mac/`. Run each setup once. Settings and certificates are shared. Format the stick as exFAT: a Mac cannot write to NTFS.

## C2PA signature: who signs?

The **Manage signature...** button offers:

- **Create / renew my home authority**: creates your own certificate authority and signing certificate. Your files show "signer recognized by this kit".
- **Load a certificate** (`.p12`, `.pfx`, or `.pem` + key): for example a certificate from an authority of the official C2PA list. A test signature is made before it is enabled.
- **Sign without my name**: anonymous certificate (the c2patool trial certificate). The signature proves the file was not modified, but not who signed it.
- **Import / export an authority**: to recognize another person's signatures, they export their authority (public file) and you import it.
- **Update the official C2PA list** and **View recognized authorities**.

**What "recognized" means**: a home authority is recognized only by kits that imported it. contentcredentials.org/verify and social networks will still show an unknown signer. Only an authority from the official C2PA trust list is recognized everywhere, and it issues certificates only to software that passed the C2PA conformance program.

## Timestamping (v4)

A timestamp proves that **this exact file existed at a given date**, with a time certified by a third party (the PC clock is worth nothing as proof). It is optional and never blocking: without Internet, marking is done anyway and the log says so clearly.

- **Timestamp (Internet required)** box: when marking, the kit
  1. timestamps the C2PA signature (the check then shows the certified time);
  2. computes the SHA-256 of the final marked file and sends **only this fingerprint** to a timestamping service. The answer is saved next to the file: `name_marked.ext.tsr` (standard RFC 3161 token) and `name_marked.ext.horodatage.txt` (readable summary and the command to check it).
- **Timestamp a project folder...** (or drop a folder): creates `FolderName_YYYY-MM-DD_HHMM.zip` next to the folder, which is not modified, then timestamps the zip. Keep this zip untouched: any change voids the proof. It is the dated creation folder (sources, versions, prompts, decision log) that shows the author's process, not only the final file.
- **Check a file...**: checks the marks and the `.tsr` token if present. A file modified after timestamping shows "The file no longer matches the token".

Services: `http://timestamp.digicert.com` by default, `https://freetsa.org/tsr` as a fallback. They can be changed in `app/reglages.json` (`tsa` key).

To check a token without the kit, use OpenSSL (shipped with Git for Windows) and the root certificate of the service that signed it. The `.horodatage.txt` file gives the exact commands for that service.

- **DigiCert**: the root, DigiCert Trusted Root G4, is already in Windows. Export it, then check:

  ```powershell
  Get-ChildItem Cert:\LocalMachine\Root | Where-Object Subject -like 'CN=DigiCert Trusted Root G4,*' | ForEach-Object { '-----BEGIN CERTIFICATE-----'; [Convert]::ToBase64String($_.RawData,'InsertLineBreaks'); '-----END CERTIFICATE-----' } | Set-Content DigiCertTrustedRootG4.pem -Encoding ascii
  openssl ts -verify -data "name_marked.ext" -in "name_marked.ext.tsr" -CAfile DigiCertTrustedRootG4.pem
  ```

  On a Mac, the same root is in macOS:

  ```
  security find-certificate -c "DigiCert Trusted Root G4" -p /System/Library/Keychains/SystemRootCertificates.keychain > DigiCertTrustedRootG4.pem
  openssl ts -reply -in "name_marked.ext.tsr" -token_out | openssl pkcs7 -inform DER -print_certs -out chaine.pem
  openssl ts -verify -data "name_marked.ext" -in "name_marked.ext.tsr" -CAfile DigiCertTrustedRootG4.pem -untrusted chaine.pem
  ```

- **FreeTSA**: download `https://freetsa.org/files/cacert.pem` and `https://freetsa.org/files/tsa.crt`, then:

  ```
  openssl ts -verify -data "name_marked.ext" -in "name_marked.ext.tsr" -CAfile cacert.pem -untrusted tsa.crt
  ```

### Legal value (to be taken with caution)

- A simple timestamp (DigiCert, FreeTSA) is admissible as evidence (eIDAS regulation, article 41), but its weight is assessed by the judge.
- A qualified timestamp (qualified eIDAS trust service provider, ANSSI list in France) is stronger. It is paid and not included.
- A timestamp proves that a file existed at a date, **not** who its author is, nor that it is original.
- Alternative in France: the e-Soleau envelope (INPI) to deposit a creation folder.

## The window

The options are in four sections that open and close with a click on their title: **Marking**, **C2PA signature**, **Privacy, data mining and license**, **Timestamp**. A closed section shows its current choices in its title, and the kit remembers which ones are open. If the screen is too small, opening a section closes the others.

## Privacy and rights (v5)

### Remove AI workflow, prompts and settings

Generation tools write their settings inside the files: ComfyUI workflow and prompt, Forge / A1111 parameters, WanGP settings, seeds, LoRA lists... With this box ticked, they are removed **from the marked copy**. The original keeps them.

- **Kept**: EXIF (camera, date, orientation...), IPTC, XMP, author, title, color profile, transparency, ordinary comments.
- **Removed**: fields named by a generation tool (`prompt`, `workflow`, `parameters`...) and any field whose content looks like generation settings, even in EXIF or in a video comment.
- **Formats**: PNG, JPG, WEBP, MP4, MOV, M4A, MP3, FLAC, WAV. Other formats (WEBM, MKV, OGG, AIFF, AAC...) cannot be marked: the kit says so and creates no copy.
- The final check searches the marked file again. Box not ticked: production data is kept, and the table shows it with a warning sign.
- The kit does not change the file **name**. If it contains a prompt or a seed, the log says so: rename the original first.
- The "Tool / model used" field is still declared in the C2PA signature, and the IPTC fields about AI are kept.

### Data mining (TDM)

*Not specified* writes nothing. *Allowed* or *Prohibited* covers text and data mining, AI training and generative AI training. It is written in XMP (`plus:DataMining`, PLUS / IPTC standard) and in the signed C2PA manifest (`cawg.training-mining`).

*Prohibited* expresses a reservation of rights (in the EU: directive 2019/790, article 4). It is a statement, not a technical lock: it only works with tools that read and respect it.

### Creative Commons license

CC BY, BY-SA, BY-NC, BY-NC-SA, BY-ND, BY-NC-ND (4.0) or CC0 1.0, written in XMP (`cc:license`, `xmpRights:WebStatement`, `UsageTerms`) and in the signed C2PA manifest (`cawg.metadata`).

- The window explains each license: what others may do, under which condition, and what is not allowed. **Read the license** opens the official summary (Internet required).
- A CC license is **irrevocable** for people who already received the file. Use it only on content you have the rights to.
- A CC license already allows copying under its conditions: combining it with *Prohibited* data mining is debatable, and the kit warns about it.
- Content generated entirely by AI may not be protected by copyright, depending on the country. A CC license then has little or no effect.

In FLAC files, the AI declaration, TDM and license are only in the C2PA manifest.

## Security

- Private keys are stored **unencrypted** in the `certificats` folder. Anyone who copies them can sign in your name: do not lend the USB stick and never share this folder. To share, use only **Export my authority**.
- `certificats/`, `python/`, `outils/` and your settings (`app/reglages.json`) are excluded from git.
- Without a timestamp, a signature is no longer recognized once the certificate expires (5 years for the home certificate).

## Good to know

- **Mark after the final export.** Any re-encoding (Premiere, DaVinci, ComfyUI, ffmpeg, social networks) erases the metadata and the signature. Only the image watermark survives.
- The check only detects these three marks. Proprietary watermarks (such as Google's SynthID) cannot be read offline: "no mark" does not prove that a file is not AI-generated.
- The first file can take 10 to 30 seconds (loading the watermark model).
- If the PC blocks PowerShell (company PC), the kit cannot open: ask your IT department.
- If Windows shows "Windows protected your PC": More info > Run anyway.

## Folder contents

```
MARQUAGE.bat                    opens the check / marking window
1_PREPARER_LA_CLE.bat           full setup
1b_PREPARER_VERSION_LEGERE.bat  setup without watermark
app/                            kit scripts (window, engine, certificates, timestamping, cleaning, rights, languages)
certificats/                    certificates, private keys, trust lists (PROTECT)
python/  outils/                created by the Windows setup
PREPARER_MAC.command            setup on a Mac
MARQUAGE_MAC.app / .command     opens the window on a Mac (the app is created by the setup)
python_mac/  outils_mac/        created by the Mac setup
```

## License

Copyright (C) 2026 Drouillpy

This program is free software: you can redistribute it and/or modify it under the terms of the **GNU General Public License version 3** ([LICENSE](LICENSE)). It is distributed WITHOUT ANY WARRANTY.

The tools downloaded by the setup (Python, Pillow, cryptography, PyTorch, TrustMark, ExifTool, c2patool) keep their own licenses.
