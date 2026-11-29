# Tarjimly — ترجملي

> **ترجملي** أداة ترجمة لسطح المكتب على ويندوز: حدّد أي نص على الشاشة وترجمه فوراً بين الإنجليزية والعربية. مجانية بالكامل، ولا تحتاج أي مفتاح API.

**Tarjimly** is a free Windows desktop screen-translation utility: select any text on your screen and translate it instantly between English and Arabic. No API key, no paid services.

---

## Features

- **Translate a screen region** — select any rectangle on screen; the text inside it is read with local Tesseract OCR and translated.
- **Translate selected text** — select text with the mouse in any app and translate it.
- **Auto language detection** — if the text is mainly Arabic it translates to English, and vice versa.
- **Offline OCR** — text recognition runs locally with Tesseract; only the translation step needs the internet.
- **Result popup** — shows the original text and the translation, with a **Copy** button.
- **Free** — translation uses Google Translate via the free `deep-translator` library (no API key). No paid service anywhere in the project.

## Shortcuts

| Shortcut | What it does |
|---|---|
| `Ctrl+Alt+T` | Drag-select a screen region and translate its text |
| `Ctrl+Alt+S` | Translate the text you selected with the mouse (simulates `Ctrl+C`, reads the clipboard) |

## Requirements

- **Windows 10/11** (the screen capture and global hotkeys are Windows-specific)
- **Python 3.10+** — https://www.python.org/downloads/ (tick **"Add python.exe to PATH"** during setup)
- **Tesseract OCR** — https://github.com/UB-Mannheim/tesseract/wiki
  - During Tesseract setup, include the **Arabic** language data, or add it later (see Troubleshooting).
- Internet connection — only for the translation step (OCR works offline).

## Installation

### Easy way (recommended)

1. Download / clone this repository.
2. Double-click **`Install-And-Run.bat`**.
3. The script will:
   - check Python is installed,
   - create a virtual environment (`.venv`) and install the Python dependencies,
   - check for Tesseract and try to install it with `winget` if it is missing,
   - download the Arabic OCR data file (`ara.traineddata`) if it is missing,
   - start Tarjimly.

### Manual way

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Make sure `tesseract` is on your PATH (or set the `TESSERACT_CMD` environment variable to the full path of `tesseract.exe`).

## Translation engine

Translation is done with **Google Translate** through the [`deep-translator`](https://github.com/nidhaloff/deep-translator) Python library — free, no API key, no account. It requires an internet connection.

Supported languages: **English ⇄ Arabic** (auto-detected — Arabic text translates to English, English text translates to Arabic).

## Troubleshooting

| Problem | Fix |
|---|---|
| **"Tesseract OCR is not installed"** | Install it from https://github.com/UB-Mannheim/tesseract/wiki, then restart Tarjimly. Or run `Install-And-Run.bat` — it tries `winget install --id UB-Mannheim.TesseractOCR -e` for you. |
| **Arabic text is not recognised / language data missing** | Copy `ara.traineddata` from https://github.com/tesseract-ocr/tessdata into the `tessdata` folder next to `tesseract.exe` (usually `C:\Program Files\Tesseract-OCR\tessdata`). |
| **"No text found"** | Select a larger region, or zoom in — OCR works best on clear, reasonably large text. |
| **Translation failed / no internet** | Check your internet connection and try again. Translation needs the internet; OCR does not. |
| **Hotkeys do nothing** | Right-click `Install-And-Run.bat` (or your terminal) and choose **Run as administrator** — Windows can block global hotkeys otherwise. Also check that no other app already uses `Ctrl+Alt+T` / `Ctrl+Alt+S`. |
| **"Could not read the clipboard"** | Select some text with the mouse first, then press `Ctrl+Alt+S` again. |

## Known limitations

- **Single monitor only** — the region selector overlay and the screen capture cover the primary monitor. On multi-monitor setups, select text on the primary screen.
- **Arabic OCR data needs admin rights** — `Install-And-Run.bat` downloads `ara.traineddata` into `C:\Program Files\Tesseract-OCR\tessdata`, which needs administrator rights. If the download fails, right-click the `.bat` file and choose **Run as administrator**, or copy the file manually (see the Troubleshooting table above). The app keeps working without it, but Arabic text will not be recognised.
- **Long texts are split for translation** — the free translation service rejects requests of about 5000 characters or more, so long texts are split at sentence boundaries and translated in parts (each part under 4500 characters).

## Running the tests

```bat
pip install -r requirements-dev.txt
python -m pytest tests -v
```

## Project structure

```
Tarjimly/
├── main.py              # the app: hotkeys, region selector, OCR, translation, popup
├── tests/
│   └── test_tarjimly.py # unit tests (language detection, text chunking,
│                        # Ctrl+Alt+S without Tesseract, UI-thread clipboard
│                        # read, overlay double-press guard, Tesseract lookup)
├── requirements.txt     # Python dependencies
├── requirements-dev.txt # test dependencies (pytest)
├── Install-And-Run.bat  # one-click setup + launch (Windows)
├── README.md            # this file
├── LICENSE              # MIT
└── .gitignore
```

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 Abdullah Walid.
