"""ElevenLabs səs: mətn -> səs (TTS) və səs -> mətn (Scribe STT). Açar yalnız serverdə qalır.

.env:
  ELEVENLABS_API_KEY=...
  ELEVENLABS_VOICE_ID=...        (istəyə görə; Voice Library-dən Azərbaycan səsi seçmək olar)
  ELEVENLABS_TTS_MODEL=eleven_v3 (istəyə görə)
  ELEVENLABS_STT_MODEL=scribe_v2 (istəyə görə)
"""
import collections
import json
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid

from . import envload  # noqa: F401

API = "https://api.elevenlabs.io/v1"
UA = "hackprop-assistant/1.0"
# Amalya: doğma Azərbaycan dilli, gənc qadın, sakit və mehriban (Voice Library). Alınmasa: Sarah (hazır, çoxdilli).
# Pulsuz planda kitabxana səsləri API-də işləmir -> Alice (hazır səs, ElevenLabs-ın Azərbaycan səhifəsində ilk), sonra Sarah.
VOICES = [("DZaip8UahF0Qri1FxU8M", "Amalya"), ("Xb7hH8MSUJpSbSDYk0k2", "Alice"), ("EXAVITQu4vr4xnSDxMaL", "Sarah")]
_cache = collections.OrderedDict()
_lock = threading.Lock()
_good = {}  # işləyən model yadda qalır


def key():
    return os.getenv("ELEVENLABS_API_KEY", "").strip()


def enabled():
    return bool(key())


def _get(url, timeout=15):
    req = urllib.request.Request(url, headers={"xi-api-key": key(), "User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, {}
    except Exception:
        return 0, {}


_added = set()
_skip = set()  # bu hesabda işləməyən səslər (məs. pulsuz planda kitabxana səsləri)


def _add_library_voice(voice_id, name):
    """Voice Library səsini hesabın "My Voices" siyahısına əlavə edir (API ilə istifadə üçün lazımdır)."""
    if voice_id in _added:
        return False
    _added.add(voice_id)
    code, data = _get(f"{API}/shared-voices?page_size=30&search={urllib.parse.quote(name)}")
    for v in (data.get("voices") or []) if code == 200 else []:
        if v.get("voice_id") == voice_id and v.get("public_owner_id"):
            c, _ = _post(f"{API}/voices/add/{v['public_owner_id']}/{voice_id}",
                         json.dumps({"new_name": name}).encode(), {"Content-Type": "application/json"})
            print(f"[TTS] {name} səsi hesaba əlavə edildi: HTTP {c}", flush=True)
            return c == 200
    print(f"[TTS] {name} səsi kitabxanada tapılmadı (HTTP {code})", flush=True)
    return False


def _post(url, body, headers, timeout=25):
    req = urllib.request.Request(url, body, {"xi-api-key": key(), "User-Agent": UA, **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read(2000)
    except Exception as e:  # şəbəkə / vaxt aşımı
        return 0, str(type(e).__name__).encode()


def speakable(text):
    """Səsləndirmə üçün: AZN -> manat, *100*3# kodları oxunaqlı, siyahı işarələri silinir."""
    t = re.sub(r"(\d+),00\s*AZN", r"\1 manat", str(text))
    t = re.sub(r"(\d+),(\d\d)\s*AZN", r"\1 manat \2 qəpik", t)
    t = t.replace("AZN", "manat")
    t = re.sub(r"\*[\d*]+#", lambda m: " ".join("ulduz" if c == "*" else "diyez" if c == "#" else c
                                               for c in re.findall(r"\*|#|\d+", m.group(0))), t)
    fix = {"dir": "dır", "dır": "dır", "lik": "lıq", "lıq": "lıq", "dan": "dan", "dən": "dan", "a": "a", "ə": "a", "ı": "ı", "i": "ı"}
    t = re.sub(r"manat-(\w+)", lambda m: "manat" + fix.get(m.group(1), m.group(1)), t)
    t = re.sub(r"(\d+(?:[.,]\d+)?)\s*GB\b-?", r"\1 giqabayt", t)
    t = re.sub(r"\b(?:GB|Gb|gb|gigabyte|gigabayt)\b-?", "giqabayt", t)  # tək "GB" də ingiliscə oxunmasın
    t = re.sub(r"(?:HackProp\s+)?Wallet\s+(?=pulqab)", "", t)            # "HackProp Wallet pulqabından" -> "pulqabından"
    suf = {"də": "nda", "da": "nda", "dan": "ndan", "dən": "ndan", "a": "na", "ə": "na", "ı": "nı", "i": "nı", "ın": "nın", "in": "nın"}
    t = re.sub(r"(?:HackProp\s+)?Wallet(?:-?(də|da|dən|dan|ın|in|a|ə|ı|i)\b)?", lambda m: "pulqabı" + suf.get(m.group(1) or "", ""), t)
    t = re.sub(r"\bHackProp\b\s*", "", t)
    t = re.sub(r"[•\-–]\s+", "", t)
    return re.sub(r"\s+", " ", t).strip()[:1500]


def _tts_once(voice, say):
    """Bir səs üçün modelləri sınayır. (mp3, xəta, kod)"""
    models = [m for m in dict.fromkeys([_good.get("tts"), os.getenv("ELEVENLABS_TTS_MODEL", ""), "eleven_v3",
                                        "eleven_v4", "eleven_flash_v2_5", "eleven_multilingual_v2"]) if m]
    last, lastcode = "unknown", 0
    for model in models:
        for with_lang in (True, False):
            body = {"text": say, "model_id": model,
                    "voice_settings": {"stability": 0.5, "similarity_boost": 0.8, "speed": 1.0}}
            if with_lang:
                body["language_code"] = "az"
            code, data = _post(f"{API}/text-to-speech/{voice}?output_format=mp3_44100_128",
                               json.dumps(body).encode("utf-8"),
                               {"Content-Type": "application/json", "Accept": "audio/mpeg"})
            if code == 200 and len(data) > 500:
                _good["tts"] = model
                return data, None, 200
            last, lastcode = f"HTTP {code}", code
            msg = data[:300].decode("utf-8", "ignore")
            print(f"[TTS] {voice} {model} lang={with_lang}: {last} {msg}"[:300], flush=True)
            if code in (401, 429) or (code == 404 and "voice" in msg.lower()):
                return None, last, code  # açar/limit və ya səs tapılmadı: modeli dəyişmək kömək etməz
            if code == 402 and "library voice" in msg.lower():
                _skip.add(voice)  # pulsuz plan kitabxana səsinə icazə vermir: bir daha sınamırıq
                return None, last, code
            if code == 400 and "voice_settings" in msg:
                body.pop("voice_settings", None)
            if not (code == 400 and with_lang and "language" in msg.lower()):
                break  # növbəti modelə keç (402/403: model plana daxil deyil)
    return None, last, lastcode


def tts(text):
    """(mp3 bayt | None, xəta | None). Eyni mətn yaddaşdan qaytarılır (sürət, kredit qənaəti)."""
    if not enabled():
        return None, "no_key"
    say = speakable(text)
    if not say:
        return None, "empty"
    env_voice = os.getenv("ELEVENLABS_VOICE_ID", "").strip()
    voices = ([(env_voice, "env")] if env_voice else []) + ([( _good["voice"], "")] if _good.get("voice") else []) + VOICES
    voices = [v for v in dict.fromkeys(voices) if v[0] not in _skip] or VOICES[-1:]
    for voice, _ in voices:
        with _lock:
            if (voice, say) in _cache:
                _cache.move_to_end((voice, say))
                return _cache[(voice, say)], None
    last = "unknown"
    for voice, name in voices:
        data, err, code = _tts_once(voice, say)
        if data is None and code in (400, 404) and name and name != "env" and _add_library_voice(voice, name):
            data, err, code = _tts_once(voice, say)  # kitabxana səsi indi hesabdadır
        if data is not None:
            _good["voice"] = voice
            with _lock:
                _cache[(voice, say)] = data
                while len(_cache) > 64:
                    _cache.popitem(last=False)
            return data, None
        last = err
        if code in (401, 429):
            break
    return None, last


def _multipart(fields, files):
    b = uuid.uuid4().hex
    out = bytearray()
    for k, v in fields.items():
        out += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    for k, (name, data, mime) in files.items():
        out += f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{name}"\r\nContent-Type: {mime}\r\n\r\n'.encode()
        out += data + b"\r\n"
    out += f"--{b}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={b}"


KEYTERMS = ["paket", "internet", "GB", "giqabayt", "manat", "AZN", "balans", "mobil balans", "pulqabı", "HackProp Wallet",
            "tarif", "DigiMax", "Premium", "rominq", "həftəlik", "aktiv et", "aktivləşdir", "təsdiq edirəm", "bəli", "xeyr",
            "ləğv et", "operator", "Azercell", "28 gün", "yenilənmə"]


def stt(audio, mime="audio/wav"):
    """Scribe ilə səs -> mətn. (mətn | None, xəta | None)."""
    if not enabled():
        return None, "no_key"
    models = [m for m in dict.fromkeys([_good.get("stt"), os.getenv("ELEVENLABS_STT_MODEL", ""), "scribe_v2",
                                        "scribe_v1"]) if m]
    last = "unknown"
    for model in models:
        fields = {"model_id": model, "language_code": "az", "tag_audio_events": "false"}
        if model != "scribe_v1" and not _good.get("no_keyterms"):
            fields["keyterms"] = json.dumps(KEYTERMS, ensure_ascii=False)
        ext = "mp3" if "mpeg" in mime or "mp3" in mime else "wav"
        body, ctype = _multipart(fields, {"file": ("speech." + ext, audio, mime)})
        code, data = _post(f"{API}/speech-to-text", body, {"Content-Type": ctype, "Accept": "application/json"})
        if code == 200:
            try:
                text = str(json.loads(data.decode("utf-8")).get("text") or "").strip()
            except ValueError:
                return None, "bad_json"
            _good["stt"] = model
            text = re.sub(r"\((?:[^)]{0,30})\)|\[(?:[^\]]{0,30})\]", "", text).strip()  # (səs-küy) kimi etiketlər
            return text, None
        if code in (400, 422) and "keyterms" in fields:
            _good["no_keyterms"] = True  # bu model/plan açar sözləri qəbul etmir: onlarsız təkrar
            fields.pop("keyterms")
            body, ctype = _multipart(fields, {"file": ("speech." + ext, audio, mime)})
            code, data = _post(f"{API}/speech-to-text", body, {"Content-Type": ctype, "Accept": "application/json"})
            if code == 200:
                _good["stt"] = model
                text = str(json.loads(data.decode("utf-8")).get("text") or "").strip()
                return re.sub(r"\((?:[^)]{0,30})\)|\[(?:[^\]]{0,30})\]", "", text).strip(), None
        last = f"HTTP {code}"
        print(f"[STT-11] {model}: {last} {data[:200].decode('utf-8', 'ignore')}"[:300], flush=True)
        if code in (401, 402, 429):
            break
    return None, last


def describe():
    first = next((v for v, _ in VOICES if v not in _skip), VOICES[-1][0])
    return {"tts": ("elevenlabs:" + dict(VOICES).get(_good.get("voice", first), "env")) if enabled() else "browser", "stt": "elevenlabs+gemini" if enabled() else "gemini"}
