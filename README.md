# Tarjimly | ترجملي

> **ترجملي** أداة ترجمة لسطح المكتب على ويندوز: حدّد أي نص على الشاشة وترجمه فوراً بين العربية والإنجليزية (ولغات OCR إضافية). مجانية، ولا تحتاج أي مفتاح API.

A lightweight Windows desktop utility that translates text visible anywhere on your screen — a dragged screen region (local Tesseract OCR) or text you selected with the mouse.

## Features

- **Screen region** — drag a rectangle over any text (images, videos, PDFs, games); OCR runs locally with Tesseract, with preprocessing for small text and dark mode.
- **Selected text** — translate the current mouse selection; your previous clipboard contents are restored afterwards. This path needs no Tesseract.
- **Auto target** — Arabic text translates to English and anything else to Arabic, or pick العربية / English manually in the window. The original text is editable and can be re-translated.
- **OCR source languages** — up to four at once (default: English, Arabic, Chinese Simplified, Japanese). Also supported: Korean, French, Spanish, German, Russian, Turkish, Italian, Portuguese. Language data downloads on first run into `tessdata/`.
- **Ollama fallback** — Google Translate is tried first; if it fails or rate-limits, Tarjimly can fall back to a local [Ollama](https://ollama.com) model and says so in the status line.
- **Privacy** — screenshots are processed locally; only the extracted text is sent to the translator.

## Download (EXE)

Grab `Tarjimly.exe` from the [Releases](https://github.com/abdullahwalyd178-afk/Tarjimly/releases) page — no Python needed. The EXE is **unsigned**, so Windows SmartScreen may warn on first run. You still need **Tesseract OCR** installed for screen-region translation (see Requirements); selected-text translation works without it.

## Install from source

1. Download or clone this repository.
2. Double-click `Install-And-Run.bat`.

The installer checks/installs Tesseract (via `winget` when possible), creates a local `.venv`, installs the Python dependencies, and starts Tarjimly. First launch downloads the selected OCR language files into `tessdata/`.

Manual way:

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python tarjimly.py
```

## Shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl+Alt+T` | Drag a rectangle around text on the screen and translate it |
| `Ctrl+Alt+S` | Translate text currently selected in another app |
| `Esc` / right-click | Cancel region selection |

The two buttons in the app window do the same things.

## Configuration

After the first run, edit `config.json` beside the app:

- `source_languages` — up to 4 language keys from `tarjimly_core.py` (e.g. `["en", "ar", "fr", "de"]`)
- `default_target` — `auto`, `ar`, or `en`
- `hotkey_region`, `hotkey_selection` — pynput hotkey syntax
- `always_on_top`, `join_lines`
- `ollama_fallback` (default `true`), `ollama_url` (default `http://127.0.0.1:11434`), `ollama_model` (empty = first installed model)

A malformed config never prevents startup; invalid values fall back to defaults.

## Requirements

- Windows 10/11
- Tesseract OCR — https://github.com/UB-Mannheim/tesseract/wiki (or set `TESSERACT_CMD` to the full path of `tesseract.exe`). Needed for screen-region OCR (eng+ara by default); not needed for selected-text translation.
- Python 3.10+ with Tkinter — only when running from source, not for the EXE
- Internet for Google Translate and first-time language-data downloads (Ollama fallback itself is local)

## Diagnostics

```bat
Install-And-Run.bat --check
```

Checks Tesseract, language data, required packages, and internet connectivity.

## Troubleshooting

| Problem | Fix |
|---|---|
| "Tesseract غير مثبت" | Install Tesseract (link above) or run `Install-And-Run.bat`; selected-text translation still works without it. |
| Arabic text not recognised | Make sure `ara` is in `source_languages`; its data file downloads on first run into `tessdata/`. |
| "ما قدرتش أقرا نص" | Select a larger, clearer region. |
| Translation failed | Check your internet connection; or install Ollama with a model for the local fallback. |
| Hotkeys do nothing | Run as administrator, and check nothing else uses `Ctrl+Alt+T` / `Ctrl+Alt+S`. |
| "ما لقيتش نص محدد" | Select text with the mouse first, then press `Ctrl+Alt+S` again. |

Known limitation: region selection covers the primary monitor.

## Development and tests

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m pytest tests -q -k "not ocr_roundtrip"
```

The OCR round-trip test is optional and needs a working Tesseract plus English trained data. GitHub Actions runs the headless suite on Python 3.10–3.13, and a separate workflow builds the Windows EXE with PyInstaller.

## Project structure

```
Tarjimly/
├── tarjimly.py          # GUI app: window, overlay, hotkeys, clipboard
├── tarjimly_core.py     # headless core: config, OCR, translation, Ollama
├── tests/               # test_core.py + test_app.py
├── requirements.txt
├── requirements-dev.txt
├── Install-And-Run.bat  # one-click setup + launch (Windows)
├── .github/workflows/   # tests.yml + build-exe.yml
├── README.md
└── LICENSE              # MIT
```

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 Abdullah Walid.
