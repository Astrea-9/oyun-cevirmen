"""
Çekirdek işler: ekran alma, OCR, çeviri, önizleme.
Panel (app.py) bu modülü kullanır.
"""

import base64
import io
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import requests

if getattr(sys, "frozen", False):
    # .exe olarak çalışıyor: ayarlar ve platform-tools exe'nin yanında,
    # panel dosyaları paketin içinde
    BASE_DIR = Path(sys.executable).resolve().parent
    RES_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))
else:
    BASE_DIR = RES_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
CACHE_PATH = BASE_DIR / "cache.json"

DEFAULT_CONFIG = {
    "adb_path": "adb",
    "port": 8765,
    "min_score": 0.6,
    "min_chars": 2,
    "merge_lines": True,
    "dialogue_memory": 6,
    "target_language": "Türkçe",
    "translator": "none",
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "api_key": "",
        "model": ""
    },
    "deepl": {
        "api_key": "",
        "target_lang": "TR",
        "base_url": ""
    },
    "luna": {
        "url": "http://127.0.0.1:2333/api/translate"
    },
    "glossary": {
        "Options": "Ayarlar"
    },
    "font_path": "C:/Windows/Fonts/segoeui.ttf"
}

# Windows'ta komut çalıştırınca siyah pencere açılmasın
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ---------------------------------------------------------------- ayarlar

def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if CONFIG_PATH.exists():
        merge_config(cfg, json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    else:
        save_config(cfg)
    return cfg


def merge_config(cfg, update):
    for key, value in update.items():
        if key not in DEFAULT_CONFIG:
            continue
        if isinstance(value, dict) and isinstance(cfg.get(key), dict) and key != "glossary":
            cfg[key].update(value)
        else:
            cfg[key] = value
    return cfg


def save_config(cfg):
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------- adb

def adb_path(cfg):
    """Ayarlardaki adb yolunu döndürür. "adb" yazıyorsa ve programın yanında
    platform-tools klasörü varsa oradaki adb kullanılır."""
    path = cfg.get("adb_path") or "adb"
    if path == "adb":
        for name in ("adb.exe", "adb"):
            local = BASE_DIR / "platform-tools" / name
            if local.exists():
                return str(local)
    return path


def _adb(cfg, args, serial=None, timeout=15, text=True):
    cmd = [adb_path(cfg)]
    if serial:
        cmd += ["-s", serial]
    return subprocess.run(cmd + args, capture_output=True, timeout=timeout,
                          text=text, creationflags=_NO_WINDOW)


def adb_status(cfg):
    """
    Telefonun durumunu döndürür:
      {"state": "ready" | "unauthorized" | "none" | "adb_missing", "serial": ..., "model": ...}
    """
    try:
        r = _adb(cfg, ["devices", "-l"], timeout=10)
    except FileNotFoundError:
        return {"state": "adb_missing", "serial": None, "model": None}
    except subprocess.TimeoutExpired:
        return {"state": "none", "serial": None, "model": None}

    unauthorized = None
    for line in r.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        if state == "device":
            model = next((p.split(":", 1)[1] for p in parts if p.startswith("model:")), None)
            return {"state": "ready", "serial": serial,
                    "model": model.replace("_", " ") if model else serial}
        if state == "unauthorized":
            unauthorized = serial
    if unauthorized:
        return {"state": "unauthorized", "serial": unauthorized, "model": None}
    return {"state": "none", "serial": None, "model": None}


def adb_reverse(cfg, serial):
    port = cfg["port"]
    r = _adb(cfg, ["reverse", f"tcp:{port}", f"tcp:{port}"], serial=serial)
    return r.returncode == 0, r.stderr.strip()


def capture_from_phone(cfg, serial=None):
    """Telefonun o anki ekranını alır."""
    try:
        r = _adb(cfg, ["exec-out", "screencap", "-p"], serial=serial, text=False)
    except FileNotFoundError:
        raise RuntimeError("adb bulunamadı. Ayarlardan adb yolunu kontrol et.")
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError("Telefondan ekran alınamadı. Kablo takılı ve USB hata ayıklama açık mı?")
    img = decode_image(r.stdout)
    if img.max() < 10:
        raise RuntimeError("Ekran tamamen siyah geldi. Bu oyun ekran görüntüsü alınmasını engelliyor olabilir.")
    return img


def decode_image(data):
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError("Resim okunamadı.")
    return img


# ---------------------------------------------------------------- OCR

class Ocr:
    """RapidOCR sarmalayıcısı; paketin eski ve yeni sürümünü destekler."""

    def __init__(self):
        try:
            from rapidocr_onnxruntime import RapidOCR
            self.kind = "v1"
        except ImportError:
            from rapidocr import RapidOCR
            self.kind = "v2"
        self.engine = RapidOCR()
        self.lock = threading.Lock()

    def __call__(self, img):
        with self.lock:
            if self.kind == "v1":
                result, _ = self.engine(img)
                return [(np.array(b), t, float(s)) for b, t, s in (result or [])]
            out = self.engine(img)
            if out.boxes is None:
                return []
            return [(np.array(b), t, float(s)) for b, t, s in zip(out.boxes, out.txts, out.scores)]


ONLY_SYMBOLS = re.compile(r"[\d\W_]+")


def keep_text(text, score, cfg):
    text = text.strip()
    if score < cfg["min_score"] or len(text) < cfg["min_chars"]:
        return False
    return not ONLY_SYMBOLS.fullmatch(text)   # "120/450", "x3" gibi metinler atlanır


def box_to_rect(points, img_w, img_h):
    xs, ys = points[:, 0], points[:, 1]
    x0, y0 = max(int(xs.min()), 0), max(int(ys.min()), 0)
    x1, y1 = min(int(xs.max()), img_w), min(int(ys.max()), img_h)
    return x0, y0, x1 - x0, y1 - y0


def pick_colors(img, x, y, w, h):
    """Kutunun çevresindeki piksellerden arka plan rengini, ona göre yazı rengini seçer."""
    img_h, img_w = img.shape[:2]
    pad = 3
    region = img[max(y - pad, 0):min(y + h + pad, img_h), max(x - pad, 0):min(x + w + pad, img_w)]
    if region.size == 0:
        return "#000000", "#FFFFFF"
    border = np.concatenate([region[0], region[-1], region[:, 0], region[:, -1]])
    b, g, r = np.median(border, axis=0).astype(int)
    luminance = 0.299 * r + 0.587 * g + 0.114 * b
    return f"#{r:02X}{g:02X}{b:02X}", ("#000000" if luminance > 140 else "#FFFFFF")



# ---------------------------------------------------------------- satır birleştirme

TERMINAL = tuple(".!?…:;。！？")


def _same_paragraph(a, b):
    """a satırının hemen altındaki b satırı aynı cümle/paragrafın devamı mı?
    Menü listeleri (aralarında boşluk olan kısa yazılar) birleşmesin diye temkinli davranır."""
    ax, ay, aw, ah, at = a
    bx, by, bw, bh, bt = b
    if not (0.7 <= bh / max(ah, 1) <= 1.4):
        return False
    gap = by - (ay + ah)
    if gap < -0.3 * ah or gap > 0.6 * ah:
        return False
    left_aligned = abs(ax - bx) <= 0.8 * ah
    centered = abs((ax + aw / 2) - (bx + bw / 2)) <= 0.8 * ah
    if not (left_aligned or centered):
        return False
    # Önceki satır cümleyi bitirmişse ve yeni satır büyük harfle başlıyorsa yeni bir satırdır
    # (envanter listesi gibi). Cümle ortasında kopmuşsa devamıdır.
    if at.rstrip().endswith(TERMINAL) and bt[:1].isupper():
        return False
    # İki kısa yazı (ör. "Sword" / "Shield") büyük ihtimalle bir liste, cümle değil
    if len(at.split()) <= 2 and len(bt.split()) <= 2:
        return False
    return True


def merge_lines(found):
    """OCR'ın satır satır bulduğu yazıları, alt alta duran ve aynı hizadaki satırlar
    tek paragraf olacak şekilde birleştirir. found: [(x, y, w, h, text)]"""
    lines = sorted(found, key=lambda f: (f[1], f[0]))
    used = [False] * len(lines)
    merged = []
    for i, first in enumerate(lines):
        if used[i]:
            continue
        used[i] = True
        group = [first]
        last = first
        for j in range(i + 1, len(lines)):
            if used[j]:
                continue
            if lines[j][1] > last[1] + last[3] + last[3]:   # çok aşağıda, bakmaya gerek yok
                break
            if _same_paragraph(last, lines[j]):
                used[j] = True
                group.append(lines[j])
                last = lines[j]
        if len(group) == 1:
            merged.append(first + (1,))
            continue
        x0 = min(g[0] for g in group)
        y0 = min(g[1] for g in group)
        x1 = max(g[0] + g[2] for g in group)
        y1 = max(g[1] + g[3] for g in group)
        text = " ".join(g[4] for g in group)
        merged.append((x0, y0, x1 - x0, y1 - y0, text, len(group)))
    return merged


def is_dialogue(text):
    """Diyalog hafızasına girecek kadar uzun bir cümle mi? (menü yazıları girmez)"""
    return len(text.split()) >= 3

# ---------------------------------------------------------------- çeviri

class Translator:
    def __init__(self, cfg):
        self.cfg = cfg
        self.lock = threading.Lock()
        self.cache = {}
        self.memory = []          # son diyalog cümleleri (kaynak dil); çeviriye bağlam olur
        if CACHE_PATH.exists():
            try:
                self.cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                self.cache = {}

    def clear_cache(self):
        with self.lock:
            self.cache = {}
            CACHE_PATH.unlink(missing_ok=True)

    def _save_cache(self):
        CACHE_PATH.write_text(json.dumps(self.cache, ensure_ascii=False, indent=1), encoding="utf-8")

    # --- önbellek düzenleyici
    def cache_items(self):
        with self.lock:
            return [[k, v] for k, v in self.cache.items()]

    def cache_set(self, source, text):
        with self.lock:
            self.cache[source] = text
            self._save_cache()

    def cache_delete(self, source):
        with self.lock:
            self.cache.pop(source, None)
            self._save_cache()

    # --- diyalog hafızası
    def clear_memory(self):
        with self.lock:
            self.memory = []

    def remember(self, texts):
        limit = int(self.cfg.get("dialogue_memory", 0) or 0)
        if limit <= 0:
            self.memory = []
            return
        with self.lock:
            for t in texts:
                if is_dialogue(t) and t not in self.memory:
                    self.memory.append(t)
            self.memory = self.memory[-limit:]

    def history_for(self, texts):
        """Şu an çevrilecek yazılardan önceki diyalog cümleleri."""
        if int(self.cfg.get("dialogue_memory", 0) or 0) <= 0:
            return []
        with self.lock:
            return [m for m in self.memory if m not in texts]

    def translate(self, texts):
        glossary = self.cfg.get("glossary", {})
        missing = []
        for text in texts:
            if text not in glossary and text not in self.cache and text not in missing:
                missing.append(text)

        if missing and self.cfg["translator"] != "none":
            new = self.backend(missing, self.history_for(missing))
            with self.lock:
                self.cache.update(new)
                self._save_cache()
        self.remember(texts)

        return [glossary.get(t) or self.cache.get(t) or t for t in texts]

    def backend(self, texts, history=None):
        kind = self.cfg["translator"]
        history = history or []
        if kind == "openai":
            return self._openai(texts, history)
        if kind == "deepl":
            return self._deepl(texts, history)
        if kind == "luna":
            return self._luna(texts)
        return {t: t for t in texts}

    def _openai(self, texts, history=()):
        c = self.cfg["openai"]
        if not c["api_key"] or not c["model"]:
            raise RuntimeError("Yapay zekâ çevirisi için API anahtarı ve model adı girilmeli.")
        lang = self.cfg["target_language"]
        system = (
            "Sen bir video oyunu çevirmenisin. Sana bir oyun ekranından okunmuş metinlerin "
            "JSON listesi verilecek. Hepsi aynı ekranda görünüyor, bağlamı buna göre kur. "
            f"Her birini {lang} diline çevir. Menü ve buton yazılarını kısa tut. "
            "Karakter ve yer isimlerini çevirme. Sadece aynı sırada ve aynı uzunlukta "
            "bir JSON string listesi döndür, başka hiçbir şey yazma."
        )
        if history:
            system += (
                " Önceki diyalog cümleleri (sadece bağlam için, çevirme): "
                + json.dumps(list(history), ensure_ascii=False)
                + " Hitap ve ünlemleri (ör. Hey) konuşmanın gidişatına göre çevir, karakter adlarını tutarlı kullan."
            )
        try:
            resp = requests.post(
                c["base_url"].rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {c['api_key']}"},
                json={"model": c["model"], "temperature": 0, "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": json.dumps(texts, ensure_ascii=False)},
                ]},
                timeout=60,
            )
        except requests.RequestException as e:
            raise RuntimeError(f"Çeviri servisine ulaşılamadı: {e}")
        if resp.status_code == 401:
            raise RuntimeError("API anahtarı geçersiz (401).")
        if resp.status_code >= 400:
            raise RuntimeError(f"Çeviri servisi hata verdi ({resp.status_code}): {resp.text[:200]}")
        content = resp.json()["choices"][0]["message"]["content"]
        translated = parse_json_list(content)
        if len(translated) != len(texts):
            raise RuntimeError(f"Model {len(texts)} yerine {len(translated)} çeviri döndürdü.")
        return dict(zip(texts, translated))

    def _deepl(self, texts, history=()):
        c = self.cfg["deepl"]
        key = c["api_key"].strip()
        if not key:
            raise RuntimeError("DeepL için API anahtarı girilmeli.")
        # Ücretsiz plan anahtarları ":fx" ile biter ve ayrı bir adres kullanır
        base = c.get("base_url") or ("https://api-free.deepl.com" if key.endswith(":fx") else "https://api.deepl.com")
        target = (c.get("target_lang") or "TR").upper()
        # Ekrandaki tüm yazılar bağlam olarak gider: "Options" gibi kısa yazılar menü anlamıyla çevrilir.
        # DeepL bağlam metnini çevirmez ve ücretlendirmez.
        context = "Video game screen. Texts on screen: " + " | ".join(texts)
        if history:
            context = "Previous dialogue: " + " / ".join(history) + ". " + context
        out = {}
        for i in range(0, len(texts), 50):
            chunk = texts[i:i + 50]
            body = {"text": chunk, "target_lang": target, "context": context[-2000:]}
            for attempt in range(2):
                try:
                    resp = requests.post(base.rstrip("/") + "/v2/translate",
                                         headers={"Authorization": f"DeepL-Auth-Key {key}"},
                                         json=body, timeout=30)
                except requests.RequestException as e:
                    raise RuntimeError(f"DeepL'e ulaşılamadı: {e}")
                if resp.status_code in (429, 500, 502, 503, 504) and attempt == 0:
                    time.sleep(1.5)
                    continue
                break
            if resp.status_code == 403:
                raise RuntimeError("DeepL API anahtarı geçersiz (403).")
            if resp.status_code == 456:
                raise RuntimeError("DeepL karakter kotan dolmuş (456).")
            if resp.status_code >= 400:
                raise RuntimeError(f"DeepL hata verdi ({resp.status_code}): {resp.text[:200]}")
            translations = resp.json().get("translations", [])
            if len(translations) != len(chunk):
                raise RuntimeError("DeepL beklenen sayıda çeviri döndürmedi.")
            out.update({src: t.get("text", src) for src, t in zip(chunk, translations)})
        return out

    def _luna(self, texts, history=()):
        url = self.cfg["luna"]["url"]
        out = {}
        for text in texts:
            try:
                resp = requests.get(url, params={"text": text}, timeout=30)
                resp.raise_for_status()
            except requests.RequestException as e:
                raise RuntimeError(f"LunaTranslator'a ulaşılamadı. Ağ Hizmeti açık mı? ({e})")
            out[text] = resp.json().get("result", text)
        return out


def parse_json_list(content):
    start, end = content.find("["), content.rfind("]")
    if start == -1 or end == -1:
        raise RuntimeError("Modelin cevabında JSON listesi bulunamadı: " + content[:200])
    return [str(x) for x in json.loads(content[start:end + 1])]


# ---------------------------------------------------------------- tarama

def process(cfg, ocr, translator, img):
    """Bir ekran görüntüsünde metinleri bulur ve çevirir."""
    img_h, img_w = img.shape[:2]
    t0 = time.time()

    found = []
    for points, text, score in ocr(img):
        if keep_text(text, score, cfg):
            x, y, w, h = box_to_rect(points, img_w, img_h)
            if w > 0 and h > 0:
                found.append((x, y, w, h, text.strip()))
    if cfg.get("merge_lines", True):
        found = merge_lines(found)
    else:
        found = [f + (1,) for f in found]
    t_ocr = time.time()

    warning = None
    texts = [f[4] for f in found]
    try:
        translations = translator.translate(texts) if found else []
    except Exception as e:
        warning = str(e)
        glossary = cfg.get("glossary", {})
        translations = [glossary.get(t, t) for t in texts]
    t_translate = time.time()

    items = []
    for (x, y, w, h, source, nlines), text in zip(found, translations):
        bg, fg = pick_colors(img, x, y, w, h)
        items.append({"x": x, "y": y, "w": w, "h": h, "lines": nlines,
                      "source": source, "text": text, "bg": bg, "fg": fg})

    result = {
        "type": "result", "width": img_w, "height": img_h, "items": items,
        "timing_ms": {"ocr": round((t_ocr - t0) * 1000),
                      "translate": round((t_translate - t_ocr) * 1000)},
    }
    if warning:
        result["warning"] = warning
    return result


def render_preview(img, result, font_path):
    """Çevirileri ekran görüntüsünün üstüne çizer; PNG verisi (base64) döndürür."""
    from PIL import Image, ImageDraw, ImageFont

    canvas = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(canvas)
    font_cache = {}

    def font(size):
        if size not in font_cache:
            f = None
            for path in (font_path, "C:/Windows/Fonts/arial.ttf",
                         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
                try:
                    f = ImageFont.truetype(path, size)
                    break
                except OSError:
                    continue
            font_cache[size] = f or ImageFont.load_default()
        return font_cache[size]

    def wrap(text, size, width):
        words, lines, cur = text.split(), [], ""
        for word in words:
            trial = (cur + " " + word).strip()
            if cur and draw.textlength(trial, font=font(size)) > width:
                lines.append(cur)
                cur = word
            else:
                cur = trial
        return lines + ([cur] if cur else [])

    for it in result["items"]:
        x, y, w, h = it["x"], it["y"], it["w"], it["h"]
        text = it["text"]
        # Tek satırlık kutular tek satır kalır; birleştirilmiş paragraflar sarılır
        size = max(int(h * 0.8), 10)
        lines = [text]
        if it.get("lines", 1) > 1:
            size = max(int(h / it["lines"] * 0.8), 10)
            while True:
                lines = wrap(text, size, w)
                if size <= 10 or len(lines) * size * 1.2 <= h:
                    break
                size -= 1
        else:
            while size > 10 and draw.textlength(text, font=font(size)) > w:
                size -= 1
        widest = max(draw.textlength(l, font=font(size)) for l in lines)
        bx0 = min(x, x + w / 2 - widest / 2 - 4)
        bx1 = max(x + w, x + w / 2 + widest / 2 + 4)
        draw.rounded_rectangle([bx0, y, bx1, y + h], radius=max(min(h, 60) // 6, 2), fill=it["bg"])
        if len(lines) == 1:
            draw.text((x + w / 2, y + h / 2), lines[0], font=font(size), fill=it["fg"], anchor="mm")
        else:
            block = len(lines) * size * 1.2
            top = y + (h - block) / 2
            for n, line in enumerate(lines):
                draw.text((x + w / 2, top + (n + 0.5) * size * 1.2), line, font=font(size), fill=it["fg"], anchor="mm")

    # Panelde hızlı gösterilsin diye küçült
    canvas.thumbnail((1600, 1600))
    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()
