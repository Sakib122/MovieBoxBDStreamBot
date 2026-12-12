# ══════════════════════════════════════════════════════════════════
# 🎬 MovieBoxBD v6.0 — Movie Request + Admin Chat API (aiohttp + Mongo)
#
# ▸ Movie Request সিস্টেম (মালিকের নির্দেশ):
#    • ইউজার অ্যাপে নাম → মুভির নাম → সাল (ঐচ্ছিক) দিলে রিকোয়েস্ট জমা হয়
#    • সার্ভার নিজে থেকেই ব্লগের পোস্টের সাথে মিলিয়ে দেখে — মিললে অটো "হয়ে গেছে"
#    • অ্যাপ ১৫ মিনিট পরপর নিজের রিকোয়েস্ট চেক করে — হয়ে গেলে নোটিফিকেশন
#      ("ইয়াসিন, আপনার মুভি চলে এসেছে!") পোস্টারসহ দেখায়
#    • প্যানেল/APK-তে Movie Request ট্যাব — ম্যানুয়ালি হয়ে-গেছে মার্ক / আন্ডু / ডিলেট
#
# ▸ Admin Chat (Messenger-স্টাইল, মালিকের নির্দেশ):
#    • ইউজার নাম দিয়ে চ্যাট শুরু করে — টেক্সট + ছবি + ভয়েস + লিংক সব যায়
#    • প্যানেল/APK-তে ইউজারের নামের লিস্ট → ক্লিক করলে ইনবক্স → উত্তর দেওয়া যায়
#      (টেক্সট + ছবি/স্ক্রিনশট + ভয়েস)
#    • দুই পক্ষই নোটিফিকেশন পায় (ইউজার: অ্যাপের লোকাল নোটিফিকেশন,
#      অ্যাডমিন: প্যানেল/APK-তে আনরিড ব্যাজ)
#
# মিডিয়া (ছবি/ভয়েস) Mongo-র mbx_media কালেকশনে জমা হয় (সর্বোচ্চ ৮MB),
# GET /media/<id> দিয়ে সার্ভ হয় — ১৪ দিন পরে অটো মুছে যায়।
# ══════════════════════════════════════════════════════════════════

import os
import re
import time
import uuid
import secrets

from aiohttp import web
from pymongo import MongoClient, errors as _pymongo_errors
from info import DB_URL, DB_NAME

from web.stats_routes import (
    admin_cookie_ok,  # 🆕 v6: অ্যাডমিন-কুকি যাচাইয়ের শেয়ার্ড হেল্পার (stats_routes)
    _ensure_blog_fresh,
    _blog_state,
    _norm,
)

# 🛠 v6.0.2 ফিক্স (চ্যাট/রিকোয়েস্ট 500 দেওয়ার আসল কারণ):
# database.users_db.mydb হলো Motor (async) ক্লায়েন্ট — অথচ এই ফাইলের সব কল
# sync PyMongo স্টাইলে। Motor-এ find_one()/insert_one() coroutine ফেরত দেয়,
# await হয় না বলে প্রতিটা রিকোয়েস্টই 500 ("সার্ভারে সমস্যা") দেয়।
# তাই এই মডিউল এখন নিজের sync PyMongo ক্লায়েন্ট ব্যবহার করে
# (requirements.txt-এ pymongo আছেই) — একই DATABASE_URI/DATABASE_NAME, একই ডাটাবেস।
_mongo_sync = MongoClient(DB_URL, serverSelectionTimeoutMS=15000,
                          connectTimeoutMS=15000, socketTimeoutMS=20000)
mydb = _mongo_sync[DB_NAME]

mbx_req = mydb["mbx_requests"]      # {_id, name, name_n, movie, movie_n, year, iid, ts,
                                    #  status, auto, pid, movie_title, done_ts}
mbx_chat = mydb["mbx_chat"]         # {_id: name_n, user: দেখানো নাম, msgs: [...], ts}
mbx_media = mydb["mbx_media"]       # {_id, mime, data: Binary, ts}

MEDIA_MAX = 8 * 1024 * 1024         # 8MB — ছবি/ভয়েসের জন্য যথেষ্ট
MEDIA_TTL = 14 * 86400              # ১৪ দিন পর মিডিয়া মুছে যাবে
MSG_CAP = 300                       # প্রতি চ্যাটে সর্বশেষ ৩০০ মেসেজ রাখা হয়
REQ_CAP = 2000                      # পুরনো রিকোয়েস্ট ক্যাপ (নতুনগুলো আগে)
SCAN_TTL = 90                       # অটো-ম্যাচ স্ক্যান ক্যাশ (সেকেন্ড)
ALLOWED_MIME = ("image/jpeg", "image/png", "image/webp", "image/gif",
                "audio/mp4", "audio/aac", "audio/m4a", "audio/ogg",
                "audio/opus", "audio/webm", "application/ogg", "audio/mpeg")

_scan_state = {"ts": 0.0, "found": 0}


def _name_norm(s: str) -> str:
    """ইউজারের নামের স্বাভাবিক কী — চ্যাট/রিকোয়েস্ট দুই জায়গাতেই একই নিয়ম"""
    return _norm(s or "").replace(" ", "")[:60]


def _now() -> float:
    return time.time()


# ────────────────────────── 🛠 হেল্পার ──────────────────────────

def _clean_text(s, cap=1200) -> str:
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(s or "")).strip()[:cap]


def _store_media(data: bytes, mime: str) -> str:
    """ছবি/ভয়েস Mongo-তে জমা → মিডিয়া-আইডি ফেরত (না পারলে "")"""
    try:
        mid = secrets.token_hex(12)
        mbx_media.insert_one({"_id": mid, "mime": mime, "data": data, "ts": _now()})
        # 🧹 মাঝে মাঝে পুরনো মিডিয়া পরিষ্কার (প্রতি ~২০ সেভে একবার চেষ্টা)
        if secrets.randbelow(20) == 0:
            mbx_media.delete_many({"ts": {"$lt": _now() - MEDIA_TTL}})
        return mid
    except Exception:
        return ""


def _get_media(mid: str):
    try:
        return mbx_media.find_one({"_id": mid})
    except Exception:
        return None


def _msg_view(m: dict) -> dict:
    """ক্লায়েন্টকে পাঠানোর মতো ছোট মেসেজ-ডিকশনারি
    🛠 v6.0.3: unique mid যোগ — ক্লায়েন্ট এটা দিয়েই ডুপ্লিকেট বাদ দেয়"""
    return {
        "mid": str(m.get("mid", "")),
        "f": str(m.get("f", "u")),
        "t": str(m.get("t", "text")),
        "x": str(m.get("x", "")),
        "m": str(m.get("m", "")),
        "ts": float(m.get("ts", 0)),
        # 🆕 ফিক্স-প্যাক: ভয়েস-দৈর্ঘ্য (সেকেন্ড) + রিকোয়েস্ট-রিপ্লাই হেডলাইন
        "d": int(m.get("d", 0) or 0),
        "rh": str(m.get("rh", "")),
    }


def _chat_load(name_n: str):
    try:
        return mbx_chat.find_one({"_id": name_n})
    except Exception:
        return None


def _chat_append(name_n: str, display: str, msg: dict) -> bool:
    """চ্যাটে মেসেজ জোড়া (না থাকলে নতুন চ্যাট খোলা); সর্বশেষ MSG_CAP-টা রাখা হয়।
    🛠 v6.0.3: এখন অ্যাটমিক $push ($each+$slice) — আগে find→replace করা হতো,
    দুই রিকোয়েস্ট একসাথে এলে একটার মেসেজ হারিয়ে যেত।"""
    try:
        mbx_chat.update_one(
            {"_id": name_n},
            {"$push": {"msgs": {"$each": [msg], "$slice": -MSG_CAP}},
             "$set": {"ts": _now(), "user": (display or "ইউজার")[:40]}},
            upsert=True,
        )
        return True
    except Exception:
        return False


# ────────────────── 🎬 Movie Request — অটো-ম্যাচ স্ক্যান ──────────────────

def _title_match(req_n: str, post_n: str) -> bool:
    """রিকোয়েস্ট-নাম আর ব্লগ-টাইটেল মিলছে কি না (দুই দিক থেকেই ভেতরে-থাকা যায়)"""
    if not req_n or not post_n:
        return False
    if req_n == post_n:
        return True
    if len(req_n) >= 4 and req_n in post_n:
        return True
    if len(post_n) >= 4 and post_n in req_n:
        return True
    return False


def _scan_requests(force: bool = False) -> int:
    """⏳ পেন্ডিং রিকোয়েস্টগুলো ব্লগের পোস্টের সাথে মিলিয়ে দেখে — মিললে অটো 'done'।
    ৯০ সেকেন্ড ক্যাশ — বারবার স্ক্যানে সার্ভার ভারী হয় না। রিটার্ন: এই-বার ম্যাচ হওয়া সংখ্যা।"""
    now = _now()
    if not force and now - _scan_state["ts"] < SCAN_TTL:
        return _scan_state.get("found", 0)

    _ensure_blog_fresh()
    posts = list(_blog_state.get("posts") or [])
    matched = 0
    try:
        pending = list(mbx_req.find({"status": "pending"}).sort("ts", -1).limit(500))
    except Exception:
        pending = []
    for r in pending:
        req_n = _norm(r.get("movie") or "")
        year = str(r.get("year") or "").strip()
        if not req_n:
            continue
        cands = [p for p in posts if _title_match(req_n, _norm(p.get("title") or ""))]
        pick = None
        if year:
            with_year = [p for p in cands if year in str(p.get("title") or "")]
            if with_year:
                pick = with_year[0]
        if pick is None and cands:
            pick = cands[0]
        if pick is None:
            continue
        try:
            mbx_req.update_one(
                {"_id": r["_id"], "status": "pending"},
                {"$set": {"status": "done", "auto": True, "pid": str(pick.get("pid", ""))[:24],
                          "movie_title": str(pick.get("title", ""))[:160],
                          "done_ts": now}},
            )
            matched += 1
        except Exception:
            pass
    _scan_state.update(ts=now, found=matched)
    return matched


# ════════════════════ 🎬 Movie Request — ইউজার API ════════════════════

async def _json_or_none(request):
    try:
        return await request.json()
    except Exception:
        return None


async def _api_request_submit(request):
    """POST /api/request  {name, movie, year, id}
    → রিকোয়েস্ট জমা হয়; সাল ঐচ্ছিক; নাম-মুভির নাম বাধ্যতামূলক"""
    d = await _json_or_none(request) or {}
    name = _clean_text(d.get("name"), 40)
    movie = _clean_text(d.get("movie"), 120)
    year = re.sub(r"[^0-9]", "", str(d.get("year") or ""))[:4]
    iid = _clean_text(d.get("id"), 64)
    if not name or not movie:
        return web.json_response({"ok": False, "err": "নাম ও মুভির নাম দুটোই লাগবে"}, status=400)
    doc = {
        "_id": uuid.uuid4().hex[:20],
        "name": name, "name_n": _name_norm(name),
        "movie": movie, "movie_n": _norm(movie)[:160],
        "year": year, "iid": iid,
        "ts": _now(), "status": "pending", "auto": False,
        "pid": "", "movie_title": "", "done_ts": 0,
    }
    try:
        n = mbx_req.count_documents({})
        if n > REQ_CAP:
            old = list(mbx_req.find({}, {"_id": 1}).sort("ts", 1).limit(n - REQ_CAP + 10))
            ids = [o["_id"] for o in old]
            if ids:
                mbx_req.delete_many({"_id": {"$in": ids}})
        mbx_req.insert_one(doc)
        # সাথে সাথেই মিলে-যায় কি না দেখা যাক (ব্লগে আগে থেকে থাকলে তৎক্ষণাৎ done)
        _scan_requests(force=True)
    except Exception:
        return web.json_response({"ok": False, "err": "সার্ভারে সমস্যা — আবার চেষ্টা করো"}, status=500)
    return web.json_response({"ok": True})


async def _api_request_check(request):
    """GET /api/app/requests/check?name=X → ওই নামের সব রিকোয়েস্ট + স্টেটাস
    (অ্যাপের ব্যাকগ্রাউন্ড ওয়ার্কার এটা দিয়েই 'হয়ে গেছে' নোটিফিকেশন বের করে)"""
    name = _clean_text(request.query.get("name"), 40)
    if not name:
        return web.json_response({"ok": True, "items": []})
    try:
        _scan_requests()
        cur = mbx_req.find({"name_n": _name_norm(name)}).sort("ts", -1).limit(50)
        items = []
        for r in cur:
            items.append({
                "id": str(r.get("_id", "")),
                "movie": str(r.get("movie", "")),
                "year": str(r.get("year", "")),
                "status": str(r.get("status", "pending")),
                "auto": bool(r.get("auto", False)),
                "movie_title": str(r.get("movie_title", "")),
                "pid": str(r.get("pid", "")),
                "ts": float(r.get("ts", 0)),
                "done_ts": float(r.get("done_ts", 0)),
            })
    except Exception:
        items = []
    return web.json_response({"ok": True, "items": items})


# ════════════════════ 💬 Admin Chat — ইউজার API ════════════════════

async def _chat_send_common(request, side: str):
    """ইউজার হোক বা অ্যাডমিন — মেসেজ জোড়ার এক ফাংশন (multipart/JSON: name, text, image, voice)
    🆕 ফিক্স-প্যাক: dur (ভয়েসের দৈর্ঘ্য সেকেন্ডে) + rh (রিকোয়েস্ট-রিপ্লাই হেডলাইন = মুভির নাম)
    দুই-ই multipart-ফিল্ড বা JSON-ফিল্ড হিসেবে আসতে পারে। 🛠 সাথে প্যানেলের টেক্সট-সেন্ড
    application/json পাঠাত — aiohttp request.post() JSON পার্স করে না, তাই "নাম নেই"
    400-এ আটকে যেত — এখন JSON-বডিও নিজেই পার্স হয়।"""
    try:
        dur = 0
        rh = ""
        if (request.content_type or "").startswith("application/json"):
            d = await _json_or_none(request) or {}
            name = _clean_text(d.get("name"), 40)
            text = _clean_text(d.get("text"), 2000)
            try:
                dur = int(d.get("dur", 0) or 0)
            except Exception:
                dur = 0
            rh = _clean_text(d.get("rh"), 120)
            form = d   # নিচের মিডিয়া-লুপে form.get() None দেবে — JSON-এ মিডিয়া থাকে না
        else:
            form = await request.post()
            name = _clean_text(form.get("name"), 40)
            text = _clean_text(form.get("text"), 2000)
            try:
                dur = int(form.get("dur", 0) or 0)
            except Exception:
                dur = 0
            rh = _clean_text(form.get("rh"), 120)
        if not name:
            return web.json_response({"ok": False, "err": "নাম নেই"}, status=400)
        n_key = _name_norm(name)
        # 🛠 v6.0.3: প্রতিটা মেসেজে unique আইডি — পোলে একই ts ফিরে এলেও
        # ক্লায়েন্ট mid দেখে ডুপ্লিকেট বাদ দিতে পারবে
        msg = {"mid": uuid.uuid4().hex[:12], "f": side, "t": "text", "x": text, "m": "",
               "ts": _now(), "ra": side == "a", "ru": side == "u"}
        # 🆕 রিকোয়েস্ট-রিপ্লাই হেডলাইন — শুধু অ্যাডমিনের পাঠানো মেসেজেই মান্য
        # (ইউজার নিজের মেসেজে ভুয়া হেডলাইন বসাতে পারবে না)
        if rh and side == "a":
            msg["rh"] = rh
        ftype = "text"
        for field, kinds in (("image", "image/"), ("voice", "audio/")):
            f = form.get(field)
            if f is not None and hasattr(f, "file"):
                data = f.file.read()
                if len(data) > MEDIA_MAX:
                    return web.json_response({"ok": False, "err": "ফাইল অনেক বড় (সর্বোচ্চ ৮MB)"}, status=400)
                mime = (f.content_type or "").lower()
                if not any(mime.startswith(k) for k in ("image/", "audio/")):
                    continue
                if kinds == "audio/" and not mime.startswith("audio/"):
                    continue
                mid = _store_media(data, mime or ("image/jpeg" if field == "image" else "audio/mp4"))
                if not mid:
                    return web.json_response({"ok": False, "err": "মিডিয়া সেভ হয়নি"}, status=500)
                ftype = "img" if field == "image" else "voice"
                msg.update({"t": ftype, "x": _clean_text(form.get("caption"), 300), "m": mid})
                # 🆕 ভয়েসের দৈর্ঘ্য (সেকেন্ড) — রেকর্ডার মেপে পাঠালে বাবলে 0:12 দেখাবে
                if ftype == "voice" and 1 <= dur <= 3599:
                    msg["d"] = dur
        if ftype == "text" and not text:
            return web.json_response({"ok": False, "err": "খালি মেসেজ"}, status=400)
        if not _chat_append(n_key, name, msg):
            return web.json_response({"ok": False, "err": "সার্ভারে সমস্যা"}, status=500)
        # 🛠 v6.0.3: send-উত্তরে mid+ts — ক্লায়েন্ট নিজের optimistic-কপি এটা দিয়ে মিলিয়ে ফেলে
        return web.json_response({"ok": True, "ts": msg["ts"], "mid": msg["mid"]})
    except Exception:
        return web.json_response({"ok": False, "err": "সার্ভারে সমস্যা"}, status=500)


async def _api_chat_send(request):
    """POST /api/chat/send — ইউজারের মেসেজ (টেক্সট + ছবি + ভয়েস + লিংক)"""
    return await _chat_send_common(request, "u")


async def _api_chat_messages(request):
    """GET /api/chat/messages?name=X&after=0 → মেসেজ-লিস্ট + অ্যাডমিনের আনরিড সংখ্যা"""
    name = _clean_text(request.query.get("name"), 40)
    try:
        after = float(request.query.get("after", "0") or 0)
    except Exception:
        after = 0.0
    # 🛠 v6.0.2 ফিক্স: পুরনো অ্যাপগুলো after মিলিসেকেন্ডে পাঠায় (ts×1000) —
    # সেকেন্ডে নামিয়ে নিলে নতুন মেসেজ আর ফিল্টারে বাদ পড়বে না
    if after > 1e11:
        after /= 1000.0
    n_key = _name_norm(name)
    if not name:
        return web.json_response({"ok": True, "msgs": [], "unread_admin": 0})
    doc = _chat_load(n_key)
    msgs, unread = [], 0
    if doc:
        for m in doc.get("msgs") or []:
            if float(m.get("ts", 0)) <= after:
                continue
            msgs.append(_msg_view(m))
            if m.get("f") == "a" and not m.get("ru", False):
                unread += 1
    return web.json_response({"ok": True, "msgs": msgs, "unread_admin": unread})


async def _api_chat_seen(request):
    """POST /api/chat/seen {name} → ইউজার অ্যাডমিনের মেসেজ পড়ল (ru=true)"""
    d = await _json_or_none(request) or {}
    n_key = _name_norm(_clean_text(d.get("name"), 40))
    doc = _chat_load(n_key)
    if doc:
        msgs = doc.get("msgs") or []
        ch = False
        for m in msgs:
            if m.get("f") == "a" and not m.get("ru", False):
                m["ru"] = True
                ch = True
        if ch:
            doc["msgs"] = msgs
            try:
                mbx_chat.replace_one({"_id": n_key}, doc)
            except Exception:
                pass
    return web.json_response({"ok": True})


async def _api_chat_unread(request):
    """GET /api/chat/unread?name=X → অ্যাডমিনের যে মেসেজ ইউজার এখনো পড়েনি
    (সেটার সংখ্যা + নতুনতম মেসেজের সময় — অ্যাপের ওয়ার্কার নোটিফিকেশনে ব্যবহার করে)"""
    name = _clean_text(request.query.get("name"), 40)
    doc = _chat_load(_name_norm(name))
    n, last_ts = 0, 0.0
    if doc:
        for m in doc.get("msgs") or []:
            if m.get("f") == "a" and not m.get("ru", False):
                n += 1
                last_ts = max(last_ts, float(m.get("ts", 0)))
    return web.json_response({"ok": True, "n": n, "last_ts": last_ts})


async def _media_serve(request):
    """GET /media/<id> → ছবি/ভয়েস বাইট (ক্যাশসহ — চ্যাটে বারবার লোড না হয়)"""
    mid = re.sub(r"[^a-f0-9]", "", request.match_info.get("mid", ""))[:24]
    if not mid:
        return web.Response(status=404, text="not found")
    doc = _get_media(mid)
    if not doc:
        return web.Response(status=404, text="not found")
    mime = str(doc.get("mime") or "application/octet-stream")
    if mime not in ALLOWED_MIME and not (mime.startswith("image/") or mime.startswith("audio/")):
        mime = "application/octet-stream"
    resp = web.Response(body=bytes(doc.get("data") or b""))
    resp.headers["Content-Type"] = mime
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


# ════════════════════ 🔐 Admin API (প্যানেল + APK — কুকি-গার্ডেড) ════════════════════

def _admin_guarded(request) -> bool:
    return admin_cookie_ok(request)


async def _api_admin_verify(request):
    """GET /admin/api/verify → APK লগইন-চেক (কুকি ঠিক থাকলে ok)"""
    if not _admin_guarded(request):
        return web.json_response({"ok": False}, status=401)
    return web.json_response({"ok": True})


async def _api_admin_requests(request):
    """GET /admin/api/requests → সব রিকোয়েস্ট (নতুন আগে) + সাথে সাথে অটো-ম্যাচ স্ক্যান"""
    if not _admin_guarded(request):
        return web.json_response({"ok": False}, status=401)
    try:
        _scan_requests(force=True)
        cur = mbx_req.find({}).sort("ts", -1).limit(300)
        items = []
        for r in cur:
            items.append({
                "id": str(r.get("_id", "")),
                "name": str(r.get("name", "")),
                "movie": str(r.get("movie", "")),
                "year": str(r.get("year", "")),
                "status": str(r.get("status", "pending")),
                "auto": bool(r.get("auto", False)),
                "movie_title": str(r.get("movie_title", "")),
                "ts": float(r.get("ts", 0)),
                "done_ts": float(r.get("done_ts", 0)),
            })
    except Exception:
        items = []
    return web.json_response({"ok": True, "items": items})


async def _api_admin_request_act(request):
    """POST /admin/api/requests/act {id, action: done|pending|delete}
    • done    → ✅ ম্যানুয়ালি হয়ে-গেছে মার্ক (মুভির নাম লিখলে সেটাই শো-কেস হয়)
    • pending → ↩ আবার পেন্ডিং
    • delete  → 🗑 মুছে ফেলা"""
    if not _admin_guarded(request):
        return web.json_response({"ok": False}, status=401)
    d = await _json_or_none(request) or {}
    rid = _clean_text(d.get("id"), 30)
    action = _clean_text(d.get("action"), 10)
    if not rid:
        return web.json_response({"ok": False, "err": "id নেই"}, status=400)
    try:
        if action == "done":
            title = _clean_text(d.get("movie_title"), 160)
            mbx_req.update_one(
                {"_id": rid},
                {"$set": {"status": "done", "auto": False, "done_ts": _now(),
                          **({"movie_title": title} if title else {})}},
            )
        elif action == "pending":
            mbx_req.update_one({"_id": rid},
                               {"$set": {"status": "pending", "auto": False, "done_ts": 0}})
        elif action == "delete":
            mbx_req.delete_one({"_id": rid})
        else:
            return web.json_response({"ok": False, "err": "action বোঝা যায়নি"}, status=400)
    except Exception:
        return web.json_response({"ok": False, "err": "সার্ভারে সমস্যা"}, status=500)
    return web.json_response({"ok": True})


async def _api_admin_chats(request):
    """GET /admin/api/chats → সব চ্যাটের লিস্ট (নাম, শেষ মেসেজ, আনরিড) — নতুন আগে"""
    if not _admin_guarded(request):
        return web.json_response({"ok": False}, status=401)
    items = []
    try:
        for doc in mbx_chat.find({}).sort("ts", -1).limit(200):
            msgs = doc.get("msgs") or []
            last = msgs[-1] if msgs else {}
            unread = sum(1 for m in msgs if m.get("f") == "u" and not m.get("ra", False))
            items.append({
                "name": str(doc.get("user") or doc.get("_id", "")),
                "last": _msg_view(last),
                "unread": unread,
                "total": len(msgs),
                "ts": float(doc.get("ts", 0)),
            })
    except Exception:
        pass
    return web.json_response({"ok": True, "items": items})


async def _api_admin_chat_messages(request):
    """GET /admin/api/chat/messages?name=X&after=0 → ইনবক্স; টানার সময় ইউজারের
    মেসেজ 'পড়া' হয়ে যায় (ra=true) — আনরিড ব্যাজ তখনই নামে"""
    if not _admin_guarded(request):
        return web.json_response({"ok": False}, status=401)
    name = _clean_text(request.query.get("name"), 40)
    try:
        after = float(request.query.get("after", "0") or 0)
    except Exception:
        after = 0.0
    # 🛠 v6.0.2 ফিক্স: পুরনো APK-ও after মিলিসেকেন্ডে পাঠায় — সেকেন্ডে নামানো
    if after > 1e11:
        after /= 1000.0
    n_key = _name_norm(name)
    doc = _chat_load(n_key)
    msgs, unread_user = [], 0
    if doc:
        changed = False
        for m in doc.get("msgs") or []:
            if m.get("f") == "u" and not m.get("ra", False):
                unread_user += 1      # 🛠 v6.0.3: মার্ক করার আগেই গুনা হচ্ছে (আগে বড় বাগ — সবসময় ০ দেখাত)
                m["ra"] = True
                changed = True
            if float(m.get("ts", 0)) > after:
                msgs.append(_msg_view(m))
        if changed:
            doc["msgs"] = (doc.get("msgs") or [])[-MSG_CAP:]
            try:
                mbx_chat.replace_one({"_id": n_key}, doc)
            except Exception:
                pass
    return web.json_response({"ok": True, "msgs": msgs, "unread_user": unread_user})


async def _api_admin_chat_send(request):
    """POST /admin/api/chat/send — অ্যাডমিনের উত্তর (টেক্সট + ছবি/স্ক্রিনশট + ভয়েস)"""
    if not _admin_guarded(request):
        return web.json_response({"ok": False}, status=401)
    return await _chat_send_common(request, "a")


async def _api_admin_chat_seen(request):
    """POST /admin/api/chat/seen {name} → অ্যাডমিন ইউজারের মেসেজ পড়ল (APK থেকে)"""
    if not _admin_guarded(request):
        return web.json_response({"ok": False}, status=401)
    d = await _json_or_none(request) or {}
    n_key = _name_norm(_clean_text(d.get("name"), 40))
    doc = _chat_load(n_key)
    if doc:
        msgs = doc.get("msgs") or []
        ch = False
        for m in msgs:
            if m.get("f") == "u" and not m.get("ra", False):
                m["ra"] = True
                ch = True
        if ch:
            doc["msgs"] = msgs
            try:
                mbx_chat.replace_one({"_id": n_key}, doc)
            except Exception:
                pass
    return web.json_response({"ok": True})


async def _api_admin_unread_total(request):
    """GET /admin/api/unread-total → সব চ্যাট মিলিয়ে ইউজার-মেসেজ আনরিড (APK ব্যাজের জন্য)"""
    if not _admin_guarded(request):
        return web.json_response({"ok": False}, status=401)
    n = 0
    try:
        for doc in mbx_chat.find({}, {"msgs": 1}):
            for m in doc.get("msgs") or []:
                if m.get("f") == "u" and not m.get("ra", False):
                    n += 1
    except Exception:
        pass
    return web.json_response({"ok": True, "n": n})


# ════════════════════ 🔔 v6.0.3 — ইনস্ট্যান্ট-নোটিফিকেশন পোল (দুই অ্যাপের সার্ভিস) ════════════════════

def _after_param(request, key: str) -> float:
    try:
        v = float(request.query.get(key, "0") or 0)
    except Exception:
        v = 0.0
    if v > 1e11:          # পুরনো ক্লায়েন্ট মিলিসেকেন্ডে পাঠালে সেকেন্ডে নামাও
        v /= 1000.0
    return v


async def _api_notify_poll(request):
    """GET /api/notify/poll?name=X&after_chat=ts&after_req=ts
    ইউজার-অ্যাপের ফোরগ্রাউন্ড-সার্ভিস ~১০ সেকেন্ডে একবার এটা ডাকে —
    ① অ্যাডমিনের আনরিড মেসেজ (সংখ্যা + সর্বশেষ মেসেজের প্রিভিউ)
    ② 'হয়ে-গেছে' রিকোয়েস্ট (done_ts > after_req) — টাইটেল/pid-সহ"""
    name = _clean_text(request.query.get("name"), 40)
    after_chat = _after_param(request, "after_chat")
    after_req = _after_param(request, "after_req")
    out = {"ok": True, "chat_n": 0, "chat_last_ts": 0.0, "chat_last": None, "req_done": []}
    if not name:
        return web.json_response(out)
    n_key = _name_norm(name)
    try:
        doc = _chat_load(n_key)
        if doc:
            last_a = None
            for m in doc.get("msgs") or []:
                if m.get("f") == "a" and not m.get("ru", False):
                    out["chat_n"] += 1
                    if float(m.get("ts", 0)) > out["chat_last_ts"]:
                        out["chat_last_ts"] = float(m.get("ts", 0))
                        last_a = m
            if last_a is not None and out["chat_last_ts"] > after_chat:
                out["chat_last"] = _msg_view(last_a)
        _scan_requests()
        cur = mbx_req.find({"name_n": n_key, "status": "done",
                            "done_ts": {"$gt": after_req}}).sort("done_ts", -1).limit(10)
        for r in cur:
            out["req_done"].append({
                "id": str(r.get("_id", "")),
                "movie": str(r.get("movie", "")),
                "movie_title": str(r.get("movie_title", "")),
                "pid": str(r.get("pid", "")),
                "done_ts": float(r.get("done_ts", 0)),
            })
    except Exception:
        pass
    return web.json_response(out)


async def _api_admin_notify_poll(request):
    """GET /admin/api/notify/poll?after_req=ts (কুকি-গার্ডেড)
    অ্যাডমিন-অ্যাপের সার্ভিস ~১০ সেকেন্ডে ডাকে —
    ① ইউজার-মেসেজের মিলিত আনরিড
    ② নতুন pending রিকোয়েস্ট (ts > after_req) — নাম+মুভি প্রিভিউসহ"""
    if not _admin_guarded(request):
        return web.json_response({"ok": False}, status=401)
    after_req = _after_param(request, "after_req")
    out = {"ok": True, "unread_n": 0, "new_req_n": 0, "new_req": None}
    try:
        for doc in mbx_chat.find({}, {"msgs": 1}):
            for m in doc.get("msgs") or []:
                if m.get("f") == "u" and not m.get("ra", False):
                    out["unread_n"] += 1
        cur = mbx_req.find({"status": "pending", "ts": {"$gt": after_req}}).sort("ts", -1).limit(10)
        latest = None
        for r in cur:
            out["new_req_n"] += 1
            if latest is None or float(r.get("ts", 0)) > float(latest.get("ts", 0)):
                latest = r
        if latest is not None:
            out["new_req"] = {
                "name": str(latest.get("name", "")),
                "movie": str(latest.get("movie", "")),
                "ts": float(latest.get("ts", 0)),
            }
    except Exception:
        pass
    return web.json_response(out)


# ════════════════ 🗑 v6.0.4 — শুধু-অ্যাডমিন মেসেজ-ডিলিট / চ্যাট-ক্লিন ════════════════
# ইউজারের কোনো ডিলিট-অনুমতি নেই — তিনটা রুটই কুকি-গার্ডেড।
#   ① একটা নির্দিষ্ট মেসেজ ডিলিট (unique mid ধরে)
#   ② এক ইউজারের পুরো চ্যাট খালি
#   ③ সব ইউজারের সব চ্যাট — টোটালি ক্লিন

async def _api_admin_chat_msg_delete(request):
    """POST /admin/api/chat/msg/delete {name, mid} → ওই এক মেসেজ মুছে যাবে ($pull)"""
    if not _admin_guarded(request):
        return web.json_response({"ok": False}, status=401)
    d = await _json_or_none(request) or {}
    name = _clean_text(d.get("name"), 40)
    mid = _clean_text(d.get("mid"), 20)
    if not name or not mid:
        return web.json_response({"ok": False, "err": "name/mid নেই"}, status=400)
    try:
        r = mbx_chat.update_one({"_id": _name_norm(name)}, {"$pull": {"msgs": {"mid": mid}}})
        return web.json_response({"ok": True,
                                  "removed": int(getattr(r, "modified_count", 0) or 0)})
    except Exception:
        return web.json_response({"ok": False, "err": "সার্ভারে সমস্যা"}, status=500)


async def _api_admin_chat_clear(request):
    """POST /admin/api/chat/clear {name} → ওই ইউজারের পুরো চ্যাট খালি (আনরিডও শূন্য)"""
    if not _admin_guarded(request):
        return web.json_response({"ok": False}, status=401)
    d = await _json_or_none(request) or {}
    name = _clean_text(d.get("name"), 40)
    if not name:
        return web.json_response({"ok": False, "err": "name নেই"}, status=400)
    try:
        mbx_chat.update_one({"_id": _name_norm(name)},
                            {"$set": {"msgs": [], "ts": _now()}})
        return web.json_response({"ok": True})
    except Exception:
        return web.json_response({"ok": False, "err": "সার্ভারে সমস্যা"}, status=500)


async def _api_admin_chat_delete(request):
    """POST /admin/api/chat/delete {name} → ইউজারকে চ্যাট-তালিকা থেকেই মুছে ফেলা
    (পুরো চ্যাট-ডকুমেন্ট delete — মেসেজসহ সব চলে যাবে, লিস্টে আর দেখা যাবে না)"""
    if not _admin_guarded(request):
        return web.json_response({"ok": False}, status=401)
    d = await _json_or_none(request) or {}
    name = _clean_text(d.get("name"), 40)
    if not name:
        return web.json_response({"ok": False, "err": "name নেই"}, status=400)
    try:
        r = mbx_chat.delete_one({"_id": _name_norm(name)})
        return web.json_response({"ok": True,
                                  "removed": int(getattr(r, "deleted_count", 0) or 0)})
    except Exception:
        return web.json_response({"ok": False, "err": "সার্ভারে সমস্যা"}, status=500)


async def _api_admin_chats_clear_all(request):
    """POST /admin/api/chats/clear-all → সব ইউজারের সব চ্যাট মুছে টোটালি ক্লিন"""
    if not _admin_guarded(request):
        return web.json_response({"ok": False}, status=401)
    try:
        r = mbx_chat.delete_many({})
        return web.json_response({"ok": True,
                                  "removed_chats": int(getattr(r, "deleted_count", 0) or 0)})
    except Exception:
        return web.json_response({"ok": False, "err": "সার্ভারে সমস্যা"}, status=500)


# ────────────────────────── রুট টেবিল ──────────────────────────
mbx_routes = web.RouteTableDef()
mbx_routes.post("/api/request")(_api_request_submit)
mbx_routes.get("/api/app/requests/check")(_api_request_check)
mbx_routes.post("/api/chat/send")(_api_chat_send)
mbx_routes.get("/api/chat/messages")(_api_chat_messages)
mbx_routes.post("/api/chat/seen")(_api_chat_seen)
mbx_routes.get("/api/chat/unread")(_api_chat_unread)
mbx_routes.get("/api/notify/poll")(_api_notify_poll)
mbx_routes.get("/media/{mid}")(_media_serve)
mbx_routes.get("/admin/api/verify")(_api_admin_verify)
mbx_routes.get("/admin/api/requests")(_api_admin_requests)
mbx_routes.post("/admin/api/requests/act")(_api_admin_request_act)
mbx_routes.get("/admin/api/chats")(_api_admin_chats)
mbx_routes.get("/admin/api/chat/messages")(_api_admin_chat_messages)
mbx_routes.post("/admin/api/chat/send")(_api_admin_chat_send)
mbx_routes.post("/admin/api/chat/seen")(_api_admin_chat_seen)
mbx_routes.get("/admin/api/unread-total")(_api_admin_unread_total)
mbx_routes.get("/admin/api/notify/poll")(_api_admin_notify_poll)
mbx_routes.post("/admin/api/chat/msg/delete")(_api_admin_chat_msg_delete)
mbx_routes.post("/admin/api/chat/clear")(_api_admin_chat_clear)
mbx_routes.post("/admin/api/chat/delete")(_api_admin_chat_delete)
mbx_routes.post("/admin/api/chats/clear-all")(_api_admin_chats_clear_all)
