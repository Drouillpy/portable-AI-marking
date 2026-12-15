# Portable AI marking kit (Windows 10 / 11)

A portable kit that **checks, then marks** images, videos and sounds made with AI, without installing anything on the PC. Everything stays in the kit's folder (a USB stick works).

The window is in **English by default**. The **Français** button switches it to French, and the choice is remembered. French documentation: [LISEZMOI.txt](LISEZMOI.txt).

## What the kit does

Each dropped file goes through three steps:

1. **Check**: the kit looks for existing marks:
   - TrustMark invisible watermark (images),
   - IPTC `DigitalSourceType` metadata,
   - C2PA signature (Content Credentials), including those added by Adobe, Google, a camera…
2. **Decision**:
   - no mark found: full marking on a copy named `name_marked.ext`;
   - already marked: **refused**. The file is neither modified nor copied. An existing mark can be neither replaced nor removed, even if it is altered.
3. **Final check**: the marked copy is read back and each mark is checked.

The result is shown in a coloured table:

| Colour | Meaning |
|---|---|
| green | marked and checked |
| orange | already marked, refused |
| yellow | incomplete marking |
| red | error |

Double-click a row for details (signer, declared tool, source type). The **Check only** mode reads the marks without writing anything.

### The three marks

| Mark | Files | Tool |
|---|---|---|
| TrustMark invisible watermark, survives compression | PNG, JPG, WEBP (full version only) | [TrustMark](https://github.com/adobe/trustmark) |
| IPTC `DigitalSourceType` (AI-generated or hybrid) and author | most formats (not WAV) | [ExifTool](https://exiftool.org) |
| C2PA signature | all supported formats | [c2patool](https://github.com/contentauth/c2pa-rs) |

## Installation

1. Download or clone this repository onto a USB stick or into a folder.
2. On a PC with Internet, run once:
   - `1_PREPARER_LA_CLE.bat`: full version, with watermark (about 1.2 GB);
   - or `1b_PREPARER_VERSION_LEGERE.bat`: without TrustMark watermark (about 100 MB).

   The script downloads into the kit's folder: the official portable Python, the libraries, ExifTool, c2patool and the official C2PA trust list. Nothing is installed on Windows.
3. Run `MARQUAGE.bat`, then drop your files in the blue area (or onto the `.bat` icon).

After setup, the kit works offline.

## C2PA signature: who signs?

The **Manage signature...** button offers:

- **Create / renew my home authority**: creates your own certificate authority and signing certificate. Your files show "signer recognized by this kit".
- **Load a certificate** (`.p12`, `.pfx`, or `.pem` + key): for example a certificate from an authority of the official C2PA list. A test signature is made before it is enabled.
- **Sign without my name**: anonymous certificate (the c2patool trial certificate). The signature proves the file was not modified, but not who signed it.
- **Import / export an authority**: to recognize another person's signatures, they export their authority (public file) and you import it.
- **Update the official C2PA list** and **View recognized authorities**.

**What "recognized" means**: a home authority is recognized only by kits that imported it. contentcredentials.org/verify and social networks will still show an unknown signer. Only an authority from the official C2PA trust list is recognized everywhere, and it issues certificates only to software that passed the C2PA conformance program.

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
app/                            kit scripts (window, engine, certificates, languages)
certificats/                    certificates, private keys, trust lists (PROTECT)
python/  outils/                created by the setup
```

## License

Copyright (C) 2026 Drouillpy

This program is free software: you can redistribute it and/or modify it under the terms of the **GNU General Public License version 3** ([LICENSE](LICENSE)). It is distributed WITHOUT ANY WARRANTY.

The tools downloaded by the setup (Python, Pillow, cryptography, PyTorch, TrustMark, ExifTool, c2patool) keep their own licenses.
