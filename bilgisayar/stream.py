"""
Telefon ekranının canlı video akışı (canlı çeviri modu için).

Telefonun donanım video kodlayıcısı ekranı H.264 olarak gönderir; bu iş telefonun
işlemcisini değil, video için ayrılmış çipini kullanır. Bilgisayar akışı çözer ve
her zaman en son kareyi hazır tutar.

Telefon tarafında scrcpy'nin sunucusu kullanılır (https://github.com/Genymobile/scrcpy,
Apache 2.0 lisansı, bkz. scrcpy-LICENSE.txt). Telefona hiçbir şey kurulmaz; sunucu
geçici klasöre kopyalanıp çalıştırılır, akış bitince kapanır.
"""

import hashlib
import random
import socket
import subprocess
import threading
import time

import requests

import core

SCRCPY_VERSION = "5.1"
SCRCPY_SHA256 = "7adb82c9634e015df3b34d7eef44a2a0fde4cd2a5d302a886e438e47f15c1739"
SCRCPY_URL = f"https://github.com/Genymobile/scrcpy/releases/download/v{SCRCPY_VERSION}/scrcpy-server-v{SCRCPY_VERSION}"
SERVER_NAME = "scrcpy-server"
DEVICE_PATH = "/data/local/tmp/ogt-scrcpy-server.jar"


def server_file():
    """scrcpy sunucusunun yerini bulur; kaynak koddan çalışırken yoksa indirir."""
    for folder in (core.BASE_DIR, core.RES_DIR):
        path = folder / SERVER_NAME
        if path.exists():
            return path

    path = core.BASE_DIR / SERVER_NAME
    resp = requests.get(SCRCPY_URL, timeout=60)
    resp.raise_for_status()
    data = resp.content
    if hashlib.sha256(data).hexdigest() != SCRCPY_SHA256:
        raise RuntimeError("İndirilen scrcpy sunucusu doğrulanamadı (SHA-256 uyuşmuyor).")
    path.write_bytes(data)
    return path


class ScreenStream:
    """Telefondan gelen video akışını çözer, en son kareyi tutar."""

    def __init__(self, cfg, serial, fake_port=None):
        self.cfg = cfg
        self.serial = serial
        self.fake_port = fake_port        # test: adb yerine bu porttan ham H.264 oku
        self.proc = None
        self.sock = None
        self.thread = None
        self.running = False
        self.error = None
        self.cond = threading.Condition()
        self._frame = None                # son çözülen av.VideoFrame
        self._frame_time = 0.0
        self.frames = 0

    # ------------------------------------------------------------ başlat / durdur

    def start(self):
        """Akışı başlatır; ilk kare gelene kadar (en fazla birkaç saniye) bekler."""
        self.running = True
        self.error = None
        port = self.fake_port or self._launch_on_phone()
        self.sock = self._connect(port)
        self.thread = threading.Thread(target=self._read_loop, daemon=True)
        self.thread.start()
        if self.wait_frame_after(0, timeout=8) is None:
            self.stop()
            raise RuntimeError(self.error or "Telefondan görüntü gelmedi.")

    def stop(self):
        self.running = False
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
        with self.cond:
            self.cond.notify_all()

    def _adb(self, *args, **kw):
        return core._adb(self.cfg, list(args), serial=self.serial, **kw)

    def _launch_on_phone(self):
        jar = server_file()
        r = self._adb("push", str(jar), DEVICE_PATH, timeout=30)
        if r.returncode != 0:
            raise RuntimeError(f"Video sunucusu telefona kopyalanamadı: {r.stderr.strip()}")

        scid = f"{random.randrange(1, 0x7FFFFFFF):08x}"
        port = random.randrange(27200, 27900)
        r = self._adb("forward", f"tcp:{port}", f"localabstract:scrcpy_{scid}")
        if r.returncode != 0:
            raise RuntimeError(f"Video bağlantısı kurulamadı: {r.stderr.strip()}")

        cmd = [core.adb_path(self.cfg)]
        if self.serial:
            cmd += ["-s", self.serial]
        cmd += [
            "shell", f"CLASSPATH={DEVICE_PATH}", "app_process", "/", "com.genymobile.scrcpy.Server",
            SCRCPY_VERSION, f"scid={scid}", "log_level=warn",
            "tunnel_forward=true", "audio=false", "control=false", "cleanup=false",
            "raw_stream=true", "video_codec=h264",
            f"max_size={int(self.cfg.get('stream_max_size', 1600))}",
            "max_fps=15", "video_bit_rate=6000000",
        ]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                     creationflags=core._NO_WINDOW)
        return port

    def _connect(self, port):
        """adb forward, sunucu dinlemeye başlamadan gelen bağlantıyı hemen kapatır;
        ilk veri gelene kadar yeniden dener."""
        deadline = time.time() + 8
        last = None
        while time.time() < deadline and self.running:
            if self.proc and self.proc.poll() is not None:
                err = self.proc.stderr.read().decode(errors="replace").strip() if self.proc.stderr else ""
                raise RuntimeError("Telefondaki video sunucusu kapandı. " + err[-300:])
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(3)
            try:
                s.connect(("127.0.0.1", port))
                first = s.recv(65536)
                if first:
                    s.settimeout(None)
                    self._first = first
                    return s
            except OSError as e:
                last = e
            s.close()
            time.sleep(0.25)
        raise RuntimeError(f"Telefondan video akışı alınamadı. {last or ''}".strip())

    # ------------------------------------------------------------ okuma

    def _read_loop(self):
        import av

        codec = av.CodecContext.create("h264", "r")
        try:
            codec.thread_type = "NONE"     # kare biriktirmesin, gecikme olmasın
        except Exception:
            pass
        data = self._first
        try:
            while self.running:
                if not data:
                    raise RuntimeError("Video akışı kesildi.")
                for packet in codec.parse(data):
                    for frame in codec.decode(packet):
                        with self.cond:
                            self._frame = frame
                            self._frame_time = time.time()
                            self.frames += 1
                            self.cond.notify_all()
                data = self.sock.recv(65536)
        except Exception as e:
            if self.running:
                self.error = str(e)
        finally:
            self.running = False
            with self.cond:
                self.cond.notify_all()

    # ------------------------------------------------------------ kare alma

    def wait_frame_after(self, t, timeout=1.0):
        """t anından sonra gelen ilk kareyi (BGR numpy dizisi) döndürür.
        Süre dolarsa elde olan en son kareyi, hiç yoksa None döndürür."""
        end = time.time() + timeout
        with self.cond:
            while self._frame_time <= t and self.running:
                left = end - time.time()
                if left <= 0:
                    break
                self.cond.wait(left)
            frame = self._frame
        return None if frame is None else frame.to_ndarray(format="bgr24")

    def latest(self):
        with self.cond:
            frame = self._frame
        return None if frame is None else frame.to_ndarray(format="bgr24")
