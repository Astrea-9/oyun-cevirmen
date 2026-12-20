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

import cv2
import numpy as np
from aiohttp import WSMsgType, web

import core
import stream as screen_stream

WEB_DIR = core.RES_DIR / "web"


class State:
    def __init__(self, cfg):
        self.cfg = cfg
        self.translator = core.Translator(cfg)
        self.ocr = None
        self.ocr_error = None
        self.adb = {"state": "none", "serial": None, "model": None}
        self.reversed_serial = None
        self.phones = {}                 # id(ws) -> PhoneSession
        self.stream = None               # canlı mod için ortak video akışı
        self.stream_lock = asyncio.Lock()
        self.fake_stream_port = None     # test: adb yerine bu porttan ham H.264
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
        if state.fake_image is None and state.fake_stream_port is None:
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

async def capture(state, since=None):
    """Ekran görüntüsü. Video akışı açıksa ondan (telefonu yormaz), değilse adb ile."""
    if state.stream is not None and state.stream.running:
        frame = await asyncio.to_thread(state.stream.wait_frame_after, since or time.time(), 0.8)
        if frame is not None:
            return frame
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


# ---------------------------------------------------------------- canlı mod

def small_gray(img):
    """Değişiklik karşılaştırması için küçük gri kopya."""
    if img is None:
        return None
    h, w = img.shape[:2]
    small = cv2.resize(img, (160, max(1, int(160 * h / w))), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)


def screen_changed(ref, cur):
    """Ekranın kayda değer bir kısmı değişti mi? Bizim çeviri katmanı her iki karede de
    aynı olduğu için değişiklik oyundan gelir. Katman yarı saydam olduğundan, altındaki
    yazı değişince de fark yakalanır."""
    if ref is None or cur is None or ref.shape != cur.shape:
        return True
    diff = cv2.absdiff(ref, cur)
    return np.count_nonzero(diff > 22) / diff.size > 0.004


async def ensure_stream(state):
    async with state.stream_lock:
        if state.stream is not None and state.stream.running:
            return state.stream
        if state.adb["state"] != "ready":
            raise RuntimeError("Telefon kabloyla bağlı değil.")
        st = screen_stream.ScreenStream(state.cfg, state.adb["serial"], fake_port=state.fake_stream_port)
        state.add_log("info", "Canlı mod için telefondan video akışı başlatılıyor...")
        await asyncio.to_thread(st.start)
        state.stream = st
        state.add_log("ok", "Video akışı başladı.")
        return st


async def stop_stream_if_unused(state):
    if any(p.live for p in state.phones.values()):
        return
    async with state.stream_lock:
        if state.stream is not None:
            state.stream.stop()
            state.stream = None
            state.add_log("info", "Video akışı durduruldu.")


class PhoneSession:
    def __init__(self, ws):
        self.ws = ws
        self.device = "Telefon"
        self.since = time.time()
        self.live = False
        self.interval = 2.5
        self.live_task = None
        self.hidden = asyncio.Event()
        self.drawn = asyncio.Event()

    async def send(self, data):
        if not self.ws.closed:
            await self.ws.send_str(json.dumps(data, ensure_ascii=False))

    def info(self):
        return {"device": self.device, "since": self.since, "live": self.live}


async def live_loop(state, sess):
    try:
        stream = await ensure_stream(state)
    except Exception as e:
        sess.live = False
        state.add_log("error", f"Canlı mod başlatılamadı: {e}")
        await sess.send({"type": "live_state", "on": False, "message": f"Canlı mod başlatılamadı: {e}"})
        return

    await sess.send({"type": "live_state", "on": True})
    state.add_log("ok", f"Canlı çeviri açıldı: {sess.device}")
    reference = None
    last_scan = 0.0
    restarts = 0

    try:
        while sess.live:
            await asyncio.sleep(0.3)
            if not stream.running:
                if restarts >= 2:
                    raise RuntimeError(stream.error or "Video akışı kesildi.")
                restarts += 1
                stream = await ensure_stream(state)
                reference = None
            if state.ocr is None or state.scan_lock.locked():
                continue
            if time.time() - last_scan < sess.interval:
                continue
            if reference is not None:
                current = await asyncio.to_thread(lambda: small_gray(stream.latest()))
                if not screen_changed(reference, current):
                    continue

            async with state.scan_lock:
                # 1) Çevirileri bir an gizlet ki kendi yazımızı okumayalım
                sess.hidden.clear()
                await sess.send({"type": "hide"})
                try:
                    await asyncio.wait_for(sess.hidden.wait(), 1.5)
                except asyncio.TimeoutError:
                    continue
                frame = await asyncio.to_thread(stream.wait_frame_after, time.time() + 0.06, 0.8)
                await sess.send({"type": "captured"})
                last_scan = time.time()
                if frame is None:
                    continue
                # 2) Oku, çevir, gönder
                result = await run_scan(state, frame, "canlı")
                result["live"] = True
                sess.drawn.clear()
                await sess.send(result)

            # 3) Telefon yeni çevirileri çizince ekranın son halini referans al
            try:
                await asyncio.wait_for(sess.drawn.wait(), 2)
            except asyncio.TimeoutError:
                pass
            ref_frame = await asyncio.to_thread(stream.wait_frame_after, time.time() + 0.12, 0.8)
            reference = small_gray(ref_frame)
    except asyncio.CancelledError:
        raise
    except Exception as e:
        state.add_log("error", f"Canlı çeviri durdu: {e}")
        sess.live = False
        await sess.send({"type": "live_state", "on": False, "message": f"Canlı çeviri durdu: {e}"})
    finally:
        if sess.live is False or sess.ws.closed:
            await stop_stream_if_unused(state)


async def set_live(state, sess, on, interval):
    sess.interval = min(max(float(interval or 2.5), 1.0), 10.0)
    if on and not sess.live:
        sess.live = True
        sess.live_task = asyncio.create_task(live_loop(state, sess))
    elif not on and sess.live:
        sess.live = False
        if sess.live_task:
            sess.live_task.cancel()
        await sess.send({"type": "live_state", "on": False})
        state.add_log("info", f"Canlı çeviri kapatıldı: {sess.device}")
        await stop_stream_if_unused(state)


# ---------------------------------------------------------------- telefon bağlantısı

async def phone_ws(request):
    state = request.app["state"]
    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(request)
    sess = PhoneSession(ws)
    state.phones[id(ws)] = sess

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
                sess.device = str(data.get("device") or "Telefon")[:60]
                state.add_log("ok", f"Uygulama bağlandı: {sess.device}")
                await sess.send({"type": "hello", "ocr_ready": state.ocr is not None})
            elif cmd == "ping":
                await sess.send({"type": "pong"})
            elif cmd == "hidden":
                sess.hidden.set()
            elif cmd == "drawn":
                sess.drawn.set()
            elif cmd == "live":
                await set_live(state, sess, bool(data.get("on")), data.get("interval"))
            elif cmd == "scan":
                received = time.time()
                if state.scan_lock.locked():
                    await sess.send({"type": "error", "message": "Önceki çeviri hâlâ sürüyor."})
                    continue
                async with state.scan_lock:
                    try:
                        img = await capture(state, since=received)
                        await sess.send({"type": "captured"})
                        result = await run_scan(state, img, "telefon")
                        await sess.send(result)
                    except Exception as e:
                        state.add_log("error", str(e))
                        await sess.send({"type": "error", "message": str(e)})
            else:
                await sess.send({"type": "error", "message": f"Bilinmeyen komut: {cmd}"})
    finally:
        sess.live = False
        if sess.live_task:
            sess.live_task.cancel()
        state.phones.pop(id(ws), None)
        state.add_log("warn", f"Uygulama ayrıldı: {sess.device}")
        await stop_stream_if_unused(state)
    return ws


# ---------------------------------------------------------------- panel API

async def index(request):
    return web.FileResponse(WEB_DIR / "index.html")


async def api_state(request):
    state = request.app["state"]
    return web.json_response({
        "adb": state.adb,
        "fake": state.fake_image is not None,
        "phones": [p.info() for p in state.phones.values()],
        "stream": {"running": state.stream is not None and state.stream.running},
        "ocr": {"ready": state.ocr is not None, "error": state.ocr_error},
        "busy": state.scan_lock.locked(),
        "cache_count": len(state.translator.cache),
        "memory": list(state.translator.memory),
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


async def api_cache_list(request):
    state = request.app["state"]
    return web.json_response({"items": state.translator.cache_items()})


async def api_cache_set(request):
    state = request.app["state"]
    data = await request.json()
    source, text = str(data.get("source", "")), str(data.get("text", "")).strip()
    if not source or not text:
        return web.json_response({"ok": False, "message": "Yazı ve çevirisi boş olamaz."})
    state.translator.cache_set(source, text)
    return web.json_response({"ok": True})


async def api_cache_delete(request):
    state = request.app["state"]
    data = await request.json()
    state.translator.cache_delete(str(data.get("source", "")))
    return web.json_response({"ok": True})


async def api_cache_to_glossary(request):
    """Düzeltilen çeviriyi sözlüğe taşır: artık her zaman bu şekilde çevrilir."""
    state = request.app["state"]
    data = await request.json()
    source, text = str(data.get("source", "")), str(data.get("text", "")).strip()
    if not source or not text:
        return web.json_response({"ok": False, "message": "Yazı ve çevirisi boş olamaz."})
    state.cfg["glossary"][source] = text
    core.save_config(state.cfg)
    state.translator.cache_delete(source)
    state.add_log("ok", f"Sözlüğe eklendi: {source} → {text}")
    return web.json_response({"ok": True})


async def api_memory_clear(request):
    state = request.app["state"]
    state.translator.clear_memory()
    state.add_log("ok", "Diyalog hafızası temizlendi.")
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
    app.router.add_get("/api/cache", api_cache_list)
    app.router.add_post("/api/cache/set", api_cache_set)
    app.router.add_post("/api/cache/delete", api_cache_delete)
    app.router.add_post("/api/cache/to-glossary", api_cache_to_glossary)
    app.router.add_post("/api/memory/clear", api_memory_clear)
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
    parser.add_argument("--fake-stream", type=int, help="Test: telefon yerine bu porttan ham H.264 akışı oku")
    args = parser.parse_args()

    if args.selftest:
        sys.exit(selftest())

    cfg = core.load_config()
    state = State(cfg)
    if args.fake_stream:
        state.fake_stream_port = args.fake_stream
        state.adb = {"state": "ready", "serial": "test", "model": "Test akışı"}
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
    ocr = core.Ocr()
    result = core.process(cfg, ocr, core.Translator(cfg), frame)
    for it in result["items"]:
        print(f"bulundu: {it['source']!r} -> {it['text']!r}")
    ok = any("Options" in it["source"] for it in result["items"])
    print("OCR testi:", "BASARILI" if ok else "BASARISIZ")

    # Canlı mod: H.264 video çözme (telefondan gelen akışla aynı yol)
    import av
    sample = core.RES_DIR / "paketleme" / "test.h264"
    codec = av.CodecContext.create("h264", "r")
    frames = []
    data = sample.read_bytes()
    for packet in codec.parse(data) + codec.parse(b""):
        frames += [f.to_ndarray(format="bgr24") for f in codec.decode(packet)]
    frames += [f.to_ndarray(format="bgr24") for f in codec.decode(None)]
    video_ok = False
    if frames:
        r2 = core.process(cfg, ocr, core.Translator(cfg), frames[-1])
        video_ok = any("Options" in it["source"] for it in r2["items"])
    print(f"Video testi: {len(frames)} kare çözüldü,", "BASARILI" if video_ok else "BASARISIZ")

    ok = ok and video_ok
    print("SELFTEST", "BASARILI" if ok else "BASARISIZ")
    return 0 if ok else 1


if __name__ == "__main__":
    main()
