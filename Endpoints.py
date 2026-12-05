import json, re, sys, asyncio, aiohttp
from pathlib import Path
import freshx

OUT = Path("endpoints.json")
PAT = re.compile(r'https?://[^\s"\'<>]+(?:otp|sms|auth|login|verif|send|code|token|mobile|phone)[^\s"\'<>]*', re.I)

SOURCES = [
    "https://raw.githubusercontent.com/Hossein774/SMS-Bomber/main/sms_bomber/api/providers.py",
    "https://raw.githubusercontent.com/voidethic/SMS-Bomber/main/api.py",
    "https://raw.githubusercontent.com/ibehii/S-Bomber/main/config.toml",
    "https://raw.githubusercontent.com/ZUYANx/SMS-Bomber/main/SMS_CHK.py",
    "https://raw.githubusercontent.com/NexiLune/SMS-Bomber/main/api.py",
    "https://raw.githubusercontent.com/Hamed-Fakoori/sms-bomber/main/providers.json",
    "https://raw.githubusercontent.com/M-logique/Iran-Bomber/main/api.json",
    "https://raw.githubusercontent.com/Ch4120N/Charon-SMS-Bomber/main/endpoints.json",
    "https://raw.githubusercontent.com/zuzhiang/SMS_Bomber/main/SMS.py",
    "https://raw.githubusercontent.com/samay825/Sms-Bomb/main/api.json",
    "https://raw.githubusercontent.com/abidhasannir/bomber/main/apis.json",
    "https://raw.githubusercontent.com/iAditya-Nanda/SMS_Bomber/main/api.py",
    "https://raw.githubusercontent.com/sa-da-sa-da/SMSBoom/main/api.py",
    "https://raw.githubusercontent.com/AmirHosseinMolaei/SMS-Bomber/main/api.json",
    "https://raw.githubusercontent.com/mahdibland/SMS-Bomber/main/api.json",
    "https://raw.githubusercontent.com/BehroozRobat/SMS-Bomber/main/api.py",
    "https://raw.githubusercontent.com/AliAryanTech/SMS-Bomber/main/apis.json",
    "https://raw.githubusercontent.com/rezakazemi/SMS-Bomber/main/endpoints.json",
]

# ZethSmsBoomber.py içindeki BUILTIN ile aynı liste — burada import edilemiyor (bağımsız script)
def load_builtin_from_boomber():
    try:
        src = Path("ZethSmsBoomber.py").read_text()
        m = re.search(r'BUILTIN\s*=\s*(\[.*?\])\s*\n\nclass ProxyPool', src, re.S)
        if m:
            return eval(m.group(1))
    except Exception:
        pass
    return []

async def fetch(session, url):
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=15), ssl=False) as r:
            return await r.text() if r.status == 200 else ""
    except Exception:
        return ""

async def topla():
    builtin = load_builtin_from_boomber()
    eps = {e["url"]: e for e in builtin}
    async with aiohttp.ClientSession() as s:
        texts = await asyncio.gather(*[fetch(s, u) for u in SOURCES])
    for t in texts:
        for m in PAT.finditer(t):
            u = m.group(0).strip('.,;:')
            if u not in eps:
                eps[u] = {"name": "auto", "url": u, "json": {"phone": "{p}"}}

    # health'e göre filtrele: başarı oranı %10 altındakileri çıkar
    health = freshx.HealthTracker()
    filtered = {}
    removed = 0
    for u, e in eps.items():
        name = e.get("name", "")
        s = health.score(name)
        if s < 0.10 and name in health.data and (health.data[name]["ok"] + health.data[name]["fail"]) >= 5:
            removed += 1
            continue
        filtered[u] = e

    OUT.write_text(json.dumps(list(filtered.values()), ensure_ascii=False, indent=2))
    print(f"[+] {len(filtered)} endpoint → {OUT}")
    if removed: print(f"[!] {removed} düşük performanslı endpoint filtrelendi")

if __name__ == "__main__":
    asyncio.run(topla())
