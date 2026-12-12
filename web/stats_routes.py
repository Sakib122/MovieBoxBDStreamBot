# ══════════════════════════════════════════════════════════════════
# 📊 MovieBoxBD অ্যাডমিন প্যানেল v4 + অ্যাপ-ট্র্যাকিং API (aiohttp)
#
# অ্যাপ থেকে আসে:
#   POST /api/track      → ইনস্টল / অ্যাপ-ওপেন / ভিউ / প্লে / ডাউনলোড
#   GET  /api/app/latest → নতুন আপডেট আছে কিনা (versionCode তুলনা অ্যাপেই হয়)
#
# সাকিব ভাইয়ের জন্য:
#   GET  /admin          → পাসওয়ার্ড দিয়ে লগইন → লাইভ ড্যাশবোর্ড
#     • মোট ইউজার, আজ অ্যাক্টিভ, প্রতিদিন কতজন জয়েন
#     • 🎬 ব্লগের সবগুলো আপলোডের টেবিল — নতুনগুলো সবার উপরে, সার্চ অপশন
#     • 🆕 v3: এডিট/লুকাও বাটন বাদ — পোস্ট এডিট-ডিলিট এখন শুধু ব্লগারেই
#     • 🆕 v4: ভিউ = মুভির পেজ/ডিটেইল খুললেই অটোমেটিক কাউন্ট (view ইভেন্ট) —
#       আগের ভিউ-সিস্টেমই থাকবে; প্লে-ভিত্তিক হিসাব আর এপিসোড/কোয়ালিটি ভাগ বাদ
#     • ⬇ কোন মুভি বেশি ডাউনলোড হয়েছে — ওই সিস্টেম অক্ষত
#     • 🚀 আপডেট ব্রডকাস্ট: ভার্সন + APK লিঙ্ক দিলেই সব অ্যাপে ব্যানার+নোটিফিকেশন
#   ইতিহাস: v3 = বাটন বাদ + প্লে-ভিত্তিক ভিউ + নতুন ডিজাইন
#            v4 = প্লে-সিস্টেম বাদ — ভিউ আবার পেজ-ভিউ অটো-কাউন্ট
#
# পাসওয়ার্ড: Koyeb-এ ADMIN_PASSWORD এনভায়রনমেন্ট ভ্যারিয়েবল দাও
#   (না দিলে ডিফল্ট "moviebox@2026" — দ্রুত বদলাবে!)
# ব্লগ: Koyeb-এ BLOG_URL ভ্যারিয়েবলে তোমার ব্লগের লিঙ্ক দাও
#   (যেমন https://movieboxbd.blogspot.com) — টেবিল ওখান থেকেই লোড হয়
#
# 💰 v5.1.1 অ্যাড-প্যানেল (মালিকের নির্দেশ):
#   • অ্যাপ v5.1-এ যে ৫ নরমাল + ৫ ১৮+ Direct Link বিল্ট-ইন আছে — প্যানেল প্রথমবার
#     খুললেই ওগুলো অটো-বসে যায় (🔧 অটো-বসানো ব্যাজ) — মালিক ঢুকেই সব দেখতে পাবেন
#   • প্রতিটা লিংকের পাশে ✕ মুছে-ফেলা + "➕ নতুন যোগ করুন" — আনলিমিটেড লিংক, রোটেশনে চলে
#   • চালু/বন্ধ, সেকেন্ড, কুলডাউন, পোস্টার-অ্যাড — সব সেভ করলেই রানিং অ্যাপে সাথে সাথে বসে
#   • GET /api/app/ads-config → অ্যাপ এখান থেকেই লিভ-কনফিগ টানে (নতুন APK লাগে না)
#   • 🛡 v6.2: নতুন সুইচ "open_mode" — অ্যাড অ্যাপের মিনি-ব্রাউজারে (inapp) না ফোনের
#     ডিফল্ট ব্রাউজারে (browser) খুলবে; আর অ্যাপের ঘড়ি অ্যাড-পেজ লোড শেষ হওয়ার পরেই শুরু
# ══════════════════════════════════════════════════════════════════

import os
import re
import time
import asyncio
import hashlib
import html
from collections import Counter

import aiohttp
from aiohttp import web

from database.users_db import mydb

stats_routes = web.RouteTableDef()

installs = mydb["mbx_installs"]     # {_id: installId, first, last, model, ver}
events = mydb["mbx_events"]         # {id, event, label, ver, ts}
appcfg = mydb["mbx_app_config"]     # {_id: "update"|"ads", ...}

# ──────────────────── 💰 v5.1.1 অ্যাপের বিল্ট-ইন ডিফল্ট লিংক (Config.kt v5.1 হুবহু) ────────────────────
# প্যানেলে অ্যাড-ডক না থাকলে এই ৫+৫ লিংক অটো-বসিয়ে দেওয়া হয় — মালিক প্যানেলে ঢুকেই
# কোনগুলো অটোমেটিক বসানো আছে দেখবেন (🔧 ব্যাজ), চাইলে বদলাবেন/মুছবেন/নতুন যোগ করবেন।
DEFAULT_NORMAL_LINKS = [
    "https://asiafilm.org/4/1952b9f3548cd57e994e610fde24e41f",   # Normal Direct Link 1
    "https://asiafilm.org/4/7ef304669bcfc15f3404e1a5e5dcf1ba",   # Normal Direct Link 2
    "https://asiafilm.org/4/dd496e8de5fdbe10f2ccf3defc93c342",   # Normal Direct Link 3
    "https://uplcm.com/4/10918781",                              # Normal Direct Link 4
    "https://uplcm.com/4/12080503",                              # Normal Direct Link 5
]
DEFAULT_ADULT_LINKS = [
    "https://auctionr.org/4/1b6df569ebc094e3e8e592d2fd017b4f",   # Adult Direct Link 1
    "https://auctionr.org/4/ae2d07d4c0488d06e6aec709d40d437f",   # Adult Direct Link 2
    "https://auctionr.org/4/ef5b10414fe8fdd3f602e74bcdd4225c",   # Adult Direct Link 3
    "https://auctionr.org/4/9a420739bd309e36f6535c4bcad2d3c9",   # Adult Direct Link 4
    "https://auctionr.org/4/b51d4b4d19155b12b384cdd6f2b31daa",   # Adult Direct Link 5
]


async def _ensure_ads_seeded() -> bool:
    """💰 v5.1.1: অ্যাড-ডক না থাকলে বিল্ট-ইন ৫ নরমাল + ৫ ১৮+ লিংক অটো-বসিয়ে দেয়।
    seeded_normal/seeded_adult লিস্ট = কোনগুলো অটো-বসানো — প্যানেলে ব্যাজে দেখায়।
    মালিক পরে যা খুশি বদলাতে পারেন — এটা শুধু প্রথম-সেটআপ, কেউ বাধ্য নয়।
    রিটার্ন: True = এখনই সিড হলো, False = আগেই ছিল / DB এরর।"""
    try:
        if await appcfg.find_one({"_id": "ads"}):
            return False
        await appcfg.insert_one({
            "_id": "ads",
            "gate_enabled": True,
            "gate_seconds": 10,
            "cooldown_seconds": 120,
            "poster_ad_enabled": False,
            "poster_ad_every_n": 5,
            "open_mode": "inapp",   # 🛡 v6.2: ডিফল্ট = অ্যাপের মিনি-ব্রাউজার
            "normal_links": list(DEFAULT_NORMAL_LINKS),
            "adult_links": list(DEFAULT_ADULT_LINKS),
            "seeded_normal": list(DEFAULT_NORMAL_LINKS),   # 🔧 কোনগুলো অটো-বসানো
            "seeded_adult": list(DEFAULT_ADULT_LINKS),
            "ts": time.time(),
        })
        return True
    except Exception:
        # একসাথে দুটো কল গেলে _id-ইউনিক কনফ্লিক্ট আসতে পারে — শান্তভাবে পাস
        return False

# ──────────────────── 📌 v5.4 পিন করা মুভি (অ্যাপ হোমে "এখন সবাই দেখছে" রো) ────────────────────
# স্টোরেজ: mbx_app_config {_id:"pinned"} → {"items":[{"pid","title","pos"}], "ts"}
# pos সবসময় ১..N করে রিনরমাল থাকে (insert-shift): ১ নাম্বারে বসালে পরেরগুলো এক ঘর করে সরে।
PIN_MAX = 10


async def _pin_load() -> list:
    """📌 পিন-লিস্ট পড়া — ডক না থাকলে/এরর হলে খালি লিস্ট (কিছুই আটকায় না)"""
    try:
        doc = await appcfg.find_one({"_id": "pinned"}) or {}
        return list(doc.get("items") or [])
    except Exception:
        return []


def _pin_norm(items: list) -> list:
    """পিন-লিস্ট পরিষ্কার: pos ১..N পুনর্গণনা, ডুপ্লিকেট pid বাদ, সর্বোচ্চ PIN_MAX (১০)"""
    out, seen = [], set()
    try:
        items = sorted(items, key=lambda x: max(1, min(999, int(x.get("pos", 99) or 99))))
    except Exception:
        pass
    for it in items:
        if not isinstance(it, dict):
            continue
        pid = str(it.get("pid", "")).strip()[:24]
        title = str(it.get("title", "")).strip()[:160]
        if not pid or not title or pid in seen:
            continue
        seen.add(pid)
        out.append({"pid": pid, "title": title, "pos": len(out) + 1})
        if len(out) >= PIN_MAX:
            break
    return out


async def _pin_insert(pid: str, title: str, pos) -> tuple:
    """📌 নতুন পিন বসানো / নাম্বার বদলানো — insert-shift:
    N নাম্বারে বসালে N থেকে পরেরগুলো এক ঘর করে সরে; ১০-এর বেশি হলে শেষটা বেরিয়ে যায়।
    রিটার্ন: (নতুন লিস্ট, উঠে-যাওয়া মুভির নাম বা "")"""
    before = _pin_norm(await _pin_load())
    items = [dict(it) for it in before if str(it.get("pid", "")) != str(pid)]
    try:
        p = int(str(pos or "1"))
    except Exception:
        p = 1
    p = max(1, min(PIN_MAX, p))
    out, slot, placed = [], 1, False
    for it in items:
        if not placed and slot == p:
            out.append({"pid": str(pid)[:24], "title": str(title)[:160], "pos": slot})
            placed = True
            slot += 1
        if slot > PIN_MAX:
            break
        out.append({"pid": str(it.get("pid", ""))[:24], "title": str(it.get("title", ""))[:160],
                    "pos": slot})
        slot += 1
    if not placed and slot <= PIN_MAX:
        out.append({"pid": str(pid)[:24], "title": str(title)[:160], "pos": slot})
    out = _pin_norm(out)
    dropped = ""
    keep = {str(it.get("pid", "")) for it in out}
    for it in before:   # আগে ছিল কিন্তু এখন নেই = শেষ ঘর থেকে উঠে গেল
        if str(it.get("pid", "")) not in keep and str(it.get("pid", "")) != str(pid):
            dropped = str(it.get("title", ""))[:120]
            break
    await appcfg.update_one({"_id": "pinned"},
                            {"$set": {"items": out, "ts": time.time()}}, upsert=True)
    return out, dropped


ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "moviebox@2026")
COOKIE = "mbx_admin"
TOKEN = hashlib.sha256(("mbx-admin:" + ADMIN_PASSWORD).encode()).hexdigest()[:40]


def admin_cookie_ok(request) -> bool:
    """🆕 v6 — অ্যাডমিন-কুকি যাচাই এক জায়গায় (প্যানেল + নতুন Request/Chat API
    + অ্যাডমিন APK সবাই এই এক ফাংশন দিয়েই চেক করে; কুকি = mbx_admin=TOKEN)"""
    try:
        return request.cookies.get(COOKIE) == TOKEN
    except Exception:
        return False

DAY = 86400.0
TZ = 6 * 3600  # বাংলাদেশ UTC+6 — দিনের হিসাব এখান থেকে
WEEKDAYS = ["সোম", "মঙ্গল", "বুধ", "বৃহঃ", "শুক্র", "শনি", "রবি"]

# ──────────────────── 🎬 ব্লগ-ফিড (মুভি টেবিলের উৎস) ────────────────────
BLOG_URL = os.environ.get("BLOG_URL", "").strip().rstrip("/")
BLOG_TTL = 900        # ১৫ মিনিট ক্যাশ — CPU বাঁচাতে বারবার Blogger-কে টানা হয় না
BLOG_MAX_POSTS = 3000  # সেফটি ক্যাপ
BLOG_PAGE = 100

_blog_state = {"ts": 0.0, "posts": [], "blog_id": "", "total": 0,
               "err": "", "loading": False, "stale": False}


def _t(v) -> str:
    """Blogger JSON feed-এর $t-মোড়ানো ভ্যালু সোজা স্ট্রিং করে"""
    if isinstance(v, dict):
        return str(v.get("$t", "") or "")
    return str(v or "")


_NORM_RE = re.compile(r"[^0-9a-z\u0980-\u09FF]+")


def _norm(s: str) -> str:
    """টাইটেল-ম্যাচিংয়ের জন্য স্বাভাবিকীকরণ: ছোট হাতের + শুধু অক্ষর/সংখ্যা/বাংলা"""
    return _NORM_RE.sub(" ", (s or "").lower()).strip()


def _title_quality(title: str) -> str:
    """টাইটেল থেকে কোয়ালিটি — v3: খালি 'HD' আর দেখানো হয় না।
    টাইটেলে সোজা 720p/1080p/480p/4K থাকলে সেটা, সিরিজ হলে EP রেঞ্জ, নাহলে খালি"""
    m = re.search(r"\b(2160|1080|720|480|360)p\b", title, re.IGNORECASE)
    if m:
        return m.group(0).lower()
    if re.search(r"\b4\s?k\b", title, re.IGNORECASE):
        return "4K"
    m = re.search(r"\bEP\s*\d+(\s*-\s*\d+)?\b", title, re.IGNORECASE)
    if m:
        return m.group(0).upper().replace(" ", "")
    return "—"


def _parse_blog_json(data) -> tuple:
    """Blogger feed JSON → (posts list, blog_id, total) — অফলাইন-টেস্টেবল"""
    feed = data.get("feed", {}) if isinstance(data, dict) else {}
    blog_id = ""
    m = re.search(r"blog-(\d+)", _t(feed.get("id")))
    if m:
        blog_id = m.group(1)
    try:
        total = int(float(_t(feed.get("openSearch$totalResults")) or 0))
    except Exception:
        total = 0
    entries = feed.get("entry", []) or []
    if isinstance(entries, dict):
        entries = [entries]
    posts = []
    for e in entries:
        if not isinstance(e, dict):
            continue
        m = re.search(r"post-(\d+)", _t(e.get("id")))
        pid = m.group(1) if m else ""
        title = _t(e.get("title")).strip()
        pub = _t(e.get("published"))[:10]
        cats = e.get("category") or []
        labels = []
        if isinstance(cats, dict):
            cats = [cats]
        for c in cats:
            if isinstance(c, dict) and c.get("term"):
                labels.append(str(c["term"]))
        if pid and title:
            posts.append({"pid": pid, "title": title, "pub": pub, "labels": labels})
    return posts, blog_id, total


async def _fetch_blog_all():
    """Blogger summary-feed থেকে সব পোস্ট টেনে ক্যাশে ভরে — প্রতি ১৫ মিনিটে"""
    timeout = aiohttp.ClientTimeout(total=90)
    posts, bid, total = [], "", 0
    async with aiohttp.ClientSession(timeout=timeout,
                                     headers={"User-Agent": "MovieBoxBD-Panel/3.0"}) as s:
        for start in range(1, BLOG_MAX_POSTS + 1, BLOG_PAGE):
            url = f"{BLOG_URL}/feeds/posts/summary?alt=json&max-results={BLOG_PAGE}&start-index={start}"
            async with s.get(url) as r:
                if r.status != 200:
                    raise RuntimeError(f"HTTP {r.status}")
                data = await r.json(content_type=None)
            chunk, bid2, total2 = _parse_blog_json(data)
            if bid2:
                bid = bid2
            if total2:
                total = total2
            posts.extend(chunk)
            if len(chunk) < BLOG_PAGE:
                break
    _blog_state.update(ts=time.time(), posts=posts, blog_id=bid, total=total,
                       err="", stale=False)


def _ensure_blog_fresh(force: bool = False):
    """ক্যাশ টাটকা থাকলে কিছু না; বাসি/খালি হলে ব্যাকগ্রাউন্ডে ফ্রেশ করে —
    প্যানেল লোড কখনোই আটকায় না (0.1 vCPU-তে জরুরি)"""
    if not BLOG_URL:
        return
    fresh = _blog_state["posts"] and (time.time() - _blog_state["ts"]) < BLOG_TTL
    if fresh and not force:
        return
    if _blog_state["loading"]:
        return
    _blog_state["loading"] = True

    async def _job():
        try:
            await _fetch_blog_all()
        except Exception as e:
            if _blog_state["posts"]:
                _blog_state.update(err=str(e)[:120], stale=True)
            else:
                _blog_state.update(err=str(e)[:120], ts=time.time())
        finally:
            _blog_state["loading"] = False

    try:
        asyncio.get_running_loop().create_task(_job())
    except Exception:
        _blog_state["loading"] = False


# ──────────────────────── ট্র্যাকিং হেল্পার ────────────────────────
def _day_key(ts: float) -> int:
    return int((ts + TZ) // DAY)


def _today_start(ts: float) -> float:
    return _day_key(ts) * DAY - TZ


# 🎬 হেল্পার ১ — লেবেল থেকে শুধু কোয়ালিটি বের করে
def _quality(label: str) -> str:
    """'720p WEB-DL 1002MB' → '720p' — কোয়ালিটি রাখো, সাইজ/বাড়তি বাদ দাও"""
    m = re.search(r"\b\d{3,4}\s?p\b", label, re.IGNORECASE)
    if m:
        return m.group(0).replace(" ", "").lower()
    m = re.search(r"\b[24]k\b", label, re.IGNORECASE)
    if m:
        return m.group(0).upper()
    return label.strip()[:24]


# 🎬 হেল্পার ২ — লেবেলটা কি লিংকের নামের মতো? ('720p WEB-DL', 'EP 128', '450MB')
def _looks_link(label: str) -> bool:
    if re.search(r"\b\d{3,4}\s?p\b", label, re.IGNORECASE):
        return True
    if re.match(r"^ep\s*\d+", label, re.IGNORECASE):
        return True
    if re.search(r"\b\d+(\.\d+)?\s?(mb|gb|kb)\b", label, re.IGNORECASE):
        return True
    return False


# 🎬 হেল্পার ২.৫ — লেবেলে কি আসল নাম আছে? ('মুভির নাম (720p)' → হ্যাঁ,
# '720p WEB-DL · 1.20 GB' → না)
def _has_name(label: str) -> bool:
    s = (label or "").strip()
    if not s:
        return False
    s = re.sub(r"\s*\([^)]*\)\s*$", "", s)                             # শেষের (…) বাদ
    s = re.sub(r"^(ep\s*\d+)\b[·:\- ]*", "", s, flags=re.IGNORECASE)   # EP 128 …
    s = re.sub(r"\b\d{3,4}\s?p\b.*$", "", s, flags=re.IGNORECASE).strip()   # 720p …
    s = re.sub(r"\b\d+(\.\d+)?\s?(mb|gb|kb)\b.*$", "", s, flags=re.IGNORECASE).strip()
    s = re.sub(r"^(web[- ]?dl|hdrip|webrip|bluray|hdtv|hdr)\b[·:\- ]*", "",
               s, flags=re.IGNORECASE).strip()
    return len(s) >= 3


# 🎬 হেল্পার ৩ — প্লে-লেবেলের সাথে আসল মুভি/সিরিজের নাম জুড়ে দেয়
async def _play_label(iid: str, label: str, now: float) -> str:
    """প্লে-এর ঠিক আগে একই ফোন যে মুভির ডিটেইল খুলেছিল (view ইভেন্ট) —
    সেই আসল নামটাই জুড়ে দাও → 'মুভির নাম (720p)' / 'সিরিজের নাম (EP 128)'"""
    try:
        doc = await installs.find_one({"_id": iid}, {"last_view": 1, "last_view_ts": 1})
        name = str(doc.get("last_view") or "").strip() if doc else ""
        ts = float(doc.get("last_view_ts") or 0) if doc else 0.0
        if name and 0 < now - ts <= 1800:   # ৩০ মিনিটের ভিতরের view হলেই গ্রহণযোগ্য
            q = _quality(label)
            return f"{name} ({q})"[:120] if q else name[:120]
    except Exception:
        pass
    return label


# ──────────────── 🆕 v4 — ভিউ-ম্যাচিং (পেজ-ভিউ অটো-কাউন্ট) ────────────────
def _view_count(nt: str, idx: dict) -> int:
    """একটা পোস্ট-টাইটেলের মোট ভিউ — অ্যাপে মুভির পেজ খুললেই 'view' ইভেন্ট
    গোনা হয় (প্লে-সিস্টেম বাদ)। idx = প্রথম শব্দ → [(স্বাভাবিক লেবেল, সংখ্যা)]
    — ০.১ vCPU-তে দ্রুত রাখার ইনডেক্স"""
    if not nt or len(nt) < 6:
        return 0
    cands = idx.get(nt.split(" ", 1)[0], [])
    if not cands:
        return 0
    n = 0
    pref = nt + " "
    for k, c in cands:
        if k == nt or k.startswith(pref):
            n += c          # হুবহু ম্যাচ + টাইটেলের পরে বাড়তি অংশ থাকলেও গণ্য
    return n


# ────────────────────────── অ্যাপ API ──────────────────────────

@stats_routes.post("/api/track")
async def api_track(request):
    try:
        d = await request.json()
        iid = str(d.get("id", "")).strip()[:64]
        event = str(d.get("event", "")).strip()[:24]
        if not iid or not event:
            return web.json_response({"ok": False}, status=400)
        label = str(d.get("label", "")).strip()[:120]
        model = str(d.get("model", "")).strip()[:48]
        ver = str(d.get("ver", "")).strip()[:16]
        now = time.time()
        extra = {}
        if event == "view" and label and not _looks_link(label):
            # 🎬 শেষ কোন মুভি/সিরিজের ডিটেইল খুলল — আসল নাম হলেই মনে রাখো
            extra = {"last_view": label[:120], "last_view_ts": now}
        await installs.update_one(
            {"_id": iid},
            {"$set": {"last": now, "model": model, "ver": ver, **extra},
             "$setOnInsert": {"first": now}},
            upsert=True,
        )
        if event == "watch_stop":   # 🎬 প্লে বন্ধ (v4.1 অ্যাপ) — "▶ দেখছে" স্টেট এখনই নামাও
            await installs.update_one({"_id": iid},
                                      {"$unset": {"last_play": "", "last_play_ts": ""}})
            return web.json_response({"ok": True})
        if event == "watch":   # 👀 প্লেয়ার-হার্টবিট (৪৫ সে) — গোনা হয় না, শুধু
            # "এই ফোন এখনো এই মুভিটা দেখছে" স্টেটটা সতেজ রাখে
            # 🎬 (প্যানেল-ফিক্স) হার্টবিটের কাঁচা লেবেল ('720p WEB-DL · 1.20 GB')
            #   আসল মুভির নাম মুছে দেয় — নাম-বিহীন লেবেল হলে আগের নামটাই রাখো,
            #   না থাকলে play/view-ইতিহাস থেকে রিজলভ করো
            if _has_name(label):
                wlabel = label
            else:
                prev = await installs.find_one({"_id": iid},
                                               {"last_play": 1, "last_play_ts": 1})
                keep = str((prev or {}).get("last_play") or "").strip()
                if _has_name(keep) and now - float((prev or {}).get("last_play_ts") or 0) <= 7200:
                    wlabel = keep   # ২ ঘণ্টার ভিতরের নাম-যুক্ত লেবেল — সেটাই থাক
                else:
                    wlabel = await _play_label(iid, label, now)   # view-ইতিহাস থেকে রিজলভ
            await installs.update_one({"_id": iid},
                                      {"$set": {"last_play": wlabel[:120], "last_play_ts": now}})
            return web.json_response({"ok": True})
        if event == "play":   # 🎬 প্লে-রিপোর্টে আসল মুভির নাম + কোয়ালিটি/EP বসিয়ে দাও
            label = await _play_label(iid, label, now)
            # 👀 (প্যানেল-ফিক্স) এই ইউজার এখন কী দেখছে — ইনস্টল-ডকেও মনে রাখো,
            # তাহলেই প্যানেলের "👀 কে কী দেখছে (লাইভ)" লিস্ট কাজ করবে
            await installs.update_one({"_id": iid},
                                      {"$set": {"last_play": label[:120], "last_play_ts": now}})
        if event not in ("beat", "watch", "watch_stop"):   # 💓 beat/watch/watch_stop জমা হয় না — শুধু 'last'/'last_play' সতেজ হয়
            # (আগে watch প্রতি ৪৫ সেকেন্ডে events-এ জমাত — Mongo-ব্লোটের আসল কারণ)
            await events.insert_one({"id": iid, "event": event, "label": label,
                                     "ver": ver, "ts": now})
        return web.json_response({"ok": True})
    except Exception:
        return web.json_response({"ok": False}, status=400)

@stats_routes.get("/api/live")
async def api_live(request):
    """🔴 লাইভ — কাউন্ট + 👀 কে কী দেখছে (প্যানেল প্রতি ১ মিনিটে নিজে নিজে আপডেট হয় এটা দিয়ে; রিফ্রেশে সাথে সাথে)"""
    if request.cookies.get(COOKIE) != TOKEN:
        return web.json_response({"live": 0})
    try:
        now = time.time()
        n = await installs.count_documents({"last": {"$gte": now - 60}})
        # 👀 লাইভ ইউজারদের হালকা প্রোফাইল — ফোনের মডেল + এই সেশনের শেষ প্লে/ভিউ।
        # 🔒 ইউজার-আইডি কখনোই প্যানেলে যায় না — শুধু মডেল, ভার্সন আর মুভির নাম।
        cur = installs.find({"last": {"$gte": now - 60}},
                            {"model": 1, "ver": 1, "last_play": 1, "last_play_ts": 1,
                             "last_view": 1, "last_view_ts": 1, "last": 1}
                            ).sort("last", -1).limit(30)
        users = []
        for u in await cur.to_list(30):
            users.append({
                "model": str(u.get("model") or ""),
                "ver": str(u.get("ver") or ""),
                "play": str(u.get("last_play") or ""),
                "play_ts": float(u.get("last_play_ts") or 0),
                "view": str(u.get("last_view") or ""),
                "view_ts": float(u.get("last_view_ts") or 0),
                "last": float(u.get("last") or 0),
            })
        # 🎬 স্ট্রিম-সার্ভারের আসল প্রমাণ — শেষ ২ মিনিটে যা সত্যিই স্ট্রিম হয়েছে
        try:
            from .stream_routes import recent_streams
            streams = [{"title": t, "ts": ts}
                       for t, ts in sorted(recent_streams(120), key=lambda x: -x[1])][:12]
        except Exception:
            streams = []
        return web.json_response({"live": n, "users": users, "streams": streams})
    except Exception:
        return web.json_response({"live": 0})

@stats_routes.get("/api/app/latest")
async def api_latest(request):
    try:
        doc = await appcfg.find_one({"_id": "update"})
        if not doc:
            return web.json_response({"code": 0})
        # 🛡 (v4.3) ভার্সন-সচেতন আপডেট-লিঙ্ক:
        #   নতুন অ্যাপ (৪.৩+) ?code= পাঠায় → সরাসরি APK (একই সাইনিং → ওভর-ইনস্টল ✓)
        #   পুরনো অ্যাপ (২.x–৪.২) প্যারাম পাঠায় না → গাইড-পেজ লিঙ্ক — ওরা APK-তে
        #   ট্যাপ করলে ভয়ংকর "App not installed"-এর বদলে বাংলা গাইড খুলবে
        #   (ভিন্ন-সাইনিং APK Android কখনোই ওভর-ইনস্টল করতে দেয় না — OS-লেভেল নিয়ম)
        url = str(doc.get("url", ""))
        if request.query.get("code") is None:
            try:
                base = request.url.origin()
            except Exception:
                base = ""
            if base:
                url = base + "/update-guide"
        return web.json_response({
            "code": int(doc.get("code", 0)),
            "name": str(doc.get("name", "")),
            "url": url,
            "msg": str(doc.get("msg", "")),
            "ts": float(doc.get("ts", 0)),   # 🆕 ঘোষণার সময় — প্রতিবার নতুন ঘোষণা = নতুন পিং
        })
    except Exception:
        return web.json_response({"code": 0})


@stats_routes.get("/api/app/ads-config")
async def api_ads_config(request):
    """💰 অ্যাপের রিমোট অ্যাড-কনফিগ — প্যানেলে বদলালেই রানিং অ্যাপে সাথে সাথে বসে যায়।
    v5.1.1: প্যানেলে অ্যাড-ডক না থাকলে আগে বিল্ট-ইন ৫+৫ লিংক অটো-সিড হয় —
    তাই অ্যাপ প্রথম কলেই প্যানেল-কন্ট্রোলড লিংক পায়। কিছুতেই আটকায় না —
    DB এরর হলে অ্যাপ তার বিল্ট-ইন ডিফল্ট (Config.kt) নিয়েই চলে।"""
    try:
        await _ensure_ads_seeded()
        doc = await appcfg.find_one({"_id": "ads"})
        if not doc:
            return web.json_response({"ok": True, "gate_enabled": True, "gate_seconds": 10,
                                      "cooldown_seconds": 120, "normal_links": [],
                                      "adult_links": [],
                                      "poster_ad_enabled": False, "poster_ad_every_n": 5,
                                      "open_mode": "inapp",
                                      "ts": 0})

        def _links(v) -> list:
            # v5.1: মালিকের নির্দেশ — আনলিমিটেড লিংক (যতগুলো চাও, ততগুলো; স্যানিটি-ক্যাপ ২০০)
            out = []
            for u in (v or []):
                u = str(u or "").strip()
                if u[:8] == "https://" or u[:7] == "http://":
                    if u not in out:
                        out.append(u[:300])
            return out[:200]

        try:
            gsec = max(5, min(60, int(doc.get("gate_seconds", 10) or 10)))
        except Exception:
            gsec = 10
        try:
            csec = max(30, min(3600, int(doc.get("cooldown_seconds", 120) or 120)))
        except Exception:
            csec = 120
        try:
            psec_n = max(2, min(50, int(doc.get("poster_ad_every_n", 5) or 5)))
        except Exception:
            psec_n = 5
        # 🛡 v6.2: মালিকের সুইচ — অ্যাড অ্যাপের মিনি-ব্রাউজারে ("inapp") না ফোনের ডিফল্ট
        # ব্রাউজারে ("browser") খুলবে; পুরনো ডকে ফিল্ড না থাকলে ডিফল্ট inapp
        om = str(doc.get("open_mode", "inapp") or "inapp")
        return web.json_response({
            "ok": True,
            "gate_enabled": bool(doc.get("gate_enabled", True)),
            "gate_seconds": gsec,
            "cooldown_seconds": csec,
            "normal_links": _links(doc.get("normal_links")),
            "adult_links": _links(doc.get("adult_links")),
            # v5.1: পোস্টার-ক্লিক অ্যাড (ডিফল্ট বন্ধ) — প্রতি N-তম পোস্টার-ক্লিকে একটা লিংক
            "poster_ad_enabled": bool(doc.get("poster_ad_enabled", False)),
            "poster_ad_every_n": psec_n,
            "open_mode": "browser" if om == "browser" else "inapp",
            "ts": float(doc.get("ts", 0)),
        })
    except Exception:
        return web.json_response({"ok": False})


@stats_routes.get("/api/app/pinned")
async def api_pinned(request):
    """📌 অ্যাপের হোমে "এখন সবাই দেখছে" রো — প্যানেলে পিন করা মুভি, pos অনুযায়ী সাজানো।
    পিন খালি/এরর হলেও ok:true + খালি লিস্ট যায় — অ্যাপ ওই রোটা দেখাবেই না, কিছুই আটকায় না।"""
    try:
        items = _pin_norm(await _pin_load())
    except Exception:
        items = []
    return web.json_response({"ok": True, "items": items})


# ────────────────────────── 🆕 আপডেট গাইড-পেজ (পুরনো-ভার্সন ইউজারদের জন্য) ──────────────────────────

_GUIDE_CSS = """
*{box-sizing:border-box}
body{background:#070A14;color:#E9EEFF;font-family:'Noto Sans Bengali','SolaimanLipi',sans-serif;margin:0;padding:28px 16px 50px;
background-image:radial-gradient(800px 460px at 85% -5%,rgba(124,108,255,.16),transparent 60%),radial-gradient(640px 400px at -5% 20%,rgba(0,229,160,.10),transparent 60%)}
.wrap{max-width:470px;margin:0 auto}
.badge{display:inline-block;background:linear-gradient(90deg,#00E5A0,#7C6CFF);color:#04121B;font-weight:700;font-size:13px;padding:4px 12px;border-radius:999px;margin-bottom:10px}
h1{font-size:22px;line-height:1.35;margin:0 0 6px}
.sub{color:#8B94B8;font-size:14px;margin:0 0 18px}
.why{background:linear-gradient(160deg,#151B33,#10142A);border:1px solid #2A3458;border-radius:14px;padding:14px 16px;font-size:14px;line-height:1.7;color:#C9D2F5;margin-bottom:18px}
.why b{color:#FFD666}
.step{background:linear-gradient(160deg,#151B33,#10142A);border:1px solid #232B4A;border-radius:14px;padding:16px;margin-bottom:14px}
.step h2{font-size:16px;margin:0 0 6px;color:#E9EEFF}
.step p{font-size:14px;color:#8B94B8;line-height:1.7;margin:0 0 12px}
.btn{display:block;text-align:center;text-decoration:none;font-weight:700;font-size:16px;padding:13px 16px;border-radius:12px}
.btn-del{background:#3A1622;color:#FF7A93;border:1px solid #6E2B3C}
.btn-apk{background:linear-gradient(90deg,#00E5A0,#7C6CFF);color:#04121B;font-size:17px}
.hint{font-size:12.5px;color:#69719A;line-height:1.65;margin:10px 0 0}
.foot{font-size:12.5px;color:#5A6288;text-align:center;margin-top:22px;line-height:1.7}
"""

_GUIDE_HTML = """<!DOCTYPE html>
<html lang="bn"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MovieBoxBD আপডেট গাইড</title>
<style>__GUIDE_CSS__</style></head>
<body><div class="wrap">
<span class="badge">🚀 অফিসিয়াল আপডেট</span>
<h1>MovieBoxBD __VER__ এসেছে! 🎉</h1>
<p class="sub">নতুন ফিচার, ফাস্ট স্ট্রিমিং আর নতুন সিকিউরিটি সিস্টেম।</p>

<div class="why">🔑 <b>একটা ছোট্ট বিষয়:</b> নতুন সিকিউরিটি সাইনিং সিস্টেমের জন্য এই <b>একবারই</b> পুরনোটা রিমুভ করে ইনস্টল করতে হবে। এরপর থেকে সব আপডেট অ্যাপের ভেতর থেকেই <b>এক ট্যাপে</b> হয়ে যাবে — আর কখনো এই ঝামেলা নেই! 💚</div>

<div class="step">
<h2>১️⃣ পুরনো MovieBoxBD রিমুভ করো</h2>
<p>নিচের বাটনে ট্যাপ করলেই ফোন রিমুভ-কনফার্মেশন দেখাবে — OK চাপো।</p>
<a class="btn btn-del" href="intent:#Intent;action=android.intent.action.DELETE;package=com.movieboxbd.app;S.browser_fallback_url=movieboxbd%3A%2F%2Fguide;end">🗑️ এক ট্যাপে রিমুভ</a>
<p class="hint">বাটন কাজ না করলে: ফোনের <b>সেটিংস → অ্যাপস → MovieBoxBD → আনইনস্টল</b></p>
</div>

<div class="step">
<h2>২️⃣ নতুন APK ডাউনলোড করো</h2>
<p>ডাউনলোড শেষে নোটিফিকেশন বা ডাউনলোড-লিস্ট থেকে ফাইলটায় ট্যাপ করো।</p>
<a class="btn btn-apk" href="__APK_URL__">⬇️ __VER__ ডাউনলোড করো</a>
</div>

<div class="step">
<h2>৩️⃣ ইনস্টল করে ওপেন করো ✅</h2>
<p>ইনস্টলার খুললে <b>Install</b> চাপো। "অজানা উৎস/Unknown sources" চাইলে <b>Allow</b> করো (একবারই)। ইনস্টল শেষে <b>Open</b> — ব্যস, নতুন ভার্সন রেডি! 🎬</p>
</div>

<p class="foot">এটি MovieBoxBD-এর অফিসিয়াল সার্ভারের পেজ।<br>শুধুমাত্র অ্যাপের আপডেট-নোটিফিকেশন/পপআপ থেকে আসা লিঙ্কেই বিশ্বাস করো।</p>
</div></body></html>"""


@stats_routes.get("/update-guide", allow_head=True)
async def update_guide(request):
    """🆕 পুরনো-ভার্সন ইউজাররা "আপডেট" ট্যাপ করলে ব্রাউজারে এই বাংলা গাইড খুলবে।
    APK-লিঙ্ক সবসময় প্যানেলের বর্তমান ঘোষণা থেকে নেয় — আলাদা কিছু করতে হবে না।"""
    try:
        doc = await appcfg.find_one({"_id": "update"})
    except Exception:
        doc = None
    apk = str(doc.get("url", "")).strip() if doc else ""
    ver = str(doc.get("name", "")).strip() if doc else ""
    if not apk:
        body = ('<div class="wrap"><span class="badge">MovieBoxBD</span>'
                '<h1>এই মুহূর্তে কোনো নতুন আপডেট নেই 🙂</h1>'
                '<p class="sub">নতুন ভার্সন এলে অ্যাপে নোটিফিকেশন পাবে। চালিয়ে যাও, মজে থেকো! 🎬</p></div>')
        html = ('<!DOCTYPE html><html lang="bn"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                '<title>MovieBoxBD</title><style>' + _GUIDE_CSS + '</style></head><body>' + body + '</body></html>')
    else:
        html = _GUIDE_HTML.replace("__GUIDE_CSS__", _GUIDE_CSS).replace("__APK_URL__", apk).replace("__VER__", ver or "নতুন ভার্সন")
    return web.Response(text=html, content_type="text/html", charset="utf-8")


# ────────────────────────── অ্যাডমিন UI ──────────────────────────

_CSS = """
*{box-sizing:border-box}
body{background:#070A14;color:#E9EEFF;font-family:'Noto Sans Bengali','SolaimanLipi',sans-serif;margin:0;padding:22px 18px 46px;
background-image:radial-gradient(900px 500px at 85% -5%,rgba(124,108,255,.15),transparent 60%),radial-gradient(700px 420px at -5% 22%,rgba(0,229,160,.09),transparent 60%)}
h1{font-size:23px;margin:0 0 4px;font-weight:700;background:linear-gradient(90deg,#00E5A0,#7C6CFF);-webkit-background-clip:text;background-clip:text;color:transparent}
.sub{color:#8B94B8;font-size:13px;margin-bottom:16px}
.sub b{color:#E9EEFF}
h2{font-size:16px;color:#E9EEFF;margin:28px 0 10px;padding-bottom:8px;position:relative}
h2:after{content:'';position:absolute;left:0;bottom:0;width:64px;height:3px;border-radius:2px;background:linear-gradient(90deg,#00E5A0,#7C6CFF)}
@keyframes fadeUp{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
.cards{display:flex;flex-wrap:wrap;gap:12px;margin-bottom:6px}
.card{background:linear-gradient(160deg,#151B33,#10142A);border:1px solid #232B4A;border-radius:14px;padding:16px 18px;min-width:150px;flex:1;position:relative;overflow:hidden;animation:fadeUp .5s ease both;transition:transform .25s ease,box-shadow .25s ease,border-color .25s ease}
.card:nth-child(2){animation-delay:.07s}.card:nth-child(3){animation-delay:.14s}.card:nth-child(4){animation-delay:.21s}
.card:hover{transform:translateY(-3px);box-shadow:0 12px 26px rgba(124,108,255,.18);border-color:#31406F}
.card .n{font-size:28px;font-weight:700;color:#8F7BFF}
.card .t{font-size:13px;color:#8B94B8;margin-top:3px}
.card.live .n{color:#FF5D7A}
.card.live:after{content:'';position:absolute;top:16px;right:16px;width:9px;height:9px;border-radius:50%;background:#FF3B5C;animation:pulse 1.6s ease infinite}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(255,59,92,.5)}70%{box-shadow:0 0 0 9px rgba(255,59,92,0)}100%{box-shadow:0 0 0 0 rgba(255,59,92,0)}}
table{width:100%;border-collapse:collapse;background:#11162A;border-radius:12px;overflow:hidden}
th,td{padding:9px 12px;text-align:left;font-size:14px;border-bottom:1px solid #1D2440}
th{color:#8B94B8;font-weight:600;background:#161C36;font-size:13px}
td.num{color:#8F7BFF;font-weight:700;font-size:15px;white-space:nowrap}
td.num.hot{color:#00E5A0}
td.num.mid{color:#FFC24B}
.scroll{max-height:500px;overflow:auto;border-radius:12px}
.bar{color:#00E5A0;letter-spacing:1px}
form{background:#11162A;border:1px solid #232B4A;border-radius:12px;padding:16px;max-width:640px}
form.inline{background:none;padding:0;max-width:none;display:inline;margin:0;border:none}
input,textarea,select{width:100%;background:#0B0F1F;border:1px solid #2A2F4F;color:#E9EEFF;border-radius:9px;padding:10px 12px;font-size:14px;margin:4px 0 12px;transition:border-color .2s,box-shadow .2s}
select option{background:#0B0F1F;color:#E9EEFF}
input:focus,textarea:focus{outline:none;border-color:#7C6CFF;box-shadow:0 0 0 3px rgba(124,108,255,.18)}
input.search{width:auto;max-width:300px;display:inline-block;margin:0;vertical-align:middle}
button{background:linear-gradient(135deg,#7C6CFF,#5A3FE0);color:#fff;border:0;border-radius:9px;padding:10px 18px;font-size:14px;cursor:pointer;font-family:inherit;transition:transform .2s ease,box-shadow .2s ease}
button:hover{transform:translateY(-1px);box-shadow:0 8px 18px rgba(124,108,255,.35)}
button.gray{background:#2A2F4F}
button.mini{background:#1B2340;color:#DCE3FF;border:1px solid #2C3763;border-radius:8px;padding:6px 12px;font-size:12px;cursor:pointer;margin:2px}
button.mini:hover{background:#26305A;transform:none;box-shadow:none}
.qchip{display:inline-block;background:#1B2340;border:1px solid #2C3763;border-radius:8px;padding:3px 9px;font-size:12px;color:#B8C4FF;margin:1px 4px 1px 0;white-space:nowrap}
.dim{color:#5A6284}
td.ttl{position:relative}
td.ttl b{font-size:14px}
.pid{color:#5A6284;font-size:11px;margin-top:2px}
tr.mrow{transition:background .2s ease}
tr.mrow:hover{background:rgba(124,108,255,.08)}
@keyframes grow{from{width:0}}
.wbar{height:12px;background:#1A2140;border-radius:6px;overflow:hidden;min-width:90px}
.wbar i{display:block;height:100%;background:linear-gradient(90deg,#00E5A0,#7C6CFF);animation:grow 1s ease both}
td.dwd{width:64px;color:#8B94B8}
.dbar{height:10px;background:#1A2140;border-radius:6px;overflow:hidden;min-width:60px}
.dbar i{display:block;height:100%;background:linear-gradient(90deg,#FFC24B,#FF5D7A);animation:grow .9s ease both}
.box{background:#11162A;border:1px solid #232B4A;border-radius:12px;padding:14px;font-size:14px;color:#8B94B8}
a{color:#00E5A0}
.cur{background:#11162A;border:1px solid #232B4A;border-radius:12px;padding:14px;margin-bottom:10px;font-size:14px;color:#8B94B8}
.loginbox{max-width:380px;margin:70px auto 0;text-align:center;background:#11162A;border:1px solid #232B4A;border-radius:16px;padding:32px 26px;animation:fadeUp .5s ease both;box-shadow:0 22px 55px rgba(0,0,0,.45)}
@media(max-width:640px){body{padding:14px 10px 40px}}
/* ── 📌 পিন করা মুভি (v5.4) ── */
.prow{display:flex;align-items:center;gap:8px;padding:8px 10px;border:1px solid #1A2138;border-radius:10px;background:#0B0F1F;margin-bottom:6px}
.prow .pform{display:flex;gap:6px;margin:0;padding:0;border:none;max-width:none;background:none;display:inline-flex}
.pidx{color:#FFD666;font-weight:700;min-width:30px;text-align:center}
.pnum{width:62px;margin:0;padding:7px 6px;text-align:center;font-weight:700}
.prow .ptitle{flex:1;font-size:13.5px;color:#E9EEFF;word-break:break-word;min-width:0}
.pbadge{display:inline-block;background:#3A2E10;color:#FFD666;border:1px solid #6B571F;border-radius:999px;padding:2px 9px;font-size:11px;font-weight:700;white-space:nowrap}
.pinbtn{background:linear-gradient(135deg,#FFC24B,#E8912D);color:#2B1B00;font-weight:700}
.pinbtn:hover{box-shadow:0 6px 14px rgba(255,194,75,.3)}
/* ── 📌 v5.4.1 পিন-মোডাল (প্রম্পট ব্লক হলেও কাজ করবে — পুরোটাই DOM) ── */
.pmwrap{display:none;position:fixed;inset:0;background:rgba(4,7,18,.72);z-index:99;align-items:center;justify-content:center;padding:16px}
.pmwrap.open{display:flex}
.pmbox{background:#11162A;border:1px solid #2A3358;border-radius:16px;padding:20px;width:100%;max-width:420px;box-shadow:0 24px 60px rgba(0,0,0,.5);animation:fadeUp .25s ease both}
.pmtitle{font-weight:700;font-size:15.5px;color:#E9EEFF;margin-bottom:6px;word-break:break-word}
.pmsub{font-size:13px;color:#8B94B8;margin-bottom:12px;word-break:break-word}
.pmnum{width:100%;margin:0 0 12px;padding:10px;text-align:center;font-size:18px;font-weight:700}
.pmrow{display:flex;gap:8px}
.pmrow .mini{flex:1;padding:10px;font-size:14px}
.pmcancel{background:#1A2140;color:#8B94B8}
/* ── 🆕 ফিক্স-প্যাক: সেকশন-ট্যাব বার (রেফারেন্স-প্যানেলের মতো — সব সেকশন আলাদা ট্যাবে) ── */
.ptabs{position:sticky;top:0;z-index:60;display:flex;gap:8px;overflow-x:auto;padding:10px 2px 12px;margin:0 -2px 6px;
background:linear-gradient(180deg,rgba(7,10,20,.97) 82%,rgba(7,10,20,0));scrollbar-width:none}
.ptabs::-webkit-scrollbar{display:none}
.ptab{white-space:nowrap;padding:9px 16px;border-radius:999px;border:1px solid #232B4A;background:#11162A;color:#B9C2E8;
font-size:14px;font-weight:600;cursor:pointer;user-select:none;transition:all .2s ease}
.ptab:hover{border-color:#31406F;color:#E9EEFF}
.ptab.on{background:linear-gradient(135deg,#2A64F6,#8F7BFF);color:#fff;border-color:transparent;box-shadow:0 4px 14px rgba(84,90,255,.35)}
.tabsec{min-width:0}
.tabnote{font-size:12.5px;color:#8B94B8;margin:-6px 0 10px}
"""


def _page(title: str, body: str) -> web.Response:
    return web.Response(text=f"""<!DOCTYPE html>
<html lang="bn"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Bengali:wght@400;600;700&display=swap" rel="stylesheet">
<title>{html.escape(title)}</title>
<style>{_CSS}</style></head><body>{body}</body></html>""", content_type="text/html")


ADMIN_JS = """
/* ═══ 🆕 ফিক্স-প্যাক: সেকশন-ট্যাব — সব সেকশন এক পেজে চাপা না থেকে আলাদা ট্যাবে ═══
   ⚡ ওভারভিউ | 🎬 মুভি | 📩 রিকোয়েস্ট | 💬 চ্যাট | 💰 অ্যাডস | 🚀 আপডেট
   বাছাই localStorage-এ মনে থাকে; অ্যাডমিন-অ্যাপের ড্যাশবোর্ড-ওয়েবভিউতেও একইভাবে চলে। */
function tabGo(k){
  var ok = false;
  document.querySelectorAll('.tabsec').forEach(function(s){
    var on = s.getAttribute('data-tab') === k;
    if (on) ok = true;
    s.style.display = on ? '' : 'none';
  });
  if (!ok){ k = 'ov'; document.querySelectorAll('.tabsec').forEach(function(s){
    s.style.display = (s.getAttribute('data-tab') === 'ov') ? '' : 'none'; }); }
  document.querySelectorAll('.ptab').forEach(function(b){
    b.classList.toggle('on', b.getAttribute('data-tab') === k); });
  try{ localStorage.setItem('mbx_tab', k); }catch(e){}
  return false;
}
function tabInit(){
  document.querySelectorAll('.ptab').forEach(function(b){
    b.addEventListener('click', function(){ tabGo(b.getAttribute('data-tab')); return false; });
  });
  var saved = 'ov';
  try{ saved = localStorage.getItem('mbx_tab') || 'ov'; }catch(e){}
  tabGo(saved);
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', tabInit); else tabInit();
(function(){
  function cu(el){
    var n = parseInt(el.getAttribute('data-n')||'0',10)||0;
    if(n<=0){ el.textContent='0'; return; }
    var t0=null, dur=900;
    function step(ts){
      if(t0===null) t0=ts;
      var p=Math.min(1,(ts-t0)/dur);
      el.textContent=Math.round(n*(1-Math.pow(1-p,3)));
      if(p<1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }
  document.querySelectorAll('.card .n[data-n]').forEach(cu);
})();
function mvFilter(q){
  q=(q||'').toLowerCase();
  document.querySelectorAll('#mvTable tbody.mgrp').forEach(function(g){
    var t=g.querySelector('td.ttl');
    g.style.display=(t && t.textContent.toLowerCase().indexOf(q)>-1)?'':'none';
  });
}
function mvSort(key){
  var tbl=document.getElementById('mvTable'); if(!tbl) return;
  var gs=[].slice.call(tbl.querySelectorAll('tbody.mgrp'));
  gs.sort(function(a,b){
    if(key==='views') return (parseInt(b.getAttribute('data-v'),10)||0)-(parseInt(a.getAttribute('data-v'),10)||0);
    return (b.getAttribute('data-d')||'').localeCompare(a.getAttribute('data-d')||'');
  });
  gs.forEach(function(g){ tbl.appendChild(g); });
}
/* 📌 পিন-মোডাল (v5.4.1) — প্রম্পট/কনফার্ম নেই, পুরোটাই DOM — তাই ব্রাউজার ব্লক করতে পারে না।
   Chrome ৯২+ ক্রস-ওরিজিন iframe-এ prompt()/confirm() চুপচাপ ব্লক করে — ওইজন্যেই পিন-বাটন
   আগে কাজ করত না; এখন এই মোডাল সব ব্রাউজারে/iframe-এও কাজ করবে। */
var pmMode = '', pmPid = '', pmTitleTxt = '', pmCat = '', pmIdx = '';
function pinAsk(el){
  pmMode = 'pin'; pmPid = el.getAttribute('data-pid') || ''; pmTitleTxt = el.getAttribute('data-title') || '';
  document.getElementById('pmTitle').textContent = '📌 পিন করো';
  document.getElementById('pmSub').textContent = pmTitleTxt + ' — কোন নাম্বারে বসাবে? (১–১০ · ওই নাম্বারে বসালে পরেরগুলো এক ঘর করে সরবে)';
  var n = document.getElementById('pmNum');
  n.style.display = ''; n.value = '1';
  document.getElementById('pmOk').textContent = '📌 পিন করো';
  document.getElementById('pmWrap').classList.add('open');
  setTimeout(function(){ try { n.focus(); n.select(); } catch(e){} }, 80);
  return false;
}
function unpinAsk(el){
  pmMode = 'unpin'; pmPid = el.getAttribute('data-pid') || ''; pmTitleTxt = el.getAttribute('data-title') || '';
  document.getElementById('pmTitle').textContent = '✕ পিন তুলে দেবে?';
  document.getElementById('pmSub').textContent = pmTitleTxt + ' — অ্যাপের হোম থেকেও উঠে যাবে';
  document.getElementById('pmNum').style.display = 'none';
  document.getElementById('pmOk').textContent = '✕ হ্যাঁ, তুলে দাও';
  document.getElementById('pmWrap').classList.add('open');
  return false;
}
function delAsk(el){
  pmMode = 'adsdel'; pmPid = ''; pmTitleTxt = '';
  pmCat = el.getAttribute('data-cat') || ''; pmIdx = el.getAttribute('data-idx') || '';
  document.getElementById('pmTitle').textContent = '✕ লিংকটা মুছে ফেলবে?';
  document.getElementById('pmSub').textContent = 'মুছলে অ্যাপের রোটেশন থেকেও বাদ যাবে — পুল খালি হলে অ্যাপের বিল্ট-ইন ডিফল্ট চলে';
  document.getElementById('pmNum').style.display = 'none';
  document.getElementById('pmOk').textContent = '✕ হ্যাঁ, মুছে দাও';
  document.getElementById('pmWrap').classList.add('open');
  return false;
}
function pmClose(){ document.getElementById('pmWrap').classList.remove('open'); return false; }
function pmOutside(e){ if (e.target && e.target.id === 'pmWrap') pmClose(); }
function pmGo(action, fields){
  var f = document.createElement('form');
  f.method = 'POST'; f.action = action; f.style.display = 'none';
  for (var k in fields){ var i = document.createElement('input'); i.type = 'hidden'; i.name = k; i.value = fields[k]; f.appendChild(i); }
  document.body.appendChild(f); f.submit();
}
function pmSubmit(){
  if (pmMode === 'pin'){
    var p = parseInt(document.getElementById('pmNum').value, 10);
    if (!(p >= 1 && p <= 10)){
      document.getElementById('pmSub').textContent = '⚠️ ১ থেকে ১০-এর মধ্যে নাম্বার দাও';
      return;
    }
    pmGo('/admin/pin/add', { pid: pmPid, title: pmTitleTxt, pos: String(p) });
  } else if (pmMode === 'unpin'){
    pmGo('/admin/pin/delete', { pid: pmPid });
  } else if (pmMode === 'adsdel'){
    pmGo('/admin/ads/delete', { cat: pmCat, idx: pmIdx });
  }
  pmClose();
}
document.addEventListener('keydown', function(e){
  var w = document.getElementById('pmWrap');
  if (!w || !w.classList.contains('open')) return;
  if (e.key === 'Enter'){ e.preventDefault(); pmSubmit(); }
  if (e.key === 'Escape'){ pmClose(); }
});
function escLive(s){ return String(s||'').replace(/[&<>"']/g, function(c){
  return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
async function liveTick() {
  try {
    const r = await fetch('/api/live');
    const j = await r.json();
    const el = document.getElementById('liveN');
    if (el && el.textContent !== String(j.live)) el.textContent = j.live;
    /* 👀 কে কী দেখছে (লাইভ) — কাউন্টের সাথে লিস্টও প্রতি ১ মিনিটে রিফ্রেশ */
    const box = document.getElementById('liveUsersBox');
    const lu = document.getElementById('liveUsers');
    if (!box || !lu) return;
    const us = j.users || [];
    if (!us.length) { box.style.display = 'none'; lu.innerHTML = ''; return; }
    const nowSec = Date.now() / 1000;
    box.style.display = '';
    let html = us.map(function(u){
      const secs = Math.max(0, Math.round(nowSec - (u.last || 0)));
      const ago = secs < 60 ? secs + ' সেকেন্ড আগে' : Math.round(secs / 60) + ' মিনিট আগে';
      let what;
      if (u.play && nowSec - (u.play_ts || 0) <= 1800)
        what = '<b style="color:#39D98A">▶ ' + escLive(u.play) + '</b>';
      else if (u.play && nowSec - (u.play_ts || 0) <= 10800)
        what = '<span style="color:#6B76A8">▶ ' + escLive(u.play) + ' (আগে প্লে)</span>';
      else if (u.view && nowSec - (u.view_ts || 0) <= 1800)
        what = '<span style="color:#8FA3FF">🔍 ' + escLive(u.view) + ' (দেখছে)</span>';
      else
        what = '<span style="color:#8B94B8">🏠 ব্রাউজ করছে</span>';
      const who = u.model ? escLive(u.model) : 'অজানা ফোন';
      const vv = u.ver ? ' <span style="color:#8B94B8">v' + escLive(u.ver) + '</span>' : '';
      return '<div style="padding:8px 0;border-top:1px solid #232845;font-size:14px">'
        + '<b>📱 ' + who + '</b>' + vv + ' — ' + what
        + '<span style="color:#8B94B8;float:right">' + ago + '</span></div>';
    }).join('');
    /* 🎬 স্ট্রিম-সার্ভারের সত্যিকারের প্লে-প্রমাণ — অ্যাপ-ভার্সন যা-ই হোক */
    const sts = j.streams || [];
    if (sts.length) {
      html += '<div style="margin-top:8px;font-weight:700;color:#39D98A">🎬 এখন স্ট্রিম হচ্ছে (সত্যিকারের প্লে)</div>';
      html += sts.map(function(st){
        const s2 = Math.max(0, Math.round(nowSec - (st.ts || 0)));
        const ag2 = s2 < 60 ? s2 + ' সেকেন্ড আগে পুল' : Math.round(s2 / 60) + ' মিনিট আগে পুল';
        return '<div style="padding:7px 0;border-top:1px solid #232845;font-size:14px">'
          + '<b style="color:#39D98A">▶ ' + escLive(st.title) + '</b>'
          + '<span style="color:#8B94B8;float:right">' + ag2 + '</span></div>';
      }).join('');
    }
    lu.innerHTML = html;
  } catch (e) {}
}
/* 🚀 পেজ খুললেই/রিফ্রেশ দিলেই সাথে সাথে প্রথম ফেচ — হার্টবিট থেকে টাটকা রেজাল্ট (১-৫ সেকেন্ডে) */
liveTick();
/* 👀 তারপর প্রতি ১ মিনিটে নিজে নিজে — লাইভ-উইন্ডো '১ মিনিট'-এর সাথে ম্যাচিং, তাতে কাউন্ট মিলবে;
   মাঝপথে নতুন কেউ জয়েন করলেও পরের টিকে চলে আসবে */
setInterval(liveTick, 60000);
"""


# ──────────────── 🆕 v4 — মুভি টেবিল (বাটন-মুক্ত, পেজ-ভিউ অটো-কাউন্ট) ────────────────
def _movies_html(vnorm, pins: list) -> str:
    """ব্লগের সব পোস্টের টেবিল — এডিট/লুকাও নেই,
    ভিউ = মুভির পেজ খুললেই অটোমেটিক গোনা হয় (আগের সিস্টেম)
    📌 v5.4: প্রতি সারিতে পিন-বাটন — চেপে ১–১০ নাম্বার দিলেই অ্যাপের হোমে পিন হয়ে যায়"""
    if not BLOG_URL:
        return ("<div class='box'>⚙️ ব্লগ-টেবিল চালু করতে Koyeb-এ "
                "<b style='color:#E9EEFF'>BLOG_URL</b> এনভায়রনমেন্ট ভ্যারিয়েবলে তোমার ব্লগের "
                "লিঙ্ক দাও (যেমন https://movieboxbd.blogspot.com) — তারপর সার্ভিস রিস্টার্ট। "
                "বাকি সব এখনই কাজ করছে।</div>")

    if not _blog_state["posts"]:
        if _blog_state["loading"] or not _blog_state["ts"]:
            return ("<div class='box'>⏳ ব্লগ থেকে সব পোস্ট আনা হচ্ছে… "
                    "২০-৩০ সেকেন্ড পর পেজটা একবার রিফ্রেশ করো।"
                    "<script>setTimeout(function(){location.reload()},25000)</script></div>")
        return (f"<div class='box'>⚠️ ব্লগ পড়া যায়নি: "
                f"{html.escape(_blog_state['err'] or 'কোনো পোস্ট পাওয়া যায়নি')} — "
                f"BLOG_URL ঠিক আছে কিনা দেখো। <a href='/admin?refresh=1'>আবার চেষ্টা</a></div>")

    # 🚀 ইনডেক্স: প্রথম শব্দ → লেবেল-তালিকা (৩০০০ পোস্টেও দ্রুত থাকে)
    idx = {}
    for k, c in vnorm.items():
        idx.setdefault(k.split(" ", 1)[0], []).append((k, c))

    # 📌 পিন করা pid → pos (টেবিলে ব্যাজ দেখাতে)
    pin_by_pid = {}
    for it in pins:
        try:
            pin_by_pid[str(it.get("pid", ""))] = int(it.get("pos", 0) or 0)
        except Exception:
            pass

    groups = []
    for p in _blog_state["posts"]:
        title = p["title"]
        pub = html.escape(p["pub"] or "—")
        nt = _norm(title)
        tot = _view_count(nt, idx)
        fb = _title_quality(title)
        qcell = (f"<span class='qchip'>{html.escape(fb)}</span>"
                 if fb != "—" else "<span class='dim'>—</span>")
        cat = " · ".join(p["labels"][:2]) if p["labels"] else "—"
        cat = html.escape(cat)
        t_show = html.escape(title[:90] + ("…" if len(title) > 90 else ""))

        # 📌 পিন-সেল: পিন থাকলে গোল্ড ব্যাজ + নাম্বার-বদলানো বাটন + তুলার ✕; না থাকলে শুধু 📌
        is_pinned = p["pid"] in pin_by_pid
        badge = (f"<span class='pbadge'>📌 #{pin_by_pid[p['pid']]}</span>" if is_pinned else "")
        # 📌 v5.4.1: ✕ বাটনে confirm() নেই — DOM-মোডাল (ব্রাউজার-ব্লক-প্রুফ)
        unpin = (f"<button class='delbtn' data-pid='{html.escape(p['pid'], quote=True)}' "
                 f"data-title='{html.escape(title, quote=True)}' onclick='return unpinAsk(this)' "
                 f"title='পিন তুলো'>✕</button>"
                 if is_pinned else "")
        pincell = (f"<td style='white-space:nowrap'>"
                   f"<div style='display:flex;align-items:center;gap:4px'>"
                   f"<button class='mini pinbtn' data-pid='{html.escape(p['pid'], quote=True)}' "
                   f"data-title='{html.escape(title, quote=True)}' onclick='return pinAsk(this)'>📌 পিন</button>"
                   f"{badge}{unpin}</div></td>")

        vcls = "num hot" if tot >= 100 else ("num mid" if tot >= 20 else "num")
        groups.append(
            f"<tbody class='mgrp' data-v='{tot}' data-d='{pub}'>"
            f"<tr class='mrow'>"
            f"<td class='ttl'><b>{t_show}</b>"
            f"<div class='pid'>ID: {html.escape(p['pid'][:12])}… · {pub}</div></td>"
            f"<td>{qcell}</td>"
            f"<td>{cat}</td>"
            f"<td class='{vcls}'>{tot}</td>"
            f"{pincell}"
            f"</tr></tbody>"
        )

    stale_note = " · <i>তালিকা ফ্রেশ হচ্ছে, একটু পর রিলোড করলে নতুন পোস্ট দেখা যাবে</i>" \
        if (_blog_state["loading"] or _blog_state["stale"]) else ""
    head = (
        f"<div class='sub'>মোট <b>{len(_blog_state['posts'])}</b>টি পোস্ট · নতুনগুলো সবার উপরে · "
        f"ভিউ = মুভির <b style='color:#00E5A0'>পেজ/ডিটেইল খুললেই অটোমেটিক</b> গোনা হয় (গত ৩০ দিন)"
        f"{stale_note} · "
        f"📌 বাটনে চাপলে নাম্বার জিজ্ঞেস করবে — ১–১০ দিলেই অ্যাপে পিন · "
        f"<a href='/admin?refresh=1'>🔄 ফ্রেশ করো</a></div>"
        f"<div style='display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:8px'>"
        f"<input class='search' id='mvSearch' type='search' placeholder='🔍 Search movie…' "
        f"onkeyup='mvFilter(this.value)' autocomplete='off'>"
        f"<button class='mini' onclick='mvSort(&quot;date&quot;)'>🆕 নতুন আগে</button>"
        f"<button class='mini' onclick='mvSort(&quot;views&quot;)'>🔥 বেশি ভিউ আগে</button>"
        f"</div>"
        f"<div class='scroll'><table id='mvTable'><thead><tr>"
        f"<th>টাইটেল</th><th>কোয়ালিটি</th><th>ক্যাটাগরি</th><th>ভিউ (৩০ দিন)</th>"
        f"<th style='width:96px'>📌 পিন</th>"
        f"</tr></thead>{''.join(groups)}</table></div>"
    )
    return head


# ──────────────── 📌 v5.4 — পিন-ম্যানেজার বক্স (মুভি টেবিলের উপরে) ────────────────
def _pinned_html(pins: list) -> str:
    """প্যানেলের 'এখন সবাই দেখছে' পিন-ম্যানেজার — নাম্বার বদলানো + পিন তোলা এখান থেকেই"""
    if not pins:
        return ("<div class='box'>📌 এখনো কোনো মুভি পিন করা নেই। নিচের মুভি টেবিলে যে মুভিটা "
                "অ্যাপের হোমে দেখাতে চান তার ডানের <b style='color:#FFD666'>📌 পিন</b> বাটনে চাপ দিন — "
                "১–১০ নাম্বার লিখে দিলেই অ্যাপের হোমে সেই নাম্বারে বসে যাবে।</div>")
    rows = []
    for it in pins:
        pid_e = html.escape(str(it.get("pid", "")), quote=True)
        title_e = html.escape(str(it.get("title", "")))
        title_attr = html.escape(str(it.get("title", "")), quote=True)
        pos = str(it.get("pos", "?"))
        rows.append(
            f"<div class='prow'>"
            f"<span class='pidx'>#{pos}</span>"
            f"<form method='post' action='/admin/pin/pos' class='pform'>"
            f"<input type='hidden' name='pid' value='{pid_e}'>"
            f"<input type='number' name='pos' value='{pos}' min='1' max='10' class='pnum' title='নতুন নাম্বার'>"
            f"<button type='submit' class='mini' title='নাম্বার সেভ করো'>💾</button></form>"
            f"<div class='ptitle'>{title_e}</div>"
            f"<button class='delbtn' data-pid='{pid_e}' data-title='{title_attr}' "
            f"onclick='return unpinAsk(this)' title='পিন তুলো'>✕</button>"
            f"</div>"
        )
    return "".join(rows)


# ──────────────── 📌 v5.4.1 — পিন-মোডাল HTML (admin পেজের body-তে একবারই বসে) ────────────────
PIN_MODAL_HTML = """
<div class="pmwrap" id="pmWrap" onclick="pmOutside(event)">
  <div class="pmbox">
    <div class="pmtitle" id="pmTitle"></div>
    <div class="pmsub" id="pmSub"></div>
    <input class="pmnum" id="pmNum" type="number" min="1" max="10" value="1" inputmode="numeric">
    <div class="pmrow">
      <button class="mini pinbtn" id="pmOk" type="button" onclick="pmSubmit()">📌 পিন করো</button>
      <button class="mini pmcancel" type="button" onclick="return pmClose()">বাতিল</button>
    </div>
  </div>
</div>
"""


# ──────────────── 🎬💬 v6.0 — Movie Request + Admin Chat (প্যানেলে নতুন দুই সেকশন) ────────────────
# ইউজারের মুভি-অনুরোধ আর Messenger-স্টাইল চ্যাট — প্যানেল নিজে ৬-৮ সেকেন্ড পরপর
# টাটকা লিস্ট টানে (/admin/api/requests, /admin/api/chats)। অ্যাডমিন APK-ও এই একই
# API ব্যবহার করে — ওয়েবসাইট আর APK দুই জায়গা থেকেই পুরো কন্ট্রোল।

_REQCHAT_CSS = """
<style>
/* ── 🎬 Movie Request ── */
.rbar{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:8px}
.rchip{background:#1B2340;border:1px solid #2C3763;border-radius:999px;padding:5px 14px;font-size:12.5px;color:#B8C4FF;cursor:pointer}
.rchip.on{background:linear-gradient(135deg,#7C6CFF,#5A3FE0);color:#fff;border-color:#7C6CFF;font-weight:700}
.rrow{display:flex;align-items:center;gap:10px;padding:10px 12px;border:1px solid #1A2138;border-radius:10px;background:#0B0F1F;margin-bottom:6px;flex-wrap:wrap}
.rwho{font-weight:700;color:#E9EEFF;font-size:14px}
.rwho:before{content:'👤 '}
.rmv{flex:1;min-width:150px;font-size:14px;color:#C9D2F5;word-break:break-word}
.rmv b{color:#8F7BFF}
.ryear{color:#8B94B8;font-size:12.5px;white-space:nowrap}
.rtime{color:#5A6284;font-size:11.5px;white-space:nowrap}
.rbadge{border-radius:999px;padding:2px 10px;font-size:11.5px;font-weight:700;white-space:nowrap}
.rb-pend{background:#332711;color:#FFC24B;border:1px solid #6B571F}
.rb-done{background:#0E352B;color:#00E5A0;border:1px solid #1D5B4B}
.rb-auto{background:#0E2B35;color:#39D9E5;border:1px solid #1D5B4B}
.rbtn{border:0;border-radius:8px;padding:6px 12px;font-size:12px;cursor:pointer;font-family:inherit;font-weight:700}
.rbtn.done{background:#12513F;color:#00E5A0}
.rbtn.undo{background:#2A2F4F;color:#B8C4FF}
.rbtn.del{background:#3A1622;color:#FF7A93}
.rbtn:hover{filter:brightness(1.15)}
/* ── 💬 অ্যাডমিন চ্যাট ── */
.chatwrap{display:flex;gap:10px;align-items:stretch}
.clist{width:300px;min-width:230px;border:1px solid #232B4A;border-radius:12px;background:#11162A;overflow-y:auto;max-height:560px}
.crow{display:flex;align-items:center;gap:9px;padding:11px 12px;border-bottom:1px solid #1A2138;cursor:pointer}
.crow:hover,.crow.on{background:rgba(124,108,255,.12)}
.cavatar{width:38px;height:38px;border-radius:50%;background:linear-gradient(135deg,#7C6CFF,#5A3FE0);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:15px;flex-shrink:0}
.cmeta{flex:1;min-width:0}
.cname{font-weight:700;font-size:14px;color:#E9EEFF;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.clast{font-size:12px;color:#8B94B8;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cbadge{background:linear-gradient(135deg,#FF5D7A,#C23652);color:#fff;border-radius:999px;min-width:20px;height:20px;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;padding:0 6px}
.cbadge.hidden{display:none}
.cinbox{flex:1;min-width:0;border:1px solid #232B4A;border-radius:12px;background:#11162A;display:flex;flex-direction:column;max-height:560px}
.cinboxhead{padding:10px 14px;border-bottom:1px solid #1A2138;font-weight:700;color:#E9EEFF;display:flex;align-items:center;gap:8px}
.cmsgs{flex:1;overflow-y:auto;padding:12px;display:flex;flex-direction:column;gap:8px}
.cmsg{max-width:78%;padding:8px 12px;border-radius:14px;font-size:14px;line-height:1.5;word-break:break-word}
.cmsg.u{align-self:flex-start;background:#1B2340;color:#E9EEFF;border-bottom-left-radius:4px}
.cmsg.a{align-self:flex-end;background:linear-gradient(135deg,#7C6CFF,#5A3FE0);color:#fff;border-bottom-right-radius:4px}
.cmsg .ct{font-size:10.5px;opacity:.75;margin-top:3px;display:block}
.cmsg img{max-width:100%;border-radius:10px;display:block;margin:4px 0}
.cmsg audio{width:220px;max-width:100%;height:36px;margin:4px 0}
.cmsg a{color:#9BF6C8;word-break:break-all}
.cmsg.a a{color:#FFE08A}
.cempty{margin:auto;text-align:center;color:#5A6288;font-size:14px;padding:30px}
.ccomp{display:flex;gap:6px;padding:10px;border-top:1px solid #1A2138;align-items:center}
.ccomp input[type=text]{flex:1;margin:0}
.cicon{width:40px;height:40px;border-radius:10px;border:1px solid #2C3763;background:#0B0F1F;color:#B8C4FF;font-size:17px;cursor:pointer;display:flex;align-items:center;justify-content:center;flex-shrink:0}
.cicon.rec{background:#3A1622;color:#FF7A93;border-color:#6E2B3C;animation:pulse 1.2s ease infinite}
.csend{background:linear-gradient(135deg,#00E5A0,#7C6CFF);color:#04121B;border:0;border-radius:10px;width:44px;height:40px;font-size:16px;cursor:pointer;font-weight:700}
/* ── 🆕 ফিক্স-প্যাক: রিকোয়েস্ট-রিপ্লাই মোড + ভয়েস-দৈর্ঘ্য ── */
.rbtn.reply{background:#1E2B5C;color:#8FB2FF}
.rqband{background:#0E2B35;border:1px solid #1D5B4B;color:#39D9E5;font-size:12.5px;font-weight:700;padding:8px 12px;border-radius:10px;margin:0 0 8px;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.rhead{font-size:11.5px;font-weight:700;color:#FFD666;margin:0 0 4px;border-left:3px solid #FFD666;padding-left:6px}
.vdur{font-size:11px;opacity:.85;margin-left:2px}
@media(max-width:760px){
  .chatwrap{flex-direction:column}
  .clist{width:100%;max-height:240px}
  .cinbox{min-height:420px}
}
</style>
"""

_REQCHAT_JS = """
/* ═══ 🎬 Movie Request + 💬 অ্যাডমিন চ্যাট (v6.0) ═══ */
var rqFilter = 'all', rqQ = '';
var curChat = '', chatAfter = 0, chatTimer = null, mediaRec = null, recChunks = [];
/* 🆕 ফিক্স-প্যাক: রিকোয়েস্ট থেকে রিপ্লাই — reqReplyFor = মুভির নাম;
   চালু থাকলে এই ইউজারকে পাঠানো প্রতিটা মেসেজ "আপনার রিকোয়েস্ট মুভির আপডেট" হেডলাইনে যাবে।
   recStartAt = ভয়েস রেকর্ডিং শুরুর সময় — থামলে দৈর্ঘ্য (দ্বিতীয়ে) মেপে dur ফিল্ডে যায়। */
var reqReplyFor = '';
var recStartAt = 0;
function vdurF(s){
  s = parseInt(s||0,10); if (!(s>0)) return '';
  var m = Math.floor(s/60), r = s%60;
  return m + ':' + (r<10?'0':'') + r;
}
function escH(s){ return String(s||'').replace(/[&<>"']/g, function(c){
  return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
function agoF(ts){
  var s = Math.max(0, Math.round(Date.now()/1000 - ts));
  if (s < 60) return 'এইমাত্র';
  if (s < 3600) return Math.round(s/60) + ' মিনিট আগে';
  if (s < 86400) return Math.round(s/3600) + ' ঘণ্টা আগে';
  return Math.round(s/86400) + ' দিন আগে';
}
function linkify(s){
  return escH(s).replace(/(https?:\\/\\/[^\\s<]+)/g, function(u){
    return '<a href="' + u + '" target="_blank" rel="noopener">' + u + '</a>'; });
}
function rAct(id, action, btn){
  if (btn){ btn.disabled = true; btn.textContent = '…'; }
  fetch('/admin/api/requests/act', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({id:id, action:action})}).then(function(){ reqTick(); });
  return false;
}
function rqSetFilter(f, el){
  rqFilter = f;
  document.querySelectorAll('.rchip[data-f]').forEach(function(c){ c.classList.remove('on'); });
  el.classList.add('on'); reqTick(); return false;
}
function rqSearch(v){ rqQ = (v||'').toLowerCase(); reqTick(); }
function reqTick(){
  fetch('/admin/api/requests').then(function(r){ return r.json(); }).then(function(j){
    var box = document.getElementById('reqList'); if (!box) return;
    var items = (j.items || []).filter(function(it){
      if (rqFilter === 'pend' && it.status !== 'pending') return false;
      if (rqFilter === 'done' && it.status !== 'done') return false;
      if (rqQ && (it.name + ' ' + it.movie).toLowerCase().indexOf(rqQ) < 0) return false;
      return true;
    });
    if (!items.length){
      box.innerHTML = '<div class="cempty">📭 এই মুহূর্তে কোনো রিকোয়েস্ট নেই</div>';
      document.getElementById('reqCount').textContent = '0';
      return;
    }
    var pend = (j.items || []).filter(function(i){ return i.status === 'pending'; }).length;
    document.getElementById('reqCount').textContent = (j.items || []).length +
      (pend ? ' · ⏳ ' + pend + ' পেন্ডিং' : '');
    box.innerHTML = items.map(function(it){
      var st = it.status === 'done'
        ? '<span class="rbadge rb-done">✅ হয়ে গেছে</span>' +
          (it.auto ? '<span class="rbadge rb-auto">🤖 অটো-ম্যাচ</span>' : '')
        : '<span class="rbadge rb-pend">⏳ চলমান</span>';
      var mv = it.status === 'done' && it.movie_title ? it.movie_title : it.movie;
      return '<div class="rrow">'
        + '<span class="rwho">' + escH(it.name) + '</span>'
        + '<span class="rmv"><b>🎬 ' + escH(mv) + '</b>'
        + (it.status === 'done' && it.movie_title && it.movie_title !== it.movie
            ? '<span style="color:#5A6288"> (অনুরোধ: ' + escH(it.movie) + ')</span>' : '')
        + '</span>'
        + (it.year ? '<span class="ryear">📅 ' + escH(it.year) + '</span>' : '')
        + st
        + '<span class="rtime">' + agoF(it.ts) + '</span>'
        + (it.status === 'done'
            ? '<button class="rbtn undo" onclick="return rAct(\\'' + it.id + '\\',\\'pending\\',this)">↩ আবার চালু</button>'
            : '<button class="rbtn done" onclick="return rAct(\\'' + it.id + '\\',\\'done\\',this)">✅ হয়ে গেছে</button>')
        + '<button class="rbtn del" onclick="return rAct(\\'' + it.id + '\\',\\'delete\\',this)">🗑</button>'
        /* 🆕 ফিক্স-প্যাক: ✉ রিপ্লাই — রিকোয়েস্টের পাশেই উত্তর; ইউজারের চ্যাটে
           "আপনার রিকোয়েস্ট মুভির আপডেট" হেডলাইনসহ যাবে (হঠাৎ-মেসেজ কনফিউশন শেষ) */
        + '<button class="rbtn reply" onclick="return reqReply(\\'' + escH(it.name).replace(/'/g,'&#39;') + '\\',\\'' + escH(mv).replace(/'/g,'&#39;') + '\\')">✉ রিপ্লাই</button>'
        + '</div>';
    }).join('');
  }).catch(function(){});
}
/* ── 💬 চ্যাট ── */
function chatTick(){
  fetch('/admin/api/chats').then(function(r){ return r.json(); }).then(function(j){
    var box = document.getElementById('chatList'); if (!box) return;
    var items = j.items || [];
    if (!items.length){
      box.innerHTML = '<div class="cempty">💬 এখনো কেউ চ্যাট করেনি</div>'; return;
    }
    box.innerHTML = items.map(function(c){
      var av = escH((c.name || '?').trim().charAt(0).toUpperCase() || '?');
      var lastTxt = c.last && c.last.t === 'text' ? c.last.x
        : (c.last && c.last.t === 'img' ? '📷 ছবি'
          : (c.last && c.last.t === 'voice'
            ? /* 🆕 ভয়েসে দৈর্ঘ্যও */ ('🎤 ' + (vdurF(c.last.d) || 'ভয়েস')) : ''));
      var who = c.last && c.last.f === 'u' ? '' : 'আপনি: ';
      return '<div class="crow' + (curChat === c.name ? ' on' : '') + '" data-name="' + escH(c.name).replace(/'/g,'&#39;') + '" onclick="return chatOpen(this,\\'' +
        escH(c.name).replace(/'/g, '&#39;') + '\\')">'
        + '<div class="cavatar">' + av + '</div>'
        + '<div class="cmeta"><div class="cname">' + escH(c.name) + '</div>'
        + '<div class="clast">' + who + linkify(lastTxt) + '</div></div>'
        + (c.unread ? '<span class="cbadge">' + c.unread + '</span>' : '<span class="cbadge hidden"></span>')
        + '</div>';
    }).join('');
  }).catch(function(){});
}
/* 🆕 ফিক্স-প্যাক: রিকোয়েস্ট থেকে রিপ্লাই — চ্যাট-ট্যাবে গিয়ে ওই ইউজারের ইনবক্স খুলবে,
   রিপ্লাই-মোড চালু (হেডলাইনসহ মেসেজ যাবে) */
function reqReply(name, movie){
  reqReplyFor = movie || '';
  var row = null;
  document.querySelectorAll('.crow').forEach(function(r){
    if (r.getAttribute('data-name') === name) row = r; });
  tabGo('ch');
  chatOpen(row, name);
  return false;
}
function reqReplyOff(){
  reqReplyFor = '';
  var b = document.getElementById('rqBand'); if (b) b.remove();
  return false;
}
function chatOpen(el, name){
  curChat = name; chatAfter = 0;
  document.querySelectorAll('.crow').forEach(function(r){ r.classList.remove('on'); });
  if (el) el.classList.add('on');
  var box = document.getElementById('chatBox');
  box.innerHTML = '<div class="cinbox"><div class="cinboxhead">💬 ' + escH(name) +
    '<button class="rbtn del" style="margin-left:auto" onclick="return chatClose()">✕ বন্ধ</button></div>' +
    /* 🆕 রিপ্লাই-মোড চালু থাকলে ব্যানার */
    (reqReplyFor ? '<div class="rqband" id="rqBand">🎬 রিপ্লাই মোড — "' + escH(reqReplyFor) +
      '"-এর আপডেট-হেডলাইনে যাবে <button class="rbtn del" style="margin-left:auto" onclick="return reqReplyOff()">মোড বন্ধ</button></div>' : '') +
    '<div class="cmsgs" id="cmsgs"><div class="cempty">লোড হচ্ছে…</div></div>' +
    '<div class="ccomp">' +
    '<input type="file" id="cImg" accept="image/*" style="display:none" onchange="chatFile(this)">' +
    '<input type="file" id="cRec" accept="audio/*" style="display:none" onchange="chatFile(this)">' +
    '<button class="cicon" title="ছবি/স্ক্রিনশট পাঠাও" onclick="document.getElementById(\\'cImg\\').click()">📷</button>' +
    '<button class="cicon" id="recBtn" title="ভয়েস রেকর্ড" onclick="return recToggle()">🎤</button>' +
    '<input type="text" id="cText" placeholder="মেসেজ লিখো…" onkeydown="if(event.key===\\'Enter\\')chatSend()">' +
    '<button class="csend" onclick="return chatSend()">➤</button></div></div>';
  if (chatTimer) clearInterval(chatTimer);
  chatPoll();
  chatTimer = setInterval(chatPoll, 4000);
  return false;
}
function chatClose(){
  curChat = ''; if (chatTimer) clearInterval(chatTimer);
  document.getElementById('chatBox').innerHTML =
    '<div class="cempty">👇 বাঁ দিক থেকে কারো নামে ক্লিক করে চ্যাট খোলো</div>';
  return false;
}
function chatPoll(){
  if (!curChat) return;
  fetch('/admin/api/chat/messages?after=' + chatAfter + '&name=' + encodeURIComponent(curChat))
  .then(function(r){ return r.json(); }).then(function(j){
    var ms = j.msgs || []; if (!ms.length) return;
    var box = document.getElementById('cmsgs'); if (!box) return;
    var hadEmpty = box.querySelector('.cempty'); if (hadEmpty) box.innerHTML = '';
    var scrolled = box.scrollHeight - box.scrollTop - box.clientHeight < 60;
    ms.forEach(function(m){
      var el = document.createElement('div');
      el.className = 'cmsg ' + (m.f === 'a' ? 'a' : 'u');
      var inner = '';
      /* 🆕 রিকোয়েস্ট-রিপ্লাই হেডলাইন — মেসেজের উপরেই ছোট হেড-লাইন */
      if (m.rh) inner += '<div class="rhead">🎬 আপনার রিকোয়েস্ট মুভির আপডেট — ' + escH(m.rh) + '</div>';
      if (m.t === 'img' && m.m) inner += '<img src="/media/' + m.m + '" loading="lazy">';
      if (m.t === 'voice' && m.m) inner += '<audio controls preload="none" src="/media/' + m.m + '"></audio>' +
        (m.d ? '<span class="vdur">⏱ ' + vdurF(m.d) + '</span>' : '');
      if (m.x) inner += linkify(m.x);
      inner += '<span class="ct">' + (m.f === 'a' ? 'আপনি · ' : '') + agoF(m.ts) + '</span>';
      el.innerHTML = inner;
      box.appendChild(el);
      chatAfter = Math.max(chatAfter, m.ts);
    });
    if (scrolled || true) box.scrollTop = box.scrollHeight;
  }).catch(function(){});
}
function chatSend(){
  if (!curChat) return false;
  var t = document.getElementById('cText'); if (!t) return false;
  var v = (t.value || '').trim(); if (!v) return false;
  t.value = '';
  /* 🆕 রিপ্লাই-মোড চালু থাকলে rh যাবে — ইউজারের অ্যাপে হেডলাইনসহ দেখাবে */
  fetch('/admin/api/chat/send', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({name: curChat, text: v, rh: reqReplyFor})}).then(function(){ chatPoll(); chatTick(); });
  return false;
}
function chatFile(inp){
  if (!curChat || !inp.files || !inp.files[0]) return false;
  var fd = new FormData();
  fd.append('name', curChat);
  if (reqReplyFor) fd.append('rh', reqReplyFor);
  if (inp.id === 'cImg') fd.append('image', inp.files[0]); else fd.append('voice', inp.files[0]);
  inp.value = '';
  fetch('/admin/api/chat/send', {method:'POST', body: fd}).then(function(){ chatPoll(); chatTick(); });
  return false;
}
function recToggle(){
  var btn = document.getElementById('recBtn'); if (!btn) return false;
  if (mediaRec){ mediaRec.stop(); return false; }
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia){
    btn.title = 'এই ব্রাউজারে রেকর্ড নেই — 🎤 ছাড়া ফাইল বসানো যায় (cRec)'; return false;
  }
  navigator.mediaDevices.getUserMedia({audio: true}).then(function(st){
    mediaRec = new MediaRecorder(st);
    recChunks = [];
    recStartAt = Date.now();   /* 🆕 দৈর্ঘ্য-মাপা শুরু */
    mediaRec.ondataavailable = function(e){ if (e.data.size) recChunks.push(e.data); };
    mediaRec.onstop = function(){
      st.getTracks().forEach(function(tr){ tr.stop(); });
      btn.classList.remove('rec'); btn.textContent = '🎤';
      var blob = new Blob(recChunks, {type: mediaRec.mimeType || 'audio/webm'});
      if (curChat){
        var fd = new FormData(); fd.append('name', curChat); fd.append('voice', blob, 'voice.webm');
        /* 🆕 ভয়েসের দৈর্ঘ্য (সেকেন্ড) + রিপ্লাই-হেডলাইন — বাবলে ⏱ 0:12 দেখাবে */
        var recSec = Math.max(1, Math.round((Date.now() - recStartAt) / 1000));
        fd.append('dur', String(recSec));
        if (reqReplyFor) fd.append('rh', reqReplyFor);
        fetch('/admin/api/chat/send', {method:'POST', body: fd}).then(function(){ chatPoll(); chatTick(); });
      }
      mediaRec = null;
    };
    mediaRec.start();
    btn.classList.add('rec'); btn.textContent = '⏹';
  }).catch(function(){});
  return false;
}
reqTick(); chatTick();
setInterval(function(){ reqTick(); chatTick(); }, 8000);
"""

_REQ_HTML = (
    _REQCHAT_CSS
    + """
<h2 id="mreq">🎬 Movie Request — ইউজারদের মুভির অনুরোধ <span class="dim" id="reqCount" style="font-size:13px"></span></h2>
<div class="sub">ইউজার অ্যাপে নাম + মুভির নাম + সাল দিয়ে অনুরোধ করলে এখানে চলে আসে ·
ব্লগে মিলে-যাওয়া মুভি আপলোড হলে <b style="color:#39D9E5">🤖 অটো-ম্যাচ</b> হয়ে ইউজারের অ্যাপে
নোটিফিকেশন চলে যায় (পোস্টারসহ) · চাইলে নিজে ✅ মার্ক / ↩ আন্ডু / 🗑 মুছতে পারেন। লিস্ট ৮ সেকেন্ড পরপর টাটকা হয়।
<b style="color:#8FB2FF">✉ রিপ্লাই</b> চাপলে সরাসরি ওই ইউজারের চ্যাট খুলবে — উত্তর যাবে
"আপনার রিকোয়েস্ট মুভির আপডেট" হেডলাইনসহ (ইউজার বুঝবে কোন রিকোয়েস্টের উত্তর)।</div>
<div class="rbar">
  <span class="rchip on" data-f="all" onclick="return rqSetFilter('all',this)">সব</span>
  <span class="rchip" data-f="pend" onclick="return rqSetFilter('pend',this)">⏳ চলমান</span>
  <span class="rchip" data-f="done" onclick="return rqSetFilter('done',this)">✅ হয়ে গেছে</span>
  <input class="search" type="search" placeholder="🔍 নাম / মুভি খোঁজো…" oninput="rqSearch(this.value)" autocomplete="off">
</div>
<div id="reqList"><div class="cempty">লোড হচ্ছে…</div></div>
"""
)

_CHAT_HTML = """
<h2 id="chat">💬 অ্যাডমিন চ্যাট — ইউজারদের সাথে Messenger-স্টাইল কথা</h2>
<div class="sub">ইউজার অ্যাপের "Admin Chat" থেকে নাম দিয়ে মেসেজ দিলে এখানে দেখা যাবে ·
টেক্সট + 📷 ছবি/স্ক্রিনশট + 🎤 ভয়েস — সব পাঠানো যায় · ইউজারের অ্যাপেও নোটিফিকেশন যাবে ·
<b style="color:#FFC24B">আনরিড ব্যাজ</b> = ইউজার এখনো পড়েনি · 🆕 ভয়েসের পাশে ⏱ দৈর্ঘ্য দেখাবে।</div>
<div class="chatwrap">
  <div class="clist" id="chatList"><div class="cempty">লোড হচ্ছে…</div></div>
  <div class="cinbox" id="chatBox"><div class="cempty">👇 বাঁ দিক থেকে কারো নামে ক্লিক করে চ্যাট খোলো</div></div>
</div>
<script>__REQCHAT_JS__</script>
""".replace("__REQCHAT_JS__", _REQCHAT_JS)


@stats_routes.get("/admin")
async def admin_home(request):
    if request.cookies.get(COOKIE) != TOKEN:
        return _page("লগইন", """
        <div class="loginbox">
          <h1>MovieBoxBD অ্যাডমিন</h1>
          <div class="sub">প্যানেলে ঢুকতে পাসওয়ার্ড দাও</div>
          <form method="post" action="/admin/login">
            <input type="password" name="pw" placeholder="অ্যাডমিন পাসওয়ার্ড" required>
            <button type="submit">ঢুকো →</button>
          </form>
        </div>""")

    now = time.time()
    midnight = _today_start(now)
    week = midnight - 6 * DAY
    month = now - 30 * DAY

    try:
        total = await installs.count_documents({})
        active_today = await installs.count_documents({"last": {"$gte": midnight}})
        new_today = await installs.count_documents({"first": {"$gte": midnight}})
        live_now = await installs.count_documents({"last": {"$gte": now - 60}})   # 🔴 ১ মিনিটে অ্যাক্টিভ
    except Exception:
        total = active_today = new_today = 0
        live_now = 0

    joins = Counter()
    dls = Counter()
    versions = Counter()
    vnorm = Counter()   # 🎬 v4: স্বাভাবিক লেবেল → ভিউ সংখ্যা (৩০ দিন)
    try:
        async for u in installs.find({"first": {"$gte": week}}, {"first": 1}):
            joins[_day_key(float(u.get("first") or 0))] += 1
        async for u in installs.find({"last": {"$gte": month}}, {"ver": 1}):
            versions[str(u.get("ver") or "?")] += 1
        # 🆕 v4: প্লে-সিস্টেম বাদ — আবার 'view' ইভেন্ট (পেজ খুললেই অটো গোনা হয়)
        async for e in events.find({"event": "view", "ts": {"$gte": month}}, {"label": 1}):
            lab = (e.get("label") or "").strip()
            if lab:
                vnorm[_norm(lab)] += 1
        async for e in events.find({"event": "download", "ts": {"$gte": month}}, {"label": 1}):
            if e.get("label"):
                dls[e["label"]] += 1
    except Exception:
        pass

    cur = {}
    try:
        cur = await appcfg.find_one({"_id": "update"}) or {}
    except Exception:
        pass

    # ── 💰 অ্যাপের অ্যাড-কনফিগ + আজকের গেট-হিসাব ──────────────────────
    await _ensure_ads_seeded()   # 💰 v5.1.1: প্রথমবার খুললেই ৫+৫ ডিফল্ট অটো-বসে (মালিক দেখবেন)
    ads = {}
    try:
        ads = await appcfg.find_one({"_id": "ads"}) or {}
    except Exception:
        ads = {}
    seeded_n = set(ads.get("seeded_normal") or [])
    seeded_a = set(ads.get("seeded_adult") or [])
    gate_on = bool(ads.get("gate_enabled", True))
    gate_sec = ads.get("gate_seconds", 10)
    cool_sec = ads.get("cooldown_seconds", 120)
    poster_on = bool(ads.get("poster_ad_enabled", False))
    open_mode = "browser" if str(ads.get("open_mode", "inapp") or "inapp") == "browser" else "inapp"
    try:
        poster_n = int(ads.get("poster_ad_every_n", 5) or 5)
    except Exception:
        poster_n = 5
    n_links = ads.get("normal_links", []) or []
    a_links = ads.get("adult_links", []) or []
    ads_ts = float(ads.get("ts", 0))
    ads_updated = time.strftime("%Y-%m-%d %H:%M", time.gmtime(ads_ts + TZ)) if ads_ts else "—"
    try:
        g_pass = await events.count_documents({"event": "gate_pass", "ts": {"$gte": midnight}})
        g_fail = await events.count_documents({"event": "gate_fail", "ts": {"$gte": midnight}})
        g_cancel = await events.count_documents({"event": "gate_cancel", "ts": {"$gte": midnight}})
        p_open = await events.count_documents({"event": "poster_ad", "ts": {"$gte": midnight}})
    except Exception:
        g_pass = g_fail = g_cancel = p_open = 0

    # ── 💰 v5.1 লিংক-ম্যানেজার: প্রতি লিংকের পাশে ✕ মুছে-ফেলা + "নতুন যোগ করুন" বাক্স (আনলিমিটেড) ──
    ADS_CSS = """
    <style>
    .lwrap{max-height:260px;overflow-y:auto;border:1px solid #232B4A;border-radius:10px;background:#0B0F1F;margin:6px 0 10px}
    .lrow{display:flex;align-items:center;gap:8px;padding:7px 10px;border-bottom:1px solid #1A2138;font-size:13px}
    .lrow:last-child{border-bottom:0}
    .lidx{color:#8B94B8;min-width:22px;font-weight:700}
    .lrow a{color:#E9EEFF;text-decoration:none;word-break:break-all;flex:1}
    .lrow a:hover{color:#B7AFFF}
    .lrow form{margin:0}
    .delbtn{padding:4px 10px;font-size:12px;background:linear-gradient(135deg,#FF5D7A,#C23652)}
    .addform{display:flex;gap:8px;align-items:flex-end}
    .addform input{margin:0;flex:1}
    .addform button{white-space:nowrap}
    .lkbox{background:#11162A;border:1px solid #232B4A;border-radius:12px;padding:14px;margin:10px 0}
    </style>
    """

    def _link_rows(links, cat, seeded):
        if not links:
            return ("<div class='lrow' style='color:#8B94B8'>এই পুল এখন খালি — "
                    "নিচের বাক্স থেকে লিংক যোগ করো (খালি থাকলে অ্যাপের বিল্ট-ইন ডিফল্ট চলে)</div>")
        rows = []
        for i, u in enumerate(links):
            # 💰 v5.1.1: অটো-বসানো বনাম প্যানেলে যোগ করা — ব্যাজে আলাদা করে দেখায়
            if u in seeded:
                badge = ("<span style='font-size:10.5px;background:#0E352B;color:#00E5A0;"
                         "border:1px solid #1D5B4B;border-radius:999px;padding:2px 8px;white-space:nowrap'>"
                         "🔧 অটো-বসানো (v5.1 ডিফল্ট)</span>")
            else:
                badge = ("<span style='font-size:10.5px;background:#241B3E;color:#B7AFFF;"
                         "border:1px solid #3B2E63;border-radius:999px;padding:2px 8px;white-space:nowrap'>"
                         "➕ প্যানেলে যোগ করা</span>")
            rows.append(
                "<div class='lrow'><span class='lidx'>" + str(i + 1) + "</span>"
                + "<a href='" + html.escape(u, quote=True) + "' target='_blank' rel='noopener'>"
                + html.escape(u) + "</a>"
                + badge
                # 📌 v5.4.1: confirm() নেই — DOM-মোডাল (ব্রাউজার confirm ব্লক করলেও মুছবে)
                + "<button class='delbtn' data-cat='" + cat + "' data-idx='" + str(i) + "' "
                + "onclick='return delAsk(this)' title='মুছে ফেলো'>✕</button></div>"
            )
        return "".join(rows)

    def _pool_box(title, links, cat, note, seeded):
        return (f"<div class='lkbox'><div style='font-weight:700;margin-bottom:6px'>{title} — "
                f"<b style='color:#00E5A0'>{len(links)}টি</b> <span style='color:#8B94B8'>(রোটেশনে চলে · আনলিমিটেড)</span></div>"
                f"<div class='sub' style='margin:0 0 4px'>{note}</div>"
                f"<div class='lwrap'>{_link_rows(links, cat, seeded)}</div>"
                f"<form method='post' action='/admin/ads/add' class='addform'>"
                f"<input type='hidden' name='cat' value='{cat}'>"
                f"<input name='url' type='url' placeholder='নতুন Direct Link বসাও — https://…' required>"
                f"<button type='submit'>➕ নতুন যোগ করুন</button></form></div>")

    ads_html = (
        ADS_CSS
        + f"""
    <h2 id="ads">💰 অ্যাপের অ্যাড কন্ট্রোল — নতুন যোগ করুন (আনলিমিটেড)</h2>
    <div class="cur">⚙️ চালু: অ্যাড-গেট <b style="color:{'#00E5A0' if gate_on else '#FF5D7A'}">{'চালু' if gate_on else 'বন্ধ'}</b>
      · অ্যাডে থাকতে হবে <b style="color:#E9EEFF">{gate_sec} সেকেন্ড</b> (লোড শেষ হলে ঘড়ি শুরু)
      · কুলডাউন <b style="color:#E9EEFF">{cool_sec} সেকেন্ড</b>
      · অ্যাড খোলে <b style="color:{'#00E5A0' if open_mode == 'inapp' else '#FFC24B'}">{'🛡 অ্যাপের মিনি-ব্রাউজারে' if open_mode == 'inapp' else '🌐 ফোনের ডিফল্ট ব্রাউজারে'}</b>
      · পোস্টার-ক্লিক অ্যাড <b style="color:{'#00E5A0' if poster_on else '#FF5D7A'}">{'প্রতি ' + str(poster_n) + '-তম ক্লিকে' if poster_on else 'বন্ধ (সাজেস্টেড)'}</b>
      · শেষ আপডেট: <b style="color:#8B94B8">{ads_updated}</b></div>
    <div class="cur">📊 আজকের হিসাব: গেট পুরো দেখেছে <b style="color:#00E5A0">{g_pass}</b>
      · আগে-ফেরত (বাইপাস চেষ্টা) <b style="color:#FFC24B">{g_fail}</b>
      · বাতিল <b style="color:#FF5D7A">{g_cancel}</b>
      · পোস্টার-অ্যাড ওপেন <b style="color:#FFC24B">{p_open}</b></div>
    """
        + _pool_box("🎬 নরমাল মুভির Direct Link", n_links, "normal",
                    "সাধারণ মুভির গেট এখান থেকেই লিংক নেবে — <b style='color:#FFC24B'>এখানে কখনো ১৮+ নেটওয়ার্কের লিংক দেবেন না</b>",
                    seeded_n)
        + _pool_box("🔞 ১৮+ মুভির Direct Link", a_links, "adult",
                    "শুধু ১৮+ মুভির গেট এখান থেকে লিংক নেবে — নরমাল মুভিতে কখনো যাবে না",
                    seeded_a)
        + f"""
    <form method="post" action="/admin/setads">
      <div class="sub" style="margin-bottom:6px">সেটিং সেভ করলেই সব রানিং অ্যাপ পরের গেট থেকেই নতুন মান নেবে (অ্যাপ চালু থাকলেও)।
      লিংক যোগ/মুছে-ফেলা উপরের বাক্স থেকেই হয় — ওখানে দিলেই সাথে সাথে সেভ হয়।
      <b style="color:#FFC24B">নরমাল আর ১৮+ লিংক কখনো মেশাবেন না</b> — CPM আর পলিসি দুটোতেই বাজে খাবে।</div>
      <label>অ্যাড-গেট</label>
      <select name="gate_enabled">
        <option value="1" {'selected' if gate_on else ''}>চালু — প্লে/ডাউনলোডের আগে অ্যাড (সাজেস্টেড)</option>
        <option value="0" {'' if gate_on else 'selected'}>বন্ধ — কোনো গেট নয়</option>
      </select>
      <label>🛡 v6.2 অ্যাড কোথায় খুলবে — মিনি-ব্রাউজার না ফোনের ব্রাউজার (যেকোনো মুহূর্তে বদলান)</label>
      <select name="open_mode">
        <option value="inapp" {'selected' if open_mode == 'inapp' else ''}>🛡 অ্যাপের ভেতরেই মিনি-ব্রাউজারে — Ad-বার + কাউন্টডাউন চোখের সামনে (সাজেস্টেড)</option>
        <option value="browser" {'selected' if open_mode == 'browser' else ''}>🌐 ফোনের ডিফল্ট ব্রাউজারে সরাসরি — ইউজার ব্রাউজারে অ্যাড দেখে ফিরে আসবে</option>
      </select>
      <label>অ্যাডে কত সেকেন্ড থাকতে হবে (৫–৬০ · সাজেস্টেড: ১০) — 🛡 v6.2: ঘড়ি অ্যাড-পেজ লোড শেষ হওয়ার পরেই শুরু হয়</label>
      <input name="gate_seconds" type="number" min="5" max="60" value="{gate_sec}">
      <label>কুলডাউন — এই সেকেন্ডের ভেতরে আবার অ্যাড আসবে না (৩০–৩৬০০ · সাজেস্টেড: ১২০ = ২ মিনিট)</label>
      <input name="cooldown_seconds" type="number" min="30" max="3600" value="{cool_sec}">
      <label>🎬 পোস্টার-ক্লিক অ্যাড (v5.1 — ডিফল্ট বন্ধ)</label>
      <select name="poster_ad_enabled">
        <option value="0" {'' if poster_on else 'selected'}>বন্ধ — পোস্টার-ক্লিক অ্যাড-ফ্রি (সাজেস্টেড: প্রতিটা ইমপ্রেশন ভেরিফায়েড গেট-ভিউ হলে CPM সবচেয়ে ভালো হয়)</option>
        <option value="1" {'selected' if poster_on else ''}>চালু — প্রতি N-তম পোস্টার-ক্লিকে একটা Direct Link</option>
      </select>
      <label>পোস্টার-ক্লিক অ্যাড কত-তম ক্লিকে আসবে (২–৫০ · চালু করলে সাজেস্টেড: ৫)</label>
      <input name="poster_ad_every_n" type="number" min="2" max="50" value="{poster_n}">
      <label>📦 একসাথে অনেক লিংক বসাতে চাইলে (ঐচ্ছিক) — নরমাল লিংক, প্রতি লাইনে একটা; খালি রাখলে লিস্ট অপরিবর্তিত থাকবে</label>
      <textarea name="normal_bulk" rows="4" placeholder="https://…&#10;https://… (খালি = বদলাবে না)"></textarea>
      <label>📦 ১৮+ লিংক একসাথে (ঐচ্ছিক) — খালি রাখলে লিস্ট অপরিবর্তিত</label>
      <textarea name="adult_bulk" rows="4" placeholder="https://…&#10;https://… (খালি = বদলাবে না)"></textarea>
      <button type="submit">💾 সেটিং সেভ করো — সব অ্যাপে সাথে সাথে বসবে</button>
    </form>
    """
    )

    # ── 🎬 ব্লগের সব আপলোড + 📌 পিন করা মুভি (v5.4) ──────────────────
    _ensure_blog_fresh(force=request.query.get("refresh") == "1")
    pins = _pin_norm(await _pin_load())
    movies_html = _movies_html(vnorm, pins)
    pin_html = _pinned_html(pins)
    pinmsg = str(request.query.get("pinmsg", "") or "").strip()
    pin_note = (f"<div class='cur' style='border-color:#6B571F;background:#241B0B;color:#FFD666'>"
                f"⚠️ {html.escape(pinmsg[:160])}</div>" if pinmsg else "")

    def rows(counter):
        top = counter.most_common()   # 🎬 ক্যাপ নাই — ৩০ দিনের সবগুলো দেখাবে
        if not top:
            return "<tr><td colspan=3 style='color:#8B94B8'>এখনো কোনো ডাটা নেই</td></tr>"
        mx = max(v for _, v in top)
        out = []
        for k, v in top:
            pct = max(3, int(v * 100 / mx)) if mx else 3
            out.append(f"<tr><td>{html.escape(k)}</td>"
                       f"<td style='width:42%'><div class='dbar'><i style='width:{pct}%'></i></div></td>"
                       f"<td class='num'>{v}</td></tr>")
        return "".join(out)

    def table_html(counter, unit):
        # 🎬 ফুল লিস্ট — স্ক্রলসহ, উপরে মোট হিসাব, পাশে বার
        if not counter:
            return "<table><tr><td colspan=3 style='color:#8B94B8'>এখনো কোনো ডাটা নেই</td></tr></table>"
        tot = sum(counter.values())
        head = f"<div class='sub'>মোট {len(counter)}টি মুভি · {tot} বার {unit} — যত বেশি, তত উপরে</div>"
        return head + (f"<div class='scroll'><table>"
                       f"<tr><th>মুভি</th><th style='width:42%'></th><th>{unit}</th></tr>"
                       f"{rows(counter)}</table></div>")

    peak = max(joins.values()) if joins else 0
    bars = []
    for i in range(6, -1, -1):
        d = _day_key(now) - i
        n = joins.get(d, 0)
        wnum = int(time.strftime("%w", time.gmtime(d * DAY - TZ)))  # 0=রবি … 6=শনি
        wd = WEEKDAYS[(wnum + 6) % 7]  # লিস্টটা সোমবার থেকে শুরু
        pct = max(3, int(n * 100 / peak)) if (peak and n) else 0
        bars.append(f"<tr><td class='dwd'>{wd}</td>"
                    f"<td><div class='wbar'><i style='width:{pct}%'></i></div></td>"
                    f"<td class='num'>{n}</td></tr>")
    bars_html = "".join(bars)

    vers_html = " · ".join(f"v{html.escape(k)} — <b style='color:#8F7BFF'>{v}</b> জন"
                           for k, v in versions.most_common(8)) or "—"

    cur_html = ("🚀 চালু আছে: <b style='color:#00E5A0'>v{} ({})</b> — {} — <a href='{}'>{}</a>"
                .format(html.escape(str(cur.get("code", ""))), html.escape(str(cur.get("name", ""))),
                        html.escape(str(cur.get("msg", ""))), html.escape(str(cur.get("url", "")), quote=True),
                        "APK লিঙ্ক ✓")
                if cur else "এখনো কোনো আপডেট ঘোষণা করা হয়নি")

    body = f"""
    <h1>MovieBoxBD অ্যাডমিন প্যানেল</h1>
    <div class="sub">লাইভ স্ট্যাট — <a href="/admin/logout" style="color:#8B94B8">লগআউট</a> ·
    🆕 সব সেকশন এখন আলাদা ট্যাবে — উপরের বার থেকে যেটা চাও খোলো (বাছাই মনে থাকে)</div>

    <div class="ptabs">
      <span class="ptab on" data-tab="ov">⚡ ওভারভিউ</span>
      <span class="ptab" data-tab="mv">🎬 মুভি</span>
      <span class="ptab" data-tab="rq">📩 রিকোয়েস্ট</span>
      <span class="ptab" data-tab="ch">💬 চ্যাট</span>
      <span class="ptab" data-tab="ads">💰 অ্যাডস</span>
      <span class="ptab" data-tab="up">🚀 আপডেট</span>
    </div>

    <div class="tabsec" data-tab="ov">
      <div class="cards">
        <div class="card live"><div class="n" id="liveN" data-n="{live_now}">{live_now}</div><div class="t">🔴 এখন লাইভ (১ মিনিটে)</div></div>
        <div class="card"><div class="n" data-n="{active_today}">{active_today}</div><div class="t">🟢 আজ অ্যাক্টিভ</div></div>
        <div class="card"><div class="n" data-n="{new_today}">{new_today}</div><div class="t">✨ আজ নতুন জয়েন</div></div>
        <div class="card"><div class="n" data-n="{total}">{total}</div><div class="t">👥 মোট ইউজার</div></div>
      </div>
      <div class="box" id="liveUsersBox" style="display:none;margin-top:10px">
        <div style="font-weight:700;margin-bottom:4px">👀 কে কী দেখছে — লাইভ (১ মিনিটে)</div>
        <div id="liveUsers"></div>
      </div>
      <div class="sub">🔴 লাইভ সংখ্যা আর "👀 কে কী দেখছে" লিস্ট প্রতি ১ মিনিটে নিজে নিজে আপডেট হয় · পেজ রিফ্রেশ দিলেই সাথে সাথে হার্টবিট থেকে টাটকা রেজাল্ট।</div>

      <h2>📅 শেষ ৭ দিনে জয়েন (প্রতিদিন)</h2>
      <table>{bars_html}</table>

      <h2>⬇ ডাউনলোড হয়েছে যেসব মুভি (৩০ দিন — সবগুলো)</h2>
      {table_html(dls, "ডাউনলোড")}
    </div>

    <div class="tabsec" data-tab="mv" style="display:none">
      <h2 id="pins">📌 পিন করা মুভি — অ্যাপ হোমে "এখন সবাই দেখছে" রো (সর্বোচ্চ ১০টা)</h2>
      {pin_note}
      <div class="sub">নাম্বার বদলে 💾 চাপলেই ওই নাম্বারে বসে যাবে (পরেরগুলো এক ঘর করে সরবে) · ✕ চাপলে পিন উঠে যাবে ·
      রানিং অ্যাপের হোমে পরের লোডেই বসে যাবে — <b style="color:#00E5A0">নতুন APK লাগবে না</b>।
      নতুন পিন বসাতে নিচের মুভি টেবিলের ডানে 📌 বাটন।</div>
      {pin_html}

      <h2>🎬 আপলোড হওয়া মুভি/সিরিজ — ব্লগের সবগুলো</h2>
      {movies_html}
    </div>

    <div class="tabsec" data-tab="rq" style="display:none">
    {_REQ_HTML}
    </div>

    <div class="tabsec" data-tab="ch" style="display:none">
    {_CHAT_HTML}
    </div>

    <div class="tabsec" data-tab="ads" style="display:none">
    {ads_html}
    </div>

    <div class="tabsec" data-tab="up" style="display:none">
      <h2>📱 ভার্সন বিতরণ</h2>
      <div class="cur">{vers_html}</div>

      <h2>🚀 অ্যাপ আপডেট ব্রডকাস্ট</h2>
      <div class="cur">{cur_html}</div>
      <form method="post" action="/admin/setupdate">
        <div class="sub" style="margin-bottom:6px">নতুন APK Release-এ উঠলে এখানে ভার্সন দাও —
        সব ইউজারের অ্যাপে উপরে সবুজ ব্যানার + নোটিফিকেশন যাবে (অ্যাপ খুললে / ১৫ মিনিট পরপর)।
        🆕 এখন ইউজার "আপডেট" ট্যাপ করলেই অ্যাপ নিজেই APK ডাউনলোড করে ইনস্টলের প্রম্পট দেবে — সাথে সাথে আপডেট।</div>
        <label>নতুন versionCode (build.gradle-এর versionCode — যেমন 7)</label>
        <input name="code" type="number" min="1" required>
        <label>ভার্সন নাম (যেমন 2.6)</label>
        <input name="name" placeholder="2.6" required>
        <label>APK ডাউনলোড লিঙ্ক (GitHub Release-এর MovieBoxBD.apk লিঙ্ক)</label>
        <input name="url" type="url" placeholder="https://github.com/Sakib122/MovieBoxBD-App/releases/…" required>
        <label>ছোট মেসেজ (ইউজার কী পাবে — যেমন: সাউন্ড সমস্যা ফিক্স)</label>
        <input name="msg" placeholder="নতুন ফিচার ও ফিক্স">
        <button type="submit">🚀 আপডেট ঘোষণা করো</button>
        <button type="submit" formaction="/admin/clearupdate" class="gray">⏹ আপডেট বন্ধ করো</button>
      </form>
    </div>

    {PIN_MODAL_HTML}
    <script>{ADMIN_JS}</script>
    """
    return _page("অ্যাডমিন প্যানেল", body)


@stats_routes.post("/admin/login")
async def admin_login(request):
    form = await request.post()
    if str(form.get("pw", "")) == ADMIN_PASSWORD:
        resp = web.HTTPFound("/admin")
        resp.set_cookie(COOKIE, TOKEN, max_age=86400 * 7, httponly=True, path="/")
        return resp
    return web.HTTPFound("/admin")


@stats_routes.get("/admin/logout")
async def admin_logout(request):
    resp = web.HTTPFound("/admin")
    resp.del_cookie(COOKIE, path="/")
    return resp


@stats_routes.post("/admin/setupdate")
async def admin_setupdate(request):
    if request.cookies.get(COOKIE) != TOKEN:
        return web.HTTPFound("/admin")
    try:
        form = await request.post()
        code = int(str(form.get("code", "0") or 0))
        if code > 0:
            await appcfg.update_one(
                {"_id": "update"},
                {"$set": {
                    "code": code,
                    "name": str(form.get("name", ""))[:24],
                    "url": str(form.get("url", ""))[:500],
                    "msg": str(form.get("msg", ""))[:200],
                    "ts": time.time(),   # 🆕 প্রতিবার ঘোষণা = নতুন পিং — সব পুরনো ফোন আবার পাবে
                }},
                upsert=True,
            )
    except Exception:
        pass
    return web.HTTPFound("/admin")


@stats_routes.post("/admin/clearupdate")
async def admin_clearupdate(request):
    if request.cookies.get(COOKIE) != TOKEN:
        return web.HTTPFound("/admin")
    try:
        await appcfg.delete_one({"_id": "update"})
    except Exception:
        pass
    return web.HTTPFound("/admin")


@stats_routes.post("/admin/setads")
async def admin_setads(request):
    """💰 অ্যাপের অ্যাড-সেটিং সেভ — সব রানিং অ্যাপ পরের বার খুললেই নতুন মান নেবে।
    নরমাল আর ১৮+ লিংক পুল সবসময় আলাদা রাখা হয় — অ্যাপেও কখনো মেশে না।
    v5.1: লিংক যোগ/মুছে-ফেলা এখন /admin/ads/add আর /admin/ads/delete থেকে হয়
    (প্যানেলের "নতুন যোগ করুন" বাটন)। এখানে বাল্ক-বক্স দিলে সেটা দিয়ে পুরো লিস্ট
    রিপ্লেস হয়; খালি দিলে লিস্ট অপরিবর্তিত থাকে — ভুল করে লিস্ট মুছে যাওয়ার ভয় নেই।"""
    if request.cookies.get(COOKIE) != TOKEN:
        return web.HTTPFound("/admin")
    try:
        await _ensure_ads_seeded()   # 💰 v5.1.1: সেটিং-সেভ করলেও ৫+৫ ডিফল্ট লিংক হারাবে না
        form = await request.post()

        def _links(raw) -> list:
            out = []
            for u in str(raw or "").replace("\r", "").split("\n"):
                u = u.strip()
                if u[:8] == "https://" or u[:7] == "http://":
                    if u not in out:
                        out.append(u[:300])
            return out[:200]   # v5.1: আনলিমিটেড — স্যানিটি-ক্যাপ ২০০

        gate = str(form.get("gate_enabled", "1")) == "1"
        poster = str(form.get("poster_ad_enabled", "0")) == "1"
        # 🛡 v6.2: মালিকের সুইচ — অ্যাড অ্যাপের মিনি-ব্রাউজারে না ফোনের ডিফল্ট ব্রাউজারে
        om = "browser" if str(form.get("open_mode", "inapp")) == "browser" else "inapp"
        try:
            gsec = max(5, min(60, int(str(form.get("gate_seconds", "10") or 10))))
        except Exception:
            gsec = 10
        try:
            csec = max(30, min(3600, int(str(form.get("cooldown_seconds", "120") or 120))))
        except Exception:
            csec = 120
        try:
            pn = max(2, min(50, int(str(form.get("poster_ad_every_n", "5") or 5))))
        except Exception:
            pn = 5
        # 📦 বাল্ক বক্সে কিছু দিলে পুরো লিস্ট রিপ্লেস — খালি দিলে আগের লিস্টই থাকে
        n_bulk = _links(form.get("normal_bulk"))
        a_bulk = _links(form.get("adult_bulk"))
        upd = {
            "gate_enabled": gate,
            "gate_seconds": gsec,
            "cooldown_seconds": csec,
            "poster_ad_enabled": poster,
            "poster_ad_every_n": pn,
            "open_mode": om,   # 🛡 v6.2: মিনি-ব্রাউজার / ডিফল্ট-ব্রাউজার সুইচ
            "ts": time.time(),
        }
        if n_bulk:
            upd["normal_links"] = n_bulk
            upd["seeded_normal"] = []   # 💰 পুরো লিস্ট ম্যানুয়ালি রিপ্লেস = আর অটো-বসানো নেই
        if a_bulk:
            upd["adult_links"] = a_bulk
            upd["seeded_adult"] = []
        await appcfg.update_one({"_id": "ads"}, {"$set": upd}, upsert=True)
    except Exception:
        pass
    return web.HTTPFound("/admin")


@stats_routes.post("/admin/ads/add")
async def admin_ads_add(request):
    """➕ নতুন-যোগ-করুন বাটন (v5.1) — একটা একটা করে লিংক যোগ, আনলিমিটেড।
    cat=normal|adult — দুই পুল কখনো মেশে না; ডুপ্লিকেট লিংক আবার যোগ হয় না।"""
    if request.cookies.get(COOKIE) != TOKEN:
        return web.HTTPFound("/admin")
    try:
        await _ensure_ads_seeded()   # 💰 v5.1.1: প্রথম লিংক যোগের আগেই ৫+৫ ডিফল্ট বসে থাকবে
        form = await request.post()
        cat = "adult" if str(form.get("cat", "normal")) == "adult" else "normal"
        u = str(form.get("url", "")).strip()[:300]
        if u[:8] == "https://" or u[:7] == "http://":
            key = "adult_links" if cat == "adult" else "normal_links"
            doc = await appcfg.find_one({"_id": "ads"}) or {}
            lst = list(doc.get(key) or [])
            if u not in lst:
                lst.append(u)
            await appcfg.update_one(
                {"_id": "ads"},
                {"$set": {key: lst[:200], "ts": time.time()}},
                upsert=True,
            )
    except Exception:
        pass
    return web.HTTPFound("/admin")


@stats_routes.post("/admin/ads/delete")
async def admin_ads_delete(request):
    """✕ লিংক মুছে-ফেলা (v5.1) — cat + idx দিয়ে একটা লিংক বাদ।"""
    if request.cookies.get(COOKIE) != TOKEN:
        return web.HTTPFound("/admin")
    try:
        form = await request.post()
        cat = "adult" if str(form.get("cat", "normal")) == "adult" else "normal"
        key = "adult_links" if cat == "adult" else "normal_links"
        idx = int(str(form.get("idx", "-1") or -1))
        doc = await appcfg.find_one({"_id": "ads"}) or {}
        lst = list(doc.get(key) or [])
        if 0 <= idx < len(lst):
            removed = lst.pop(idx)
            # 💰 v5.1.1: মুছে-ফেলা লিংক যদি অটো-বসানো তালিকায় থাকে — সেখান থেকেও বাদ দাও,
            # নাহলে পরে একই লিংক ম্যানুয়ালি যোগ করলে "অটো-বসানো" ব্যাজ ভুল দেখাবে
            seed_key = "seeded_adult" if cat == "adult" else "seeded_normal"
            await appcfg.update_one(
                {"_id": "ads"},
                {"$set": {key: lst, "ts": time.time()}, "$pull": {seed_key: removed}},
                upsert=True,
            )
    except Exception:
        pass
    return web.HTTPFound("/admin")


# ──────────────────── 📌 v5.4 পিন রুট — প্যানেল থেকেই অ্যাপের হোম-রো কন্ট্রোল ────────────────────

@stats_routes.post("/admin/pin/add")
async def admin_pin_add(request):
    """📌 পিন বসানো / নাম্বার বদলানো — pid + title + pos(১–১০)। insert-shift:
    N নাম্বারে বসালে পরেরগুলো এক ঘর করে সরে; ১০-এর জায়গা হলে শেষটা উঠে যায়।"""
    if request.cookies.get(COOKIE) != TOKEN:
        return web.HTTPFound("/admin")
    try:
        form = await request.post()
        pid = str(form.get("pid", "")).strip()[:24]
        title = str(form.get("title", "")).strip()[:160]
        if pid and title:
            out, dropped = await _pin_insert(pid, title, str(form.get("pos", "1")))
            if dropped:
                from urllib.parse import quote
                return web.HTTPFound("/admin?pinmsg=" + quote(
                    f"১০ ঘর ভরা ছিল — '{dropped}' শেষ ঘর থেকে উঠে গেছে") + "#pins")
    except Exception:
        pass
    return web.HTTPFound("/admin#pins")


@stats_routes.post("/admin/pin/pos")
async def admin_pin_pos(request):
    """💾 পিন করা মুভির নাম্বার বদলানো — pid-এর টাইটেল ডক থেকে নিয়ে insert-shift।"""
    if request.cookies.get(COOKIE) != TOKEN:
        return web.HTTPFound("/admin")
    try:
        form = await request.post()
        pid = str(form.get("pid", "")).strip()[:24]
        title = ""
        for it in await _pin_load():
            if str(it.get("pid", "")) == pid:
                title = str(it.get("title", ""))
                break
        if pid and title:
            await _pin_insert(pid, title, str(form.get("pos", "1")))
    except Exception:
        pass
    return web.HTTPFound("/admin#pins")


@stats_routes.post("/admin/pin/delete")
async def admin_pin_delete(request):
    """✕ পিন তোলা — অ্যাপের হোম থেকেও উঠে যাবে (পরের হোম-লোডে)।"""
    if request.cookies.get(COOKIE) != TOKEN:
        return web.HTTPFound("/admin")
    try:
        form = await request.post()
        pid = str(form.get("pid", "")).strip()[:24]
        if pid:
            items = [it for it in await _pin_load() if str(it.get("pid", "")) != pid]
            await appcfg.update_one({"_id": "pinned"},
                                    {"$set": {"items": _pin_norm(items), "ts": time.time()}},
                                    upsert=True)
    except Exception:
        pass
    return web.HTTPFound("/admin#pins")
