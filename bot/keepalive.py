"""Açıq saxlanan HTTP(S) bağlantıları: hər sorğuda yeni TLS əl sıxışması (0.3-0.8 san) olmasın.

Yalnız təkrar etmək təhlükəsiz olan sorğular üçündür (GET /account, model çağırışları).
Ödəniş (POST /activate) bura gəlmir: o, həmişə yeni bağlantı ilə və təkrarsız gedir.
"""
import http.client
import threading
import urllib.parse

_idle = {}
_lock = threading.Lock()
MAX_IDLE = 6


def _take(key, timeout):
    with _lock:
        lst = _idle.get(key) or []
        conn = lst.pop() if lst else None
    if conn is None:
        scheme, netloc = key
        cls = http.client.HTTPSConnection if scheme == "https" else http.client.HTTPConnection
        conn = cls(netloc, timeout=timeout)
    else:
        conn.timeout = timeout
        if conn.sock is not None:
            conn.sock.settimeout(timeout)
    return conn


def _give(key, conn):
    with _lock:
        lst = _idle.setdefault(key, [])
        if len(lst) < MAX_IDLE:
            lst.append(conn)
            return
    conn.close()


def request(method, url, headers=None, body=None, timeout=10, limit=262145):
    """(status, bayt). Köhnəlmiş bağlantı qırılarsa bir dəfə yeni bağlantı ilə təkrar edir.
    Şəbəkə xətası OSError kimi yuxarı ötürülür."""
    u = urllib.parse.urlsplit(url)
    key = (u.scheme, u.netloc)
    path = (u.path or "/") + ("?" + u.query if u.query else "")
    last = None
    for attempt in (0, 1):
        conn = _take(key, timeout)
        reused = conn.sock is not None
        try:
            conn.request(method, path, body=body, headers=headers or {})
            r = conn.getresponse()
            data = r.read(limit)
            if r.will_close or len(data) >= limit:
                conn.close()
            else:
                _give(key, conn)
            return r.status, data
        except (http.client.HTTPException, OSError) as e:
            conn.close()
            last = e
            if not reused:  # təzə bağlantı da alınmadı: real şəbəkə xətası
                break
    raise last if isinstance(last, OSError) else OSError(str(last))
