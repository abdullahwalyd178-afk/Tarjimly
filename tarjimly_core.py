"""
Tarjimly | ترجملي — core logic (no GUI here, so it can be tested headless)

Pipeline:  screenshot region -> local OCR (Tesseract) -> clean text -> online translation.
Text that is already selected (copied) skips the OCR step.
"""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import sys
import time
import urllib.request

APP_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
TESSDATA_DIR = os.path.join(APP_DIR, "tessdata")
TESSDATA_URL = "https://github.com/tesseract-ocr/tessdata_fast/raw/main/{code}.traineddata"

# --------------------------------------------------------------------------
# Languages.  code (Google Translate) -> (label, Tesseract code)
# --------------------------------------------------------------------------
LANGS: dict[str, tuple[str, str]] = {
    "en": ("English", "eng"),
    "zh-CN": ("中文 Chinese", "chi_sim"),
    "ja": ("日本語 Japanese", "jpn"),
    "ko": ("한국어 Korean", "kor"),
    "fr": ("Français French", "fra"),
    "es": ("Español Spanish", "spa"),
    "de": ("Deutsch German", "deu"),
    "ru": ("Русский Russian", "rus"),
    "tr": ("Türkçe Turkish", "tur"),
    "it": ("Italiano Italian", "ita"),
    "pt": ("Português Portuguese", "por"),
    "ar": ("العربية Arabic", "ara"),
}
TARGETS = {"ar": "العربية", "en": "English"}
TARGET_CHOICES = {"auto": "تلقائي", **TARGETS}
MAX_SOURCE_LANGS = 4

DEFAULT_CONFIG = {
    # The 4 languages the OCR can read (English + 3 others). Change freely,
    # use the codes from LANGS above, e.g. ["en", "fr", "es", "de"].
    "source_languages": ["en", "ar", "zh-CN", "ja"],
    "default_target": "auto",           # auto | ar | en
    "hotkey_region": "<ctrl>+<alt>+t",  # drag a rectangle on the screen
    "hotkey_selection": "<ctrl>+<alt>+s",  # translate the currently selected text
    "always_on_top": True,
    "join_lines": True,                 # merge OCR line breaks inside paragraphs
    "ollama_fallback": True,             # use local Ollama only if Google fails
    "ollama_url": "http://127.0.0.1:11434",
    "ollama_model": "",                  # empty = use the first installed model
}


# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------
def normalize_config(user_cfg: dict) -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if isinstance(user_cfg, dict):
        cfg.update(user_cfg)

    raw_langs = cfg.get("source_languages", [])
    # A hand-edited or partially written config must not prevent startup.
    if not isinstance(raw_langs, (list, tuple)):
        raw_langs = []
    langs = [c for c in raw_langs if isinstance(c, str) and c in LANGS]
    seen: list[str] = []
    for c in langs:
        if c not in seen:
            seen.append(c)
    cfg["source_languages"] = seen[:MAX_SOURCE_LANGS] or list(DEFAULT_CONFIG["source_languages"])
    if cfg.get("default_target") not in TARGET_CHOICES:
        cfg["default_target"] = "auto"
    for key in ("always_on_top", "join_lines"):
        cfg[key] = bool(cfg.get(key, DEFAULT_CONFIG[key]))
    for key in ("hotkey_region", "hotkey_selection"):
        if not isinstance(cfg.get(key), str) or not cfg[key].strip():
            cfg[key] = DEFAULT_CONFIG[key]
    cfg["ollama_fallback"] = bool(cfg.get("ollama_fallback", True))
    if not isinstance(cfg.get("ollama_url"), str) or not cfg["ollama_url"].strip():
        cfg["ollama_url"] = DEFAULT_CONFIG["ollama_url"]
    cfg["ollama_url"] = cfg["ollama_url"].rstrip("/")
    if not isinstance(cfg.get("ollama_model"), str):
        cfg["ollama_model"] = ""
    cfg["ollama_model"] = cfg["ollama_model"].strip()
    return cfg


def load_config() -> dict:
    user_cfg = {}
    try:
        if os.path.exists(CONFIG_PATH):
            with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
                user_cfg = json.load(fh)
    except Exception as exc:  # noqa: BLE001 - a broken config must never kill the app
        print(f"[config] could not read config.json ({exc}); using defaults")
    return normalize_config(user_cfg)


def save_config(cfg: dict) -> None:
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, indent=2, ensure_ascii=False)
    except Exception as exc:  # noqa: BLE001 - deliberate: surface/skip, never crash the app
        print(f"[config] could not save config.json ({exc})")


# --------------------------------------------------------------------------
# Tesseract + language data
# --------------------------------------------------------------------------
def find_tesseract() -> str | None:
    env_path = os.environ.get("TESSERACT_CMD")
    if env_path and os.path.isfile(env_path):
        return env_path
    path = shutil.which("tesseract")
    if path:
        return path
    if platform.system() == "Windows":
        candidates = [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
        ]
        for c in candidates:
            if os.path.exists(c):
                return c
    return None


def tess_codes(source_languages: list[str]) -> list[str]:
    return [LANGS[c][1] for c in source_languages if c in LANGS]


def missing_tessdata(codes: list[str]) -> list[str]:
    return [c for c in codes if not os.path.exists(os.path.join(TESSDATA_DIR, f"{c}.traineddata"))]


def download_tessdata(codes: list[str], progress=None) -> list[str]:
    """Download missing Tesseract language files. Returns the codes that failed."""
    os.makedirs(TESSDATA_DIR, exist_ok=True)
    failed = []
    for code in missing_tessdata(codes):
        url = TESSDATA_URL.format(code=code)
        dest = os.path.join(TESSDATA_DIR, f"{code}.traineddata")
        tmp = dest + ".part"
        try:
            if progress:
                progress(f"تحميل ملف اللغة {code} ...")
            req = urllib.request.Request(url, headers={"User-Agent": "Tarjimly/1.0"})
            with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as out:
                shutil.copyfileobj(resp, out)
            if os.path.getsize(tmp) < 100_000:  # an error page, not a model
                raise RuntimeError("downloaded file is too small")
            os.replace(tmp, dest)
        except Exception as exc:  # noqa: BLE001 - deliberate: surface/skip, never crash the app
            failed.append(code)
            print(f"[tessdata] failed to download {code}: {exc}")
            if os.path.exists(tmp):
                os.remove(tmp)
    return failed


# --------------------------------------------------------------------------
# Image preprocessing + OCR
# --------------------------------------------------------------------------
def preprocess(img):
    """Grayscale, upscale small crops, fix dark-mode (light text on dark)."""
    from PIL import Image, ImageOps, ImageStat

    resample = getattr(Image, "Resampling", Image).LANCZOS
    img = img.convert("L")
    w, h = img.size
    scale = 3 if (h < 120 or w < 300) else 2 if h < 400 else 1
    if scale > 1:
        img = img.resize((w * scale, h * scale), resample)
    if ImageStat.Stat(img).mean[0] < 110:  # dark background -> invert
        img = ImageOps.invert(img)
    return ImageOps.autocontrast(img)


def ocr_image(img, source_languages: list[str]) -> str:
    import pytesseract

    exe = find_tesseract()
    if not exe:
        raise RuntimeError("Tesseract غير مثبت")
    pytesseract.pytesseract.tesseract_cmd = exe
    codes = tess_codes(source_languages)
    lang = "+".join(codes)
    # Use the app-local tessdata only when every needed file is there;
    # otherwise fall back to Tesseract's own installed language data
    # instead of pointing it at an incomplete folder.
    tessdata_arg = ""
    if codes and not missing_tessdata(codes):
        tessdata_arg = f' --tessdata-dir "{TESSDATA_DIR}"'
    prepared = preprocess(img)
    text = pytesseract.image_to_string(
        prepared, lang=lang, config=f"--psm 6{tessdata_arg}").strip()
    if not text:  # scattered words: try sparse-text mode
        text = pytesseract.image_to_string(
            prepared, lang=lang, config=f"--psm 11{tessdata_arg}").strip()
    return text


# --------------------------------------------------------------------------
# Text cleanup
# --------------------------------------------------------------------------
_CJK = r"\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af"
_CJK_SPACE = re.compile(rf"(?<=[{_CJK}]) +(?=[{_CJK}])")
_SENT_END = tuple(".!?:;。！？：；؟…")


def _is_cjk(ch: str) -> bool:
    return bool(re.match(rf"[{_CJK}]", ch))


def join_lines(text: str) -> str:
    """OCR breaks lines where the *screen* wrapped, not where sentences end.
    Merge those breaks so the translator sees whole sentences."""
    out: list[str] = []
    buf = ""
    for raw in text.replace("\r", "").split("\n"):
        line = raw.strip()
        if not line:
            if buf:
                out.append(buf)
                buf = ""
            continue
        if not buf:
            buf = line
        elif buf.endswith(_SENT_END):
            out.append(buf)
            buf = line
        elif buf.endswith("-") and line[:1].islower():  # hyphenated word
            buf = buf[:-1] + line
        elif _is_cjk(buf[-1]) or _is_cjk(line[0]):
            buf += line
        else:
            buf += " " + line
    if buf:
        out.append(buf)
    return "\n".join(out)


def clean_text(text: str, join: bool = True) -> str:
    text = _CJK_SPACE.sub("", text)  # Tesseract puts spaces between CJK characters
    text = text.replace("\u200b", "").strip()
    return join_lines(text) if join else text


# --------------------------------------------------------------------------
# Translation (online)
# --------------------------------------------------------------------------
_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_SENTENCE_END_RE = re.compile(r"(?<=[.!?؟\n])\s+")


def detect_language(text: str) -> str:
    """Return 'ar' if the text is mainly Arabic, otherwise 'en'."""
    return "ar" if len(_ARABIC_RE.findall(text)) > len(_LATIN_RE.findall(text)) else "en"


def resolve_target(text: str, target: str) -> str:
    """Resolve the 'auto' target: Arabic text -> English, anything else -> Arabic."""
    if target in TARGETS:
        return target
    if target == "auto":
        return "en" if detect_language(text) == "ar" else "ar"
    raise ValueError(f"unsupported target language: {target}")


def split_chunks(text: str, limit: int = 4500) -> list[str]:
    """Split text into chunks of at most ``limit`` characters.

    Prefers line, then sentence boundaries; a single over-long sentence
    is hard-split so no chunk ever exceeds the limit.
    """
    if limit <= 0:
        raise ValueError("chunk limit must be positive")
    chunks: list[str] = []
    cur = ""

    def flush():
        nonlocal cur
        if cur:
            chunks.append(cur)
            cur = ""

    for line in text.split("\n"):
        pieces = [line] if len(line) <= limit else [
            piece for sentence in _SENTENCE_END_RE.split(line)
            for piece in ([sentence] if len(sentence) <= limit else
                          [sentence[i:i + limit]
                           for i in range(0, len(sentence), limit)])
        ]
        for piece in pieces:
            if not piece:
                continue
            if cur and len(cur) + len(piece) + 1 > limit:
                flush()
            cur = f"{cur}\n{piece}" if cur else piece
    flush()
    return chunks


def _is_rate_limit_error(exc: Exception) -> bool:
    name = type(exc).__name__.lower()
    message = str(exc).lower()
    return "toomanyrequests" in name or "too many requests" in message or "429" in message or "rate limit" in message


def translate_with_ollama(text: str, target: str, base_url: str = "http://127.0.0.1:11434",
                          model: str = "", timeout: float = 60.0) -> str:
    """Translate locally with Ollama. If model is empty, use the first installed model."""
    base_url = base_url.rstrip("/")
    if not model:
        req = urllib.request.Request(base_url + "/api/tags", headers={"User-Agent": "Tarjimly/2.0"})
        with urllib.request.urlopen(req, timeout=4) as response:
            models = json.loads(response.read().decode("utf-8")).get("models", [])
        if not models:
            raise RuntimeError("Ollama شغال لكن مفيش موديل متثبت. ثبّت موديل من Ollama ثم جرّب.")
        model = next((m.get("name") or m.get("model") for m in models
                      if isinstance(m, dict) and (m.get("name") or m.get("model"))), None)
    if not model:
        raise RuntimeError("تعذّر تحديد موديل Ollama.")

    language = TARGETS[target]
    prompt = (
        f"Translate the text below into {language}. "
        "Preserve meaning, names, formatting, and line breaks. "
        "Return only the translation, without explanations.\n\n"
        f"{text}"
    )
    payload = json.dumps({
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.1},
    }).encode("utf-8")
    req = urllib.request.Request(
        base_url + "/api/generate", data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "Tarjimly/2.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        result = json.loads(response.read().decode("utf-8"))
    translated = (result.get("response") or "").strip()
    if not translated:
        raise RuntimeError("Ollama رجّع ترجمة فارغة.")
    return translated


def translate_text(text: str, target: str, translator_factory=None, *,
                   ollama_fallback: bool = True,
                   ollama_url: str = "http://127.0.0.1:11434",
                   ollama_model: str = "", status_callback=None) -> str:
    """Use fast Google translation first; fall back to local Ollama if Google fails."""
    text = text.strip()
    target = resolve_target(text, target)
    if not text:
        return ""
    if translator_factory is None:
        from deep_translator import GoogleTranslator

        translator_factory = lambda: GoogleTranslator(source="auto", target=target)
    translator = translator_factory()

    parts = []
    try:
        for chunk in split_chunks(text):
            try:
                parts.append(translator.translate(chunk) or "")
            except Exception as exc:
                # A 429 is already an explicit rejection: don't immediately hammer Google again.
                if _is_rate_limit_error(exc):
                    raise
                time.sleep(0.8)
                parts.append(translator.translate(chunk) or "")
        return "\n".join(parts)
    except Exception as google_exc:
        if not ollama_fallback:
            raise
        try:
            if status_callback:
                status_callback("Google غير متاح؛ جاري استخدام Ollama المحلي ...")
            return translate_with_ollama(text, target, ollama_url, ollama_model)
        except Exception as ollama_exc:
            raise RuntimeError(
                f"Google Translate فشل ({google_exc})، وOllama الاحتياطي فشل ({ollama_exc}). "
                "تأكد أن Ollama يعمل وأن لديك موديلًا مثبتًا."
            ) from ollama_exc


def internet_ok(timeout: float = 4.0) -> bool:
    try:
        urllib.request.urlopen("https://translate.google.com", timeout=timeout)
        return True
    except Exception:  # noqa: BLE001 - deliberate: surface/skip, never crash the app
        return False


# --------------------------------------------------------------------------
# Diagnostics:  python tarjimly.py --check
# --------------------------------------------------------------------------
def run_check(cfg: dict) -> int:
    ok = True
    print("Tarjimly check")
    print("=" * 40)
    exe = find_tesseract()
    print(f"Tesseract    : {exe or 'NOT FOUND'}")
    ok &= bool(exe)
    codes = tess_codes(cfg["source_languages"])
    miss = missing_tessdata(codes)
    print(f"Languages    : {', '.join(cfg['source_languages'])}")
    print(f"Language data: {'all present' if not miss else 'missing ' + ', '.join(miss) + ' (downloaded on first run)'}")
    net = internet_ok()
    print(f"Internet     : {'OK' if net else 'cannot reach translate.google.com'}")
    ok &= net
    for mod in ("PIL", "pytesseract", "deep_translator", "pynput"):
        try:
            __import__(mod)
            print(f"{mod:<13}: OK")
        except Exception as exc:  # noqa: BLE001 - deliberate: surface/skip, never crash the app
            print(f"{mod:<13}: MISSING ({exc})")
            ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(run_check(load_config()))
