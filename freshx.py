import random, json, re, asyncio, time
from pathlib import Path

try:
    import httpx
except ImportError:
    httpx = None

ACCEPT_LANGS = ["tr-TR,tr;q=0.9,en;q=0.8", "en-US,en;q=0.9", "tr,en;q=0.8", "en-GB,en;q=0.9,tr;q=0.7"]
ACCEPT_ENC = ["gzip, deflate, br", "gzip, deflate", "identity"]
SEC_SITE = ["same-origin", "same-site", "cross-site"]
CACHE = ["no-cache", "no-store", "max-age=0"]

TURKEY_CARRIERS = {
    "530":"Turkcell","531":"Turkcell","532":"Turkcell","533":"Turkcell","534":"Turkcell",
    "535":"Turkcell","536":"Turkcell","537":"Turkcell","538":"Turkcell","539":"Turkcell",
    "540":"Vodafone","541":"Vodafone","542":"Vodafone","543":"Vodafone","544":"Vodafone",
    "545":"Vodafone","546":"Vodafone","547":"Vodafone","548":"Vodafone","549":"Vodafone",
    "550":"Turk Telekom","551":"Turk Telekom","552":"Turk Telekom","553":"Turk Telekom",
    "554":"Turk Telekom","555":"Turk Telekom","559":"Turk Telekom",
}

HEALTH_FILE = Path("endpoint_health.json")
BLACKLIST_FILE = Path("blacklist.json")

def normalize_phone(phone):
    p = re.sub(r'\D', '', phone)
    if p.startswith("90") and len(p) == 12:
        p12, p11, p10, p13 = p, "0" + p[2:], p[2:], "+" + p
    elif p.startswith("0") and len(p) == 11:
        p12, p11, p10, p13 = "9" + p, p, p[1:], "+9" + p
    elif len(p) == 10:
        p12, p11, p10, p13 = "90" + p, "0" + p, p, "+90" + p
    else:
        p12 = p11 = p10 = p; p13 = "+" + p
    return {"p12": p12, "p11": p11, "p10": p10, "p13": p13,
            "p": p12, "p1": p12[1:], "p2": p12[-9:] if len(p12) > 9 else p12}

def carrier_of(phone):
    p = re.sub(r'\D', '', phone)
    if p.startswith("90"): p = p[2:]
    if p.startswith("0"): p = p[1:]
    return TURKEY_CARRIERS.get(p[:3], "Bilinmiyor")

def random_tr_phone():
    return "90" + random.choice(list(TURKEY_CARRIERS.keys())) + str(random.randint(1000000, 9999999))

def build_headers(ua, json_mode=True):
    h = {
        "User-Agent": ua,
        "Accept": "application/json, text/plain, */*" if json_mode else "text/html,*/*;q=0.8",
        "Accept-Language": random.choice(ACCEPT_LANGS),
        "Accept-Encoding": random.choice(ACCEPT_ENC),
        "Cache-Control": random.choice(CACHE),
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": random.choice(SEC_SITE),
        "Sec-Fetch-Dest": "empty",
        "Connection": "keep-alive",
    }
    h["Content-Type"] = ("application/json; charset=UTF-8" if json_mode
                         else "application/x-www-form-urlencoded; charset=UTF-8")
    if random.random() < 0.3: h["DNT"] = "1"
    if random.random() < 0.4: h["Origin"] = "https://www.google.com"
    return h

class HealthTracker:
    def __init__(self):
        self.data = {}
        self.load()
    def load(self):
        if HEALTH_FILE.exists():
            try: self.data = json.loads(HEALTH_FILE.read_text())
            except Exception: self.data = {}
    def save(self):
        try: HEALTH_FILE.write_text(json.dumps(self.data, indent=2))
        except Exception: pass
    def record(self, name, ok):
        e = self.data.setdefault(name, {"ok": 0, "fail": 0})
        if ok: e["ok"] += 1
        else: e["fail"] += 1
    def score(self, name):
        e = self.data.get(name)
        if not e: return 1.0
        total = e["ok"] + e["fail"]
        if total < 3: return 1.0
        return e["ok"] / total
    def rank(self, endpoints):
        return sorted(endpoints, key=lambda x: -self.score(x.get("name", "")))

def load_blacklist():
    if BLACKLIST_FILE.exists():
        try: return set(json.loads(BLACKLIST_FILE.read_text()))
        except Exception: return set()
    return set()

class CircuitBreaker:
    def __init__(self, threshold=5, cooldown=60):
        self.threshold = threshold; self.cooldown = cooldown
        self.state = {}
    def is_open(self, name):
        s = self.state.get(name)
        if not s: return False
        if s["open_until"] > time.monotonic(): return True
        s["open_until"] = 0; s["fails"] = 0
        return False
    def record_success(self, name):
        if name in self.state:
            self.state[name]["fails"] = 0; self.state[name]["open_until"] = 0
    def record_failure(self, name):
        s = self.state.setdefault(name, {"fails": 0, "open_until": 0})
        s["fails"] += 1
        if s["fails"] >= self.threshold:
            s["open_until"] = time.monotonic() + self.cooldown

def payload_variants(ep, phone_dict):
    tmpl = ep.get("json") or ep.get("data") or {}
    variants = []
    def render(t):
        if isinstance(t, dict):
            s = json.dumps(t)
            for k, v in phone_dict.items():
                s = s.replace("{" + k + "}", v)
            try: return json.loads(s)
            except Exception: return None
        s = str(t)
        for k, v in phone_dict.items():
            s = s.replace("{" + k + "}", v)
        return s
    v = render(tmpl)
    if v is not None:
        variants.append({"mode": "json" if isinstance(v, dict) else "data", "payload": v})
    for p in [
        {"phone": phone_dict["p12"]}, {"mobile": phone_dict["p12"]},
        {"phoneNumber": phone_dict["p12"]}, {"username": phone_dict["p12"]},
        {"msisdn": phone_dict["p12"]}, {"phone": phone_dict["p13"]},
        {"mobile": phone_dict["p13"]}, {"phone_number": phone_dict["p12"]},
    ]:
        variants.append({"mode": "json", "payload": p})
    variants.append({"mode": "data", "payload": f"phone={phone_dict['p12']}"})
    variants.append({"mode": "data", "payload": f"mobile={phone_dict['p12']}&country=TR"})
    return variants

async def check_proxy(proxy, timeout=4.0):
    if httpx is None: return False
    try:
        async with httpx.AsyncClient(proxy=proxy, verify=False,
                                      timeout=httpx.Timeout(timeout),
                                      follow_redirects=True) as c:
            r = await c.get("http://httpbin.org/ip")
            return r.status_code == 200
    except Exception:
        return False

async def check_all_proxies(proxies, concurrency=100):
    sem = asyncio.Semaphore(concurrency)
    alive = []
    async def _one(p):
        async with sem:
            if await check_proxy(p): alive.append(p)
    await asyncio.gather(*[_one(p) for p in proxies])
    return alive

class Notifier:
    def __init__(self, telegram=None, discord=None):
        self.telegram = telegram; self.discord = discord
    async def send(self, message):
        if not httpx: return
        tasks = []
        if self.telegram and ":" in self.telegram:
            token, chat = self.telegram.split(":", 1)
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            tasks.append(self._post(url, {"chat_id": chat, "text": message}))
        if self.discord:
            tasks.append(self._post(self.discord, {"content": message}))
        if tasks: await asyncio.gather(*tasks, return_exceptions=True)
    async def _post(self, url, data):
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(5.0)) as c:
                await c.post(url, json=data)
        except Exception: pass
