"""Bir əmrlə işə salma: hesab xidməti + köməkçi server (+ istəsəniz internet tuneli).

    python run.py            # yerli: http://127.0.0.1:8080/
    python run.py --tunnel   # + internet ünvanı (cloudflared), submission/T16.txt avtomatik yenilənir
    python run.py --check    # işə salıb ictimai yoxlamaları işlədir və çıxır

Ctrl+C hamısını dayandırır. Yalnız Python standart kitabxanası lazımdır.
"""
import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable
ENV = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
procs = []


def say(msg):
    print(msg, flush=True)


def get(url, timeout=2):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8") or "{}")
    except Exception:
        return None


def port_busy(port):
    import socket
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def free_ports():
    """Köhnə serverlər portu tutubsa, dayandırırıq (yalnız bu layihənin portları: 8765, 8080)."""
    if not (port_busy(8080) or port_busy(8765)):
        return
    say("• Köhnə serverlər bağlanır...")
    if os.name == "nt":
        out = subprocess.run("netstat -ano", capture_output=True, text=True, shell=True).stdout
        pids = {ln.split()[-1] for ln in out.splitlines()
                if re.search(r"127\.0\.0\.1:(8080|8765)\s", ln) and "LISTENING" in ln}
        for pid in pids:
            subprocess.run(f"taskkill /F /PID {pid}", capture_output=True, shell=True)
    else:
        for port in (8080, 8765):
            subprocess.run(f"lsof -ti tcp:{port} | xargs kill -9", shell=True, capture_output=True)
    time.sleep(1.5)


def ensure_env():
    env = ROOT / ".env"
    if env.exists():
        return
    shutil.copy(ROOT / ".env.example", env)
    say("• .env faylı yaradıldı. Ora açar yazın (GEMINI_API_KEY pulsuzdur: aistudio.google.com).")
    say("  Açarsız da işləyir, amma yalnız qaydalarla (model olmadan) cavab verir.")
    if os.name == "nt":
        subprocess.Popen(["notepad", str(env)])


def start(name, args, log):
    f = open(ROOT / log, "w", encoding="utf-8")
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    p = subprocess.Popen([PY, *args], cwd=ROOT, env=ENV, stdout=f, stderr=subprocess.STDOUT, creationflags=flags)
    procs.append((name, p))
    return p


def find_cloudflared():
    c = shutil.which("cloudflared")
    if c:
        return c
    if os.name == "nt":
        cands = [Path(os.environ.get("ProgramFiles(x86)", "")) / "cloudflared/cloudflared.exe",
                 Path(os.environ.get("ProgramFiles", "")) / "cloudflared/cloudflared.exe",
                 Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Links/cloudflared.exe"]
        cands += list((Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Packages").glob("*/cloudflared.exe"))
        for c in cands:
            if c.exists():
                return str(c)
    return None


def tunnel():
    cf = find_cloudflared()
    if not cf:
        say("✗ cloudflared tapılmadı. Quraşdırın:  winget install Cloudflare.cloudflared   (Mac: brew install cloudflared)")
        return None
    log = ROOT / "tunnel.log"
    log.unlink(missing_ok=True)
    p = subprocess.Popen([cf, "tunnel", "--url", "http://localhost:8080", "--logfile", str(log)], cwd=ROOT,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    procs.append(("tunel", p))
    say("• Tunel açılır (15-30 san)...")
    for _ in range(60):
        time.sleep(1)
        m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", log.read_text("utf-8", "ignore") if log.exists() else "")
        if m:
            url = m.group(0)
            (ROOT / "tunnel_url.txt").write_text(url + "\n", encoding="utf-8")
            t16 = ROOT / "submission" / "T16.txt"
            if t16.exists():
                txt = re.sub(r"^url=.*$", f"url={url}/chat", t16.read_text("utf-8"), flags=re.M)
                t16.write_text(txt, encoding="utf-8")
            for _ in range(20):  # DNS yayılana qədər gözləyirik
                if get(url + "/health", 4):
                    break
                time.sleep(2)
            return url
    say("✗ Tunel ünvanı alınmadı, tunnel.log faylına baxın.")
    return None


def stop(*_):
    for name, p in reversed(procs):
        if p.poll() is None:
            p.terminate()
    time.sleep(0.5)
    for _, p in procs:
        if p.poll() is None:
            p.kill()
    say("Dayandırıldı.")
    sys.exit(0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tunnel", action="store_true", help="internet ünvanı aç (təhvil üçün)")
    ap.add_argument("--check", action="store_true", help="ictimai yoxlamaları işlət və çıx")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    os.chdir(ROOT)
    signal.signal(signal.SIGINT, stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, stop)

    if sys.version_info < (3, 9):
        say("✗ Python 3.9+ lazımdır.")
        return 1
    ensure_env()
    free_ports()
    say("• Hesab xidməti (8765) başladılır...")
    start("xidmət", ["service.py"], "service.log")
    time.sleep(1)
    say("• Köməkçi server (8080) başladılır...")
    start("server", ["app.py", "--port", "8080"], "server.log")
    for _ in range(40):
        h = get("http://127.0.0.1:8080/health")
        if h:
            break
        time.sleep(0.5)
    else:
        say("✗ Server açılmadı. server.log faylına baxın:")
        say((ROOT / "server.log").read_text("utf-8", "ignore")[-1500:])
        stop()
    head = (ROOT / "server.log").read_text("utf-8", "ignore").splitlines()[:1]
    say("✓ Server işləyir. Model: " + (h.get("sources") or "yoxdur (yalnız qaydalar)"))
    if head:
        say("  " + head[0])

    if a.check:
        r = subprocess.run([PY, "check_public.py", "--url", "http://127.0.0.1:8080/chat"], cwd=ROOT, env=ENV)
        stop()

    if a.tunnel and head and "HP_URL: http://127.0.0.1" in head[0]:
        say("! DİQQƏT: /chat yerli test xidmətinə qoşulub. Təhvil üçün .env faylında HP_URL= təşkilatçı ünvanı olmalıdır.")
    url = tunnel() if a.tunnel else None
    say("")
    say("=" * 64)
    say("  İnterfeys:       http://127.0.0.1:8080/")
    if url:
        say(f"  İnternet ünvanı: {url}")
        say(f"  Təhvil (/chat):  {url}/chat   -> submission/T16.txt yeniləndi")
    say("  Dayandırmaq: Ctrl+C (və ya bu pəncərəni bağlayın)")
    say("=" * 64)
    if not a.no_browser:
        webbrowser.open("http://127.0.0.1:8080/")

    while True:  # nəzarət: proses düşsə, xəbər veririk
        time.sleep(5)
        for name, p in procs:
            if p.poll() is not None:
                say(f"✗ '{name}' dayandı (kod {p.returncode}). Loglara baxın; yenidən işə salın.")
                stop()


if __name__ == "__main__":
    sys.exit(main() or 0)
