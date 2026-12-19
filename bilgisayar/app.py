#!/usr/bin/env python3
"""
OGT (Overlay Game Translator) - bilgisayar paneli

Çalıştırınca:
  - Telefon uygulamasının bağlanacağı sunucuyu açar (ws://127.0.0.1:8765/ws)
  - Tarayıcıda kontrol panelini açar (http://127.0.0.1:8765)
  - Telefon kabloyla takılınca adb reverse'ü kendisi kurar
"""

import argparse
import asyncio
import json
import sys
import time
import webbrowser
from collections import deque

from aiohttp import WSMsgType, web

import core

WEB_DIR = core.RES_DIR / "web"


class State:
    def __init__(self, cfg):
        self.cfg = cfg
        self.translator = core.Translator(cfg)
        self.ocr = None
        self.ocr_error = None
        self.adb = {"state": "none", "serial": None, "model": None}
        self.reversed_serial = None
        self.phones = {}                 # id(ws) -> {"device", "since"}
        self.history = deque(maxlen=15)
        self.log = deque(maxlen=60)
        self.scan_lock = asyncio.Lock()
        self.fake_image = None           # test için: telefon yerine bu resim kullanılır
        self.open_browser_url = None

    def add_log(self, level, message):
        self.log.appendleft({"t": time.time(), "level": level, "message": message})
        print(f"[{level}] {message}")


# ---------------------------------------------------------------- arka plan işleri

async def load_ocr(state):
    state.add_log("info", "OCR modeli yükleniyor...")
    try:
        state.ocr = await asyncio.to_thread(core.Ocr)
        state.add_log("ok", "OCR hazır.")
    except Exception as e:
        state.ocr_error = str(e)
        state.add_log("error", f"OCR yüklenemedi: {e}")


async def watch_adb(state):
    """Telefonun kabloyla bağlanmasını izler, bağlanınca adb reverse kurar."""
    while True:
        if state.fake_image is None:
            status = await asyncio.to_thread(core.adb_status, state.cfg)
            old = state.adb["state"]
            state.adb = status
            if status["state"] == "ready" and status["serial"] != state.reversed_serial:
                ok, err = await asyncio.to_thread(core.adb_reverse, state.cfg, status["serial"])
                if ok:
                    state.reversed_serial = status["serial"]
                    state.add_log("ok", f"Telefon bulundu: {status['model']}. Uygulama artık bağlanabilir.")
                else:
                    state.add_log("error", f"Bağlantı yönlendirmesi kurulamadı: {err}")
            elif status["state"] != "ready":
                state.reversed_serial = None
                if old == "ready":
                    state.add_log("warn", "Telefonun kablo bağlantısı kesildi.")
        await asyncio.sleep(2.5)


# ---------------------------------------------------------------- tarama

async def capture(state):
    if state.fake_image is not None:
        return state.fake_image
    if state.adb["state"] != "ready":
        raise RuntimeError("Telefon kabloyla bağlı değil.")
    return await asyncio.to_thread(core.capture_from_phone, state.cfg, state.adb["serial"])


async def run_scan(state, img, origin):
    if state.ocr is None:
        raise RuntimeError(state.ocr_error or "OCR henüz hazır değil, birkaç saniye bekle.")
    result = await asyncio.to_thread(core.process, state.cfg, state.ocr, state.translator, img)
    state.history.appendleft({
        "t": time.time(), "origin": origin, "count": len(result["items"]),
        "timing_ms": result["timing_ms"], "warning": result.get("warning"),
        "items": [{"source": i["source"], "text": i["text"]} for i in result["items"][:40]],
    })
    if result.get("warning"):
        state.add_log("warn", f"Çeviri yapılamadı, orijinal metinler gönderildi: {result['warning']}")
    return result


# ---------------------------------------------------------------- telefon bağlantısı

async def phone_ws(request):
    state = request.app["state"]
    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(request)
    info = {"device": "Telefon", "since": time.time()}
    state.phones[id(ws)] = info

    async def send(data):
        await ws.send_str(json.dumps(data, ensure_ascii=False))

    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                data = json.loads(msg.data)
            except json.JSONDecodeError:
                data = {"cmd": msg.data.strip()}
            cmd = data.get("cmd")

            if cmd == "hello":
                info["device"] = str(data.get("device") or "Telefon")[:60]
                state.add_log("ok", f"Uygulama bağlandı: {info['device']}")
                await send({"type": "hello", "ocr_ready": state.ocr is not None})
            elif cmd == "ping":
                await send({"type": "pong"})
            elif cmd == "scan":
                if state.scan_lock.locked():
                    await send({"type": "error", "message": "Önceki çeviri hâlâ sürüyor."})
                    continue
                async with state.scan_lock:
                    try:
                        img = await capture(state)
                        await send({"type": "captured"})
                        result = await run_scan(state, img, "telefon")
                        await send(result)
                    except Exception as e:
                        state.add_log("error", str(e))
                        await send({"type": "error", "message": str(e)})
            else:
                await send({"type": "error", "message": f"Bilinmeyen komut: {cmd}"})
    finally:
        state.phones.pop(id(ws), None)
        state.add_log("warn", f"Uygulama ayrıldı: {info['device']}")
    return ws


# ---------------------------------------------------------------- panel API

async def index(request):
    return web.FileResponse(WEB_DIR / "index.html")


async def api_state(request):
    state = request.app["state"]
    return web.json_response({
        "adb": state.adb,
        "fake": state.fake_image is not None,
        "phones": list(state.phones.values()),
        "ocr": {"ready": state.ocr is not None, "error": state.ocr_error},
        "busy": state.scan_lock.locked(),
        "cache_count": len(state.translator.cache),
        "history": list(state.history),
        "log": list(state.log),
        "port": state.cfg["port"],
    })


async def api_config_get(request):
    return web.json_response(request.app["state"].cfg)


async def api_config_save(request):
    state = request.app["state"]
    update = await request.json()
    old_port = state.cfg["port"]
    core.merge_config(state.cfg, update)
    core.save_config(state.cfg)
    state.translator.cfg = state.cfg
    state.reversed_serial = None          # adb yolu/port değişmiş olabilir; yeniden kur
    state.add_log("ok", "Ayarlar kaydedildi.")
    note = "Port değişikliği programı yeniden başlatınca geçerli olur." if state.cfg["port"] != old_port else None
    return web.json_response({"ok": True, "note": note})


async def api_translate_test(request):
    state = request.app["state"]
    if state.cfg["translator"] == "none":
        return web.json_response({"ok": False, "message": "Çeviri kapalı. Önce bir çeviri motoru seç."})
    samples = ["Options", "Start Game", "Inventory is full."]
    try:
        out = await asyncio.to_thread(state.translator.backend, samples)
        return web.json_response({"ok": True, "pairs": [[s, out.get(s, s)] for s in samples]})
    except Exception as e:
        return web.json_response({"ok": False, "message": str(e)})


async def api_scan(request):
    state = request.app["state"]
    img = None
    if request.content_type.startswith("multipart/"):
        reader = await request.multipart()
        field = await reader.next()
        if field is not None and field.name == "image":
            img = core.decode_image(await field.read())
    if state.scan_lock.locked():
        return web.json_response({"ok": False, "message": "Başka bir çeviri sürüyor, biraz bekle."})
    async with state.scan_lock:
        try:
            origin = "resim" if img is not None else "panel"
            if img is None:
                img = await capture(state)
            result = await run_scan(state, img, origin)
            preview = await asyncio.to_thread(core.render_preview, img, result, state.cfg["font_path"])
            return web.json_response({"ok": True, "result": result, "preview": preview})
        except Exception as e:
            state.add_log("error", str(e))
            return web.json_response({"ok": False, "message": str(e)})


async def api_cache_clear(request):
    state = request.app["state"]
    state.translator.clear_cache()
    state.add_log("ok", "Çeviri önbelleği temizlendi.")
    return web.json_response({"ok": True})


# ---------------------------------------------------------------- başlatma

async def on_startup(app):
    state = app["state"]
    app["tasks"] = [asyncio.create_task(load_ocr(state)), asyncio.create_task(watch_adb(state))]
    if state.open_browser_url:
        asyncio.get_running_loop().call_later(0.8, webbrowser.open, state.open_browser_url)


@web.middleware
async def local_only(request, handler):
    """Panel ve ayarlar (API anahtarı dahil) sadece bu bilgisayardan açılabilir.
    Telefonun bağlandığı /ws adresi ise Wi-Fi üzerinden de açıktır."""
    if request.path != "/ws" and request.remote not in ("127.0.0.1", "::1"):
        raise web.HTTPForbidden(text="Panel sadece bu bilgisayardan açılabilir.")
    return await handler(request)


async def on_cleanup(app):
    for t in app["tasks"]:
        t.cancel()


def build_app(state):
    app = web.Application(client_max_size=32 * 1024 * 1024, middlewares=[local_only])
    app["state"] = state
    app.router.add_get("/", index)
    app.router.add_get("/ws", phone_ws)
    app.router.add_get("/api/state", api_state)
    app.router.add_get("/api/config", api_config_get)
    app.router.add_post("/api/config", api_config_save)
    app.router.add_post("/api/translate-test", api_translate_test)
    app.router.add_post("/api/scan", api_scan)
    app.router.add_post("/api/cache/clear", api_cache_clear)
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    return app


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

    parser = argparse.ArgumentParser(description="OGT paneli")
    parser.add_argument("--no-browser", action="store_true", help="Tarayıcıyı otomatik açma")
    parser.add_argument("--fake-image", help="Test: telefon yerine bu resmi kullan")
    parser.add_argument("--selftest", action="store_true", help="Metin okumayı dene ve çık")
    args = parser.parse_args()

    if args.selftest:
        sys.exit(selftest())

    cfg = core.load_config()
    state = State(cfg)
    if args.fake_image:
        state.fake_image = core.decode_image(open(args.fake_image, "rb").read())
        state.adb = {"state": "ready", "serial": "test", "model": "Test resmi"}

    port = cfg["port"]
    url = f"http://127.0.0.1:{port}"
    print("=" * 52)
    print("  OGT (Overlay Game Translator) çalışıyor")
    print(f"  Panel: {url}")
    print("  Kapatmak için bu pencereyi kapat ya da Ctrl+C")
    print("=" * 52)

    state.open_browser_url = None if args.no_browser else url

    # 0.0.0.0: telefon Wi-Fi üzerinden de bağlanabilsin
    try:
        web.run_app(build_app(state), host="0.0.0.0", port=port, print=None)
    except OSError:
        print(f"\n[hata] {port} portu kullanımda. Program zaten açık olabilir; paneli tarayıcıda açıyorum.")
        if not args.no_browser:
            webbrowser.open(url)
        pause_if_frozen()


def pause_if_frozen():
    """exe olarak çift tıklanınca hata mesajı okunmadan pencere kapanmasın."""
    if getattr(sys, "frozen", False):
        try:
            input("\nKapatmak için Enter'a bas...")
        except EOFError:
            pass


def selftest():
    """Paketlenmiş programın metin okuyabildiğini doğrular (derleme sırasında kullanılır)."""
    import cv2
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (900, 220), (30, 40, 60))
    draw = ImageDraw.Draw(img)
    font = None
    for path in ("arial.ttf", "C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            font = ImageFont.truetype(path, 56)
            break
        except OSError:
            continue
    draw.text((40, 70), "Options Menu", font=font or ImageFont.load_default(), fill=(255, 255, 255))
    frame = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

    cfg = json.loads(json.dumps(core.DEFAULT_CONFIG))
    cfg["translator"] = "none"
    result = core.process(cfg, core.Ocr(), core.Translator(cfg), frame)
    for it in result["items"]:
        print(f"bulundu: {it['source']!r} -> {it['text']!r}")
    ok = any("Options" in it["source"] for it in result["items"])
    print("SELFTEST", "BASARILI" if ok else "BASARISIZ")
    return 0 if ok else 1


if __name__ == "__main__":
    main()
