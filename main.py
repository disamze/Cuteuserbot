import ast
import asyncio
import logging
import operator
import os
import random
import re
import string
import time
from aiohttp import ClientSession, web
from telethon import TelegramClient, events, functions, types
from telethon.errors import (
    AuthKeyUnregisteredError,
    ChatWriteForbiddenError,
    FloodWaitError,
    PhoneCodeExpiredError,
    PhoneCodeInvalidError,
    PhoneNumberInvalidError,
    SessionPasswordNeededError,
    SlowModeWaitError,
    UserDeactivatedBanError,
)
from telethon.sessions import StringSession

# ==========================================================
# 1. CONFIGURATION & AUTO-REPLY MESSAGES (EDIT HERE)
# ==========================================================
API_ID = int(os.environ.get("API_ID", 0))
API_HASH = os.environ.get("API_HASH", "")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
OWNER_ID = int(os.environ.get("OWNER_ID", 0))
STRING_SESSION = os.environ.get("STRING_SESSION", "")
PORT = int(os.environ.get("PORT", 8080))
RENDER_EXTERNAL_URL = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")

# Active Funstat mirror bot username (can also be changed live with .setfunstat @BotUsername)
FUNSTAT_BOT = os.environ.get("FUNSTAT_BOT", "@Funstaticbbot").strip()
FUNSTAT_TIMEOUT = int(os.environ.get("FUNSTAT_TIMEOUT", 12))

DEVELOPER = "𝓐𝓭𝓲𝓽𝓲"
BOT_NAME = "𝓐𝓭𝓲𝓽𝓲 𝓤𝓼𝓮𝓻𝓫𝓸𝓽"
CMD_PREFIX = "."

# Add your direct auto-reply texts below (no trigger words needed).
# Empty "" lines are automatically ignored.
AUTO_REPLY_MESSAGES: list[str] = [
    "",
    "",
    "",
    "",
]

# "cycle" -> sends in order and loops | "random" -> picks randomly
AUTO_REPLY_MODE: str = "cycle"

# Default parallel workers for .sspam / .rsspam (1–15)
DEFAULT_SUPER_SPAM_WORKERS: int = 6

# ==========================================================
# 2. UNICODE FONT ENGINE (20 STYLES — SKIPS @USERNAMES & EMOJIS)
# ==========================================================
_MENTION_RE = re.compile(r"((?<![A-Za-z0-9_])@[A-Za-z0-9_]+)")
_ASCII_RUN_RE = re.compile(r"[A-Za-z0-9]+(?:[ \t.,!?;:'\"-]+[A-Za-z0-9]+)*")


def _make_range_map(upper_start: int, lower_start: int, digit_start: int | None = None) -> dict[int, str]:
    mapping = {}
    for i, ch in enumerate(string.ascii_uppercase):
        mapping[ord(ch)] = chr(upper_start + i)
    for i, ch in enumerate(string.ascii_lowercase):
        mapping[ord(ch)] = chr(lower_start + i)
    if digit_start is not None:
        for i, ch in enumerate(string.digits):
            mapping[ord(ch)] = chr(digit_start + i)
    return mapping


def _make_str_map(upper: str = "", lower: str = "", digits: str = "") -> dict[int, str]:
    mapping = {}
    if upper:
        for src, dst in zip(string.ascii_uppercase, upper):
            mapping[ord(src)] = dst
    if lower:
        for src, dst in zip(string.ascii_lowercase, lower):
            mapping[ord(src)] = dst
    if digits:
        for src, dst in zip(string.digits, digits):
            mapping[ord(src)] = dst
    return mapping


_BUBBLE_MAP = _make_range_map(0x24B6, 0x24D0)
_BUBBLE_MAP[ord("0")] = "⓪"
for _i in range(1, 10):
    _BUBBLE_MAP[ord(str(_i))] = chr(0x2460 + _i - 1)

_DARK_BUBBLE_CHARS = "🅐🅑🅒🅓🅔🅕🅖🅗🅘🅙🅚🅛🅜🅝🅞🅟🅠🅡🅢🅣🅤🅥🅦🅧🅨🅩"
_SQUARE_CHARS = "🄰🄱🄲🄳🄴🄵🄶🄷🄸🄹🄺🄻🄼🄽🄾🄿🅀🅁🅂🅃🅄🅅🅆🅇🅈🅉"
_DARK_SQUARE_CHARS = "🅰🅱🅲🅳🅴🅵🅶🅷🅸🅹🅺🅻🅼🅽🅾🅿🆀🆁🆂🆃🆄🆅🆆🆇🆈🆉"

FONT_TABLES: dict[str, dict[int, str]] = {
    "script": _make_range_map(0x1D4D0, 0x1D4EA),
    "cursive": _make_str_map(
        upper="𝒜ℬ𝒞𝒟ℰℱ𝒢ℋℐ𝒥𝒦ℒℳ𝒩𝒪𝒫𝒬ℛ𝒮𝒯𝒰𝒱𝒲𝒳𝒴𝒵",
        lower="𝒶𝒷𝒸𝒹ℯ𝒻ℊ𝒽𝒾𝒿𝓀𝓁𝓂𝓃ℴ𝓅𝓆𝓇𝓈𝓉𝓊𝓋𝓌𝓍𝓎𝓏",
    ),
    "bold": _make_range_map(0x1D400, 0x1D41A, 0x1D7CE),
    "bolditalic": _make_range_map(0x1D468, 0x1D482),
    "sans": _make_range_map(0x1D5D4, 0x1D5EE, 0x1D7EC),
    "sansitalic": _make_range_map(0x1D63C, 0x1D656),
    "mono": _make_range_map(0x1D670, 0x1D68A, 0x1D7F6),
    "fraktur": _make_range_map(0x1D56C, 0x1D586),
    "gothic": _make_str_map(
        upper="𝔄𝔅ℭ𝔇𝔈𝔉𝔊ℌℑ𝔍𝔎𝔏𝔐𝔑𝔒𝔓𝔔ℜ𝔖𝔗𝔘𝔙𝔚𝔛𝔜ℨ",
        lower="𝔞𝔟𝔠𝔡𝔢𝔣𝔤𝔥𝔦𝔧𝔨𝔩𝔪𝔫𝔬𝔭𝔮𝔯𝔰𝔱𝔲𝔳𝔴𝔵𝔶𝔷",
    ),
    "double": _make_str_map(
        upper="𝔸𝔹ℂ𝔻𝔼𝔽𝔾ℍ𝕀𝕁𝕂𝕃𝕄ℕ𝕆ℙℚℝ𝕊𝕋𝕌𝕍𝕎𝕏𝕐ℤ",
        lower="𝕒𝕓𝕔𝕕𝕖𝕗𝕘𝕙𝕚𝕛𝕜𝕝𝕞𝕟𝕠𝕡𝕢𝕣𝕤𝕥𝕦𝕧𝕨𝕩𝕪𝕫",
        digits="𝟘𝟙𝟚𝟛𝟜𝟝𝟞𝟟𝟠𝟡",
    ),
    "wide": _make_range_map(0xFF21, 0xFF41, 0xFF10),
    "bubble": _BUBBLE_MAP,
    "darkbubble": _make_str_map(upper=_DARK_BUBBLE_CHARS, lower=_DARK_BUBBLE_CHARS),
    "square": _make_str_map(upper=_SQUARE_CHARS, lower=_SQUARE_CHARS),
    "darksquare": _make_str_map(upper=_DARK_SQUARE_CHARS, lower=_DARK_SQUARE_CHARS),
    "smallcaps": _make_str_map(lower="ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ"),
    "tiny": _make_str_map(
        upper="ᴬᴮᶜᴰᴱᶠᴳᴴᴵᴶᴷᴸᴹᴺᴼᴾQᴿˢᵀᵁⱽᵂˣʸᶻ",
        lower="ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖᵠʳˢᵗᵘᵛʷˣʸᶻ",
        digits="⁰¹²³⁴⁵⁶⁷⁸⁹",
    ),
}

_FLIP_MAP = _make_str_map(
    upper="∀qƆpƎℲפHIſʞ˥WNOԀQɹS┴∩ΛMX⅄Z",
    lower="ɐqɔpǝɟƃɥᴉɾʞlɯuodbɹsʇnʌʍxʎz",
    digits="0ƖᄅƐㄣϛ9ㄥ86",
)

SPECIAL_FONTS = ("strike", "underline", "flip")
ALL_FONT_NAMES = list(FONT_TABLES.keys()) + list(SPECIAL_FONTS)


def _style_segment(segment: str, style: str) -> str:
    if style == "strike":
        return "".join(ch + "\u0336" if (ch.isascii() and not ch.isspace()) else ch for ch in segment)
    if style == "underline":
        return "".join(ch + "\u0332" if (ch.isascii() and not ch.isspace()) else ch for ch in segment)
    if style == "flip":
        return _ASCII_RUN_RE.sub(lambda m: m.group(0).translate(_FLIP_MAP)[::-1], segment)
    table = FONT_TABLES.get(style)
    return segment.translate(table) if table else segment


def convert_font(text: str, style: str = "script") -> str:
    style = style.lower()
    if style not in FONT_TABLES and style not in SPECIAL_FONTS:
        return text

    parts = _MENTION_RE.split(text)
    out = []
    for idx, part in enumerate(parts):
        if not part:
            continue
        if idx % 2 == 1:
            out.append(part)
        else:
            out.append(_style_segment(part, style))
    return "".join(out)


def get_font_preview(sample: str = "Aditi") -> str:
    return "\n".join(f"• `{name}` → {convert_font(sample, name)}" for name in ALL_FONT_NAMES)


# ==========================================================
# 3. RUNTIME STATE & HELPERS
# ==========================================================
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("AditiUserbot")

STATE = {
    "me_id": 0,
    "start_time": time.time(),
    "last_heartbeat": 0.0,
    "reconnect_count": 0,
    # Auto-Font
    "font_enabled": True,
    "font_style": "script",
    "skip_font_chats": set(),   # Chat IDs where Auto-Font must never trigger (e.g. Funstat DM)
    "skip_font_texts": set(),   # Internal output chunks exempt from Auto-Font
    # Funstat Integration
    "funstat_bot": FUNSTAT_BOT,
    # Spam & Super Spam
    "spam_active": False,
    "spam_task": None,
    "super_spam_workers": DEFAULT_SUPER_SPAM_WORKERS,
    # Instant Target Auto-Reply
    "ar_messages": [m.strip() for m in AUTO_REPLY_MESSAGES if m.strip()],
    "ar_mode": AUTO_REPLY_MODE if AUTO_REPLY_MODE in ("cycle", "random") else "cycle",
    "ar_users": set(),
    "ar_user_custom": {},
    "ar_user_index": {},
    "ar_dm_all": False,
    # Auto-React
    "autoreact_global": False,
    "autoreact_emoji": "❤️",
    "autoreact_chats": {},
    "autoreact_users": {},
    # AFK
    "afk_enabled": False,
    "afk_reason": "",
    "afk_since": 0.0,
    "afk_notified": set(),
}

funstat_lock = asyncio.Lock()

_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,
}


def _safe_eval_math(expr: str):
    def _eval(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
            return _SAFE_OPS[type(node.op)](_eval(node.left), _eval(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPS:
            return _SAFE_OPS[type(node.op)](_eval(node.operand))
        raise ValueError("Unsupported expression")

    return _eval(ast.parse(expr, mode="eval").body)


def _format_uptime(seconds: float) -> str:
    secs = int(seconds)
    days, secs = divmod(secs, 86400)
    hours, secs = divmod(secs, 3600)
    mins, secs = divmod(secs, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if mins:
        parts.append(f"{mins}m")
    parts.append(f"{secs}s")
    return " ".join(parts)


def _format_user_status(status) -> str:
    if isinstance(status, types.UserStatusOnline):
        return "Online"
    if isinstance(status, types.UserStatusOffline):
        return f"Last seen `{status.was_online.strftime('%Y-%m-%d %H:%M UTC')}`"
    if isinstance(status, types.UserStatusRecently):
        return "Recently"
    if isinstance(status, types.UserStatusLastWeek):
        return "Within a week"
    if isinstance(status, types.UserStatusLastMonth):
        return "Within a month"
    return "Hidden / Unknown"


def _next_auto_reply_text(user_id: int) -> str:
    if user_id in STATE["ar_user_custom"]:
        return STATE["ar_user_custom"][user_id]
    msgs = STATE["ar_messages"]
    if not msgs:
        return ""
    if STATE["ar_mode"] == "random":
        return random.choice(msgs)
    idx = STATE["ar_user_index"].get(user_id, 0) % len(msgs)
    STATE["ar_user_index"][user_id] = idx + 1
    return msgs[idx]


async def _fire_and_ignore_flood(coro) -> None:
    try:
        await coro
    except FloodWaitError:
        pass
    except Exception:
        pass


# ==========================================================
# 4. FUNSTAT BOT BRIDGE (LIVE DM CONVERSATION)
# ==========================================================
_LOADING_MARKERS = (
    "search",
    "loading",
    "wait",
    "processing",
    "⏳",
    "🔍",
    "поиск",
    "загруз",
    "подожд",
)


def _looks_like_loading(text: str) -> bool:
    low = text.lower()
    if len(text) < 120 and any(m in low for m in _LOADING_MARKERS):
        return True
    return False


async def query_funstat_bot(client: TelegramClient, query_value: str) -> tuple[bool, str]:
    """
    Sends a user ID or @username to the configured Funstat bot in DM,
    waits for the final report (handling both edited loading messages and follow-up replies),
    and returns (success, report_text).
    """
    bot_username = (STATE["funstat_bot"] or "").strip()
    if not bot_username:
        return False, "No Funstat bot set. Run `.setfunstat @BotUsername`."

    async with funstat_lock:
        try:
            bot_entity = await client.get_entity(bot_username)
        except Exception as exc:
            return (
                False,
                f"Could not reach `{bot_username}` (`{type(exc).__name__}`). "
                f"Update the active mirror with `.setfunstat @NewFunstatBot`.",
            )

        # Protect the Funstat DM from Auto-Font edits
        STATE["skip_font_chats"].add(bot_entity.id)

        try:
            async with client.conversation(bot_entity, timeout=FUNSTAT_TIMEOUT) as conv:
                await conv.send_message(query_value)
                reply = await conv.get_response()
                report = (reply.raw_text or "").strip()

                # If Funstat sends a "Searching..." message first, wait for either an edit or a 2nd message
                if _looks_like_loading(report) or not report:
                    edit_task = asyncio.create_task(conv.get_edit(message=reply, timeout=8))
                    next_task = asyncio.create_task(conv.get_response(timeout=8))
                    done, pending = await asyncio.wait(
                        {edit_task, next_task},
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    for task in pending:
                        task.cancel()
                    for task in done:
                        try:
                            updated = task.result()
                            if updated and (updated.raw_text or "").strip():
                                report = updated.raw_text.strip()
                        except Exception:
                            pass

                try:
                    await client.send_read_acknowledge(bot_entity)
                except Exception:
                    pass

                if not report:
                    return False, f"`{bot_username}` returned an empty response."
                return True, report

        except asyncio.TimeoutError:
            return (
                False,
                f"`{bot_username}` did not respond within `{FUNSTAT_TIMEOUT}s`. "
                f"Make sure you sent `/start` to `{bot_username}` once, or update the mirror with `.setfunstat`.",
            )
        except Exception as exc:
            return False, f"Funstat lookup error: `{exc}`"


async def fetch_full_telegram_info(client: TelegramClient, user: types.User) -> str:
    """Fetches complete native Telegram metadata via GetFullUserRequest."""
    bio = "None"
    common_chats = "N/A"
    photo_count = 0

    try:
        full = await client(functions.users.GetFullUserRequest(user))
        if getattr(full, "full_user", None):
            bio = (full.full_user.about or "").strip() or "None"
            common_chats = str(getattr(full.full_user, "common_chats_count", 0))
    except Exception:
        pass

    try:
        photos = await client.get_profile_photos(user, limit=1)
        photo_count = getattr(photos, "total", len(photos))
    except Exception:
        pass

    full_name = f"{user.first_name or ''} {user.last_name or ''}".strip() or "Deleted / Hidden"
    uname = f"@{user.username}" if getattr(user, "username", None) else "None"
    dc_id = getattr(getattr(user, "photo", None), "dc_id", "N/A")
    status_str = _format_user_status(getattr(user, "status", None))

    flags = []
    if getattr(user, "premium", False):
        flags.append("Premium")
    if getattr(user, "verified", False):
        flags.append("Verified")
    if getattr(user, "bot", False):
        flags.append("Bot")
    if getattr(user, "scam", False):
        flags.append("Scam")
    if getattr(user, "fake", False):
        flags.append("Fake")
    if getattr(user, "restricted", False):
        flags.append("Restricted")
    flags_str = ", ".join(flags) if flags else "Standard"

    lines = [
        "**Telegram Profile Info**",
        f"• **Name:** [{full_name}](tg://user?id={user.id})",
        f"• **User ID:** `{user.id}`",
        f"• **Username:** {uname}",
        f"• **Status:** {status_str}",
        f"• **DC ID:** `{dc_id}` | **Photos:** `{photo_count}` | **Common Groups:** `{common_chats}`",
        f"• **Flags:** `{flags_str}`",
        f"• **Bio:** {bio}",
    ]
    return "\n".join(lines)


# ==========================================================
# 5. SUPER SPAM ENGINE (CONCURRENT + PROPER FLOODWAIT HANDLER)
# ==========================================================
async def _interruptible_sleep(seconds: float) -> None:
    deadline = time.monotonic() + seconds
    while STATE["spam_active"]:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        await asyncio.sleep(min(0.25, remaining))


async def run_super_spam(
    client: TelegramClient,
    chat_id: int,
    payload,
    count: int,
    workers: int | None = None,
    reply_to: int | None = None,
) -> dict[str, int]:
    worker_count = max(1, min(workers or STATE["super_spam_workers"], count, 15))
    remaining = count
    sent = 0
    flood_hits = 0

    flood_gate = asyncio.Event()
    flood_gate.set()
    flood_lock = asyncio.Lock()
    abort_flag = False

    async def _worker() -> None:
        nonlocal remaining, sent, flood_hits, abort_flag
        while STATE["spam_active"] and not abort_flag:
            await flood_gate.wait()
            if not STATE["spam_active"] or abort_flag or remaining <= 0:
                break

            remaining -= 1
            try:
                await client.send_message(chat_id, payload, reply_to=reply_to)
                sent += 1
            except (FloodWaitError, SlowModeWaitError) as err:
                remaining += 1
                flood_hits += 1
                wait_sec = err.seconds + 0.5
                async with flood_lock:
                    if flood_gate.is_set() and STATE["spam_active"]:
                        flood_gate.clear()
                        log.warning(
                            "SuperSpam hit %s (%ss). Pausing %s workers...",
                            type(err).__name__,
                            err.seconds,
                            worker_count,
                        )
                        try:
                            await _interruptible_sleep(wait_sec)
                        finally:
                            flood_gate.set()
            except ChatWriteForbiddenError:
                abort_flag = True
                break
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.debug("SuperSpam worker error: %s", exc)
                await asyncio.sleep(0.1)

    STATE["spam_active"] = True
    tasks = [asyncio.create_task(_worker()) for _ in range(worker_count)]
    try:
        await asyncio.gather(*tasks, return_exceptions=True)
    finally:
        for t in tasks:
            if not t.done():
                t.cancel()
        STATE["spam_active"] = False
        STATE["spam_task"] = None

    return {"sent": sent, "requested": count, "flood_hits": flood_hits}


# ==========================================================
# 6. USERBOT COMMANDS & AUTOMATION HANDLERS
# ==========================================================
def register_userbot_handlers(client: TelegramClient) -> None:
    client.flood_sleep_threshold = 0
    p = "\\" + CMD_PREFIX

    # --- AUTO-FONT (SKIPS @USERNAMES, EMOJIS, STICKERS, FUNSTAT DM) & AFK RESET ---
    @client.on(events.NewMessage(outgoing=True))
    async def auto_font_and_afk_reset(event):
        text = event.raw_text or ""

        if STATE["afk_enabled"] and not text.startswith(f"{CMD_PREFIX}afk"):
            elapsed = _format_uptime(time.time() - STATE["afk_since"])
            STATE["afk_enabled"] = False
            STATE["afk_reason"] = ""
            STATE["afk_notified"].clear()
            notice = await event.respond(f"Back online after `{elapsed}`.")
            await asyncio.sleep(4)
            await notice.delete()

        if (
            not STATE["font_enabled"]
            or STATE["spam_active"]
            or event.sticker
            or event.chat_id in STATE["skip_font_chats"]
            or not text
            or text.startswith(CMD_PREFIX)
            or event.forward
            or text in STATE["ar_messages"]
            or text in STATE["ar_user_custom"].values()
            or text in STATE["skip_font_texts"]
        ):
            STATE["skip_font_texts"].discard(text)
            return

        styled = convert_font(text, STATE["font_style"])
        if styled != text:
            asyncio.create_task(_fire_and_ignore_flood(event.edit(styled)))

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}font(?:\s+(.*))?$"))
    async def font_cmd(event):
        arg = (event.pattern_match.group(1) or "").strip().lower()
        if not arg:
            status = "ON" if STATE["font_enabled"] else "OFF"
            return await event.edit(
                f"**Auto-Font:** `{status}` | **Style:** `{STATE['font_style']}` (`{len(ALL_FONT_NAMES)}` styles)\n"
                f"Usage: `.font on` | `.font off` | `.font list` | `.font <style>`"
            )
        if arg == "on":
            STATE["font_enabled"] = True
            return await event.edit(f"Auto-Font **enabled** (`{STATE['font_style']}`).")
        if arg == "off":
            STATE["font_enabled"] = False
            return await event.edit("Auto-Font **disabled**.")
        if arg == "list":
            return await event.edit(f"**Available Fonts ({len(ALL_FONT_NAMES)}):**\n\n{get_font_preview()}")
        if arg in ALL_FONT_NAMES:
            STATE["font_style"] = arg
            STATE["font_enabled"] = True
            return await event.edit(convert_font(f"Font set to {arg}", arg))
        await event.edit(f"Unknown font `{arg}`. Send `.font list` to view all {len(ALL_FONT_NAMES)} fonts.")

    # --- FUNSTAT-POWERED FULL USER INFO (.info & .setfunstat) ---
    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}setfunstat(?:\s+(@?[A-Za-z0-9_]+))?$"))
    async def set_funstat_cmd(event):
        arg = (event.pattern_match.group(1) or "").strip()
        if not arg:
            return await event.edit(
                f"**Current Funstat Bot:** `{STATE['funstat_bot'] or '(not set)'}`\n"
                f"Usage: `.setfunstat @BotUsername`"
            )
        username = arg if arg.startswith("@") else f"@{arg}"
        STATE["funstat_bot"] = username
        await event.edit(
            f"Funstat bot updated to **`{username}`**.\n"
            f"Make sure you have pressed **Start** (`/start`) in `{username}` at least once."
        )

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}info(?:\s+(.+))?$"))
    async def info_cmd(event):
        arg = (event.pattern_match.group(1) or "").strip()
        replied = await event.get_reply_message()
        user = None
        funstat_query = ""

        await event.edit(f"Fetching Telegram & Funstat data (`{STATE['funstat_bot']}`)...")

        # Resolve target user: explicit argument > replied message > self
        if arg:
            lookup = int(arg) if arg.isdigit() else arg
            try:
                entity = await client.get_entity(lookup)
                if isinstance(entity, types.User):
                    user = entity
                    funstat_query = str(entity.id)
                else:
                    funstat_query = str(getattr(entity, "id", arg))
            except Exception:
                # Even if Telegram cannot resolve the ID locally, Funstat may still have records
                funstat_query = arg
        elif replied:
            sender = await replied.get_sender()
            if isinstance(sender, types.User):
                user = sender
                funstat_query = str(sender.id)
            elif replied.sender_id:
                funstat_query = str(replied.sender_id)
        else:
            user = await client.get_me()
            funstat_query = str(user.id)

        if not funstat_query:
            return await event.edit("Could not identify a target user. Reply to a user or use `.info @username` / `.info <id>`.")

        # Run native Telegram full lookup and Funstat bot lookup concurrently
        tg_task = fetch_full_telegram_info(client, user) if user else None
        fs_task = query_funstat_bot(client, funstat_query)

        if tg_task:
            tg_section, (fs_ok, fs_report) = await asyncio.gather(tg_task, fs_task)
        else:
            tg_section = f"**Telegram Profile Info**\n• **Query:** `{funstat_query}` (Not cached locally in Telegram)"
            fs_ok, fs_report = await fs_task

        fs_header = f"**Funstat Report ({STATE['funstat_bot']})**"
        combined = f"{tg_section}\n\n{'—' * 20}\n{fs_header}\n{fs_report}"

        # Respect Telegram's 4096-character limit cleanly
        if len(combined) <= 4096:
            await event.edit(combined, link_preview=False)
        else:
            part1 = combined[:4000]
            part2 = combined[4000:8000]
            await event.edit(part1, link_preview=False)
            if part2:
                STATE["skip_font_texts"].add(part2)
                await client.send_message(event.chat_id, part2, reply_to=event.id, link_preview=False)

    # --- INSTANT TARGET AUTO-REPLY (ZERO DELAY / NO FLOODWAIT SLEEP) ---
    @client.on(events.NewMessage(incoming=True))
    async def instant_auto_reply_listener(event):
        uid = event.sender_id
        if not uid or uid == STATE["me_id"]:
            return

        if uid in STATE["ar_users"] or uid in STATE["ar_user_custom"]:
            reply_text = _next_auto_reply_text(uid)
            if reply_text:
                asyncio.create_task(_fire_and_ignore_flood(event.reply(reply_text)))
            return

        if STATE["ar_dm_all"] and event.is_private:
            sender = await event.get_sender()
            if sender and not getattr(sender, "bot", False):
                reply_text = _next_auto_reply_text(uid)
                if reply_text:
                    asyncio.create_task(_fire_and_ignore_flood(event.reply(reply_text)))

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}(?:ar|autoreply)(?:\s+(.*))?$"))
    async def autoreply_cmd(event):
        raw = (event.pattern_match.group(1) or "").strip()
        replied = await event.get_reply_message()

        parts = raw.split(maxsplit=1)
        sub = parts[0].lower() if parts else ""
        val = parts[1].strip() if len(parts) > 1 else ""

        if sub == "add":
            if not val and replied:
                val = (replied.raw_text or "").strip()
            if not val:
                return await event.edit("Usage: `.ar add <text>` or reply to a message with `.ar add`.")
            STATE["ar_messages"].append(val)
            return await event.edit(f"Added auto-reply `#{len(STATE['ar_messages'])}`:\n`{val}`")

        if replied and sub not in ("del", "list", "mode", "dm", "stop", "clear"):
            uid = replied.sender_id
            if not uid or uid == STATE["me_id"]:
                return await event.edit("Cannot target yourself or an anonymous message.")

            if raw.lower() == "off":
                STATE["ar_users"].discard(uid)
                STATE["ar_user_custom"].pop(uid, None)
                return await event.edit(f"Auto-Reply **stopped** for `{uid}`.")

            if raw:
                STATE["ar_user_custom"][uid] = raw
                STATE["ar_users"].add(uid)
                return await event.edit(f"Instant Auto-Reply **ON** for `{uid}`.\n**Text:** `{raw}`")

            if uid in STATE["ar_users"]:
                STATE["ar_users"].discard(uid)
                STATE["ar_user_custom"].pop(uid, None)
                return await event.edit(f"Auto-Reply **OFF** for `{uid}`.")

            if not STATE["ar_messages"]:
                return await event.edit(
                    "Your auto-reply list is empty. Add text in `main.py` (`AUTO_REPLY_MESSAGES`) "
                    "or run `.ar add <your text>` first."
                )
            STATE["ar_users"].add(uid)
            return await event.edit(
                f"Instant Auto-Reply **ON** for `{uid}` (`{len(STATE['ar_messages'])}` saved texts, mode: `{STATE['ar_mode']}`)."
            )

        if sub == "del" and val.isdigit():
            idx = int(val) - 1
            if 0 <= idx < len(STATE["ar_messages"]):
                removed = STATE["ar_messages"].pop(idx)
                return await event.edit(f"Removed `#{val}`: `{removed}`")
            return await event.edit("Invalid message number. Check `.ar list`.")

        if sub == "clear":
            STATE["ar_messages"].clear()
            return await event.edit("Cleared all saved auto-reply texts.")

        if sub == "stop":
            STATE["ar_users"].clear()
            STATE["ar_user_custom"].clear()
            STATE["ar_dm_all"] = False
            return await event.edit("Stopped auto-reply for all targeted users and DMs.")

        if sub == "mode" and val.lower() in ("cycle", "random"):
            STATE["ar_mode"] = val.lower()
            return await event.edit(f"Auto-Reply mode set to **`{STATE['ar_mode']}`**.")

        if sub == "dm" and val.lower() in ("on", "off"):
            STATE["ar_dm_all"] = val.lower() == "on"
            return await event.edit(f"All-DM Auto-Reply **`{'ON' if STATE['ar_dm_all'] else 'OFF'}`**.")

        if sub == "list" or not sub:
            lines = [
                "**Instant Auto-Reply Status**",
                f"• **Targeted Users:** `{len(STATE['ar_users'])}` {list(STATE['ar_users']) or ''}",
                f"• **All DMs:** `{'ON' if STATE['ar_dm_all'] else 'OFF'}` | **Mode:** `{STATE['ar_mode']}`\n",
                "**Saved Texts:**",
            ]
            if STATE["ar_messages"]:
                for i, msg in enumerate(STATE["ar_messages"], 1):
                    lines.append(f"`{i}.` {msg}")
            else:
                lines.append("_(empty — add in `AUTO_REPLY_MESSAGES` or `.ar add <text>`)_")
            lines.append(
                "\n**Usage:** Reply to a user with `.ar` or `.ar <custom text>` | "
                "`.ar add <text>` | `.ar del <no>` | `.ar mode cycle/random` | `.ar dm on/off` | `.ar stop`"
            )
            return await event.edit("\n".join(lines))

        await event.edit("Invalid `.ar` usage. Send `.ar` to view commands.")

    # --- STANDARD & SUPER SPAM SUITE ---
    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}(?:sspam|superspam)\s+(\d+)\s+(.+)$"))
    async def super_spam_cmd(event):
        if STATE["spam_active"]:
            return await event.edit("A spam task is already running. Send `.stopspam` first.")
        count = int(event.pattern_match.group(1))
        text = event.pattern_match.group(2)
        if count <= 0:
            return await event.edit("Count must be greater than 0.")
        reply_to = event.reply_to_msg_id
        await event.delete()
        STATE["spam_task"] = asyncio.create_task(
            run_super_spam(client, event.chat_id, text, count, reply_to=reply_to)
        )

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}rsspam\s+(\d+)$"))
    async def reply_super_spam_cmd(event):
        if STATE["spam_active"]:
            return await event.edit("A spam task is already running. Send `.stopspam` first.")
        replied = await event.get_reply_message()
        if not replied:
            return await event.edit("Reply to a message/media to super-spam it.")
        count = int(event.pattern_match.group(1))
        if count <= 0:
            return await event.edit("Count must be greater than 0.")
        await event.delete()
        STATE["spam_task"] = asyncio.create_task(
            run_super_spam(client, event.chat_id, replied, count)
        )

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}spamworkers(?:\s+(\d+))?$"))
    async def spam_workers_cmd(event):
        val = event.pattern_match.group(1)
        if not val:
            return await event.edit(
                f"**Super Spam Workers:** `{STATE['super_spam_workers']}` (Range: `1–15`)\n"
                f"Usage: `.spamworkers <number>`"
            )
        n = max(1, min(int(val), 15))
        STATE["super_spam_workers"] = n
        await event.edit(f"Super Spam parallel workers set to **`{n}`**.")

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}spam\s+(\d+)\s+(.+)$"))
    async def spam_cmd(event):
        count = int(event.pattern_match.group(1))
        text = event.pattern_match.group(2)
        await event.delete()
        STATE["spam_active"] = True
        try:
            for _ in range(count):
                if not STATE["spam_active"]:
                    break
                await _fire_and_ignore_flood(client.send_message(event.chat_id, text))
        finally:
            STATE["spam_active"] = False

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}dspam\s+(\d+(?:\.\d+)?)\s+(\d+)\s+(.+)$"))
    async def delay_spam_cmd(event):
        delay = float(event.pattern_match.group(1))
        count = int(event.pattern_match.group(2))
        text = event.pattern_match.group(3)
        await event.delete()
        STATE["spam_active"] = True
        try:
            for _ in range(count):
                if not STATE["spam_active"]:
                    break
                await _fire_and_ignore_flood(client.send_message(event.chat_id, text))
                await _interruptible_sleep(delay)
        finally:
            STATE["spam_active"] = False

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}rspam\s+(\d+)$"))
    async def reply_spam_cmd(event):
        replied = await event.get_reply_message()
        if not replied:
            return await event.edit("Reply to a message/media to repeat it.")
        count = int(event.pattern_match.group(1))
        await event.delete()
        STATE["spam_active"] = True
        try:
            for _ in range(count):
                if not STATE["spam_active"]:
                    break
                await _fire_and_ignore_flood(client.send_message(event.chat_id, replied))
        finally:
            STATE["spam_active"] = False

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}stopspam$"))
    async def stop_spam_cmd(event):
        STATE["spam_active"] = False
        task = STATE.get("spam_task")
        if task and not task.done():
            task.cancel()
        STATE["spam_task"] = None
        await event.edit("All spam stopped immediately.")

    # --- AUTO-REACT (Global, Per-Chat, Per-User) ---
    @client.on(events.NewMessage(incoming=True))
    async def auto_react_listener(event):
        emoji = None
        if event.sender_id in STATE["autoreact_users"]:
            emoji = STATE["autoreact_users"][event.sender_id]
        elif event.chat_id in STATE["autoreact_chats"]:
            emoji = STATE["autoreact_chats"][event.chat_id]
        elif STATE["autoreact_global"]:
            emoji = STATE["autoreact_emoji"]

        if emoji:
            asyncio.create_task(
                _fire_and_ignore_flood(
                    client(
                        functions.messages.SendReactionRequest(
                            peer=event.chat_id,
                            msg_id=event.id,
                            reaction=[types.ReactionEmoji(emoticon=emoji)],
                        )
                    )
                )
            )

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}autoreact(?:\s+(.*))?$"))
    async def autoreact_cmd(event):
        parts = (event.pattern_match.group(1) or "").strip().split()
        if not parts:
            return await event.edit(
                f"**Auto-React:** Global `{'ON' if STATE['autoreact_global'] else 'OFF'}` ({STATE['autoreact_emoji']}) | "
                f"Chats `{len(STATE['autoreact_chats'])}` | Users `{len(STATE['autoreact_users'])}`\n\n"
                f"Usage: `.autoreact on 🔥` | `.autoreact off` | `.autoreact chat ❤️` | `.autoreact user 😎` (reply)"
            )
        sub = parts[0].lower()
        emoji = parts[1] if len(parts) > 1 else STATE["autoreact_emoji"]

        if sub == "on":
            STATE["autoreact_global"] = True
            STATE["autoreact_emoji"] = emoji
            return await event.edit(f"Global Auto-React **ON** with {emoji}")
        if sub == "off":
            STATE["autoreact_global"] = False
            STATE["autoreact_chats"].clear()
            STATE["autoreact_users"].clear()
            return await event.edit("All Auto-React rules **OFF**.")
        if sub == "chat":
            if event.chat_id in STATE["autoreact_chats"] and len(parts) == 1:
                del STATE["autoreact_chats"][event.chat_id]
                return await event.edit("Chat Auto-React **OFF**.")
            STATE["autoreact_chats"][event.chat_id] = emoji
            return await event.edit(f"Chat Auto-React **ON** with {emoji}")
        if sub == "user":
            replied = await event.get_reply_message()
            if not replied:
                return await event.edit("Reply to a user to toggle user Auto-React.")
            uid = replied.sender_id
            if uid in STATE["autoreact_users"] and len(parts) == 1:
                del STATE["autoreact_users"][uid]
                return await event.edit(f"User Auto-React **OFF** for `{uid}`.")
            STATE["autoreact_users"][uid] = emoji
            return await event.edit(f"User Auto-React **ON** for `{uid}` with {emoji}")
        await event.edit("Invalid option. Send `.autoreact` for usage.")

    # --- PURGER (.purge all / .purge <no> / reply .purge / .del) ---
    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}purge(?:\s+(all|\d+))?$"))
    async def purge_cmd(event):
        arg = (event.pattern_match.group(1) or "").lower()
        chat_id = event.chat_id
        deleted_total = 0

        if arg == "all":
            await event.edit("Purging all of your messages in this chat...")
            batch = []
            async for msg in client.iter_messages(chat_id, from_user="me"):
                batch.append(msg.id)
                if len(batch) >= 100:
                    await _fire_and_ignore_flood(client.delete_messages(chat_id, batch))
                    deleted_total += len(batch)
                    batch.clear()
            if batch:
                await _fire_and_ignore_flood(client.delete_messages(chat_id, batch))
                deleted_total += len(batch)
            done = await client.send_message(chat_id, f"Purged `{deleted_total}` messages.")
            await asyncio.sleep(3)
            return await done.delete()

        if arg.isdigit():
            count = int(arg)
            if count <= 0:
                return await event.edit("Provide a number greater than 0.")
            msg_ids = [msg.id async for msg in client.iter_messages(chat_id, from_user="me", limit=count + 1)]
            for i in range(0, len(msg_ids), 100):
                chunk = msg_ids[i : i + 100]
                await _fire_and_ignore_flood(client.delete_messages(chat_id, chunk))
                deleted_total += len(chunk)
            done = await client.send_message(chat_id, f"Purged `{max(deleted_total - 1, 0)}` messages.")
            await asyncio.sleep(3)
            return await done.delete()

        replied = await event.get_reply_message()
        if not replied:
            return await event.edit("Usage: `.purge <number>`, `.purge all`, or reply to a message with `.purge`.")

        msg_ids = [msg.id async for msg in client.iter_messages(chat_id, from_user="me", min_id=replied.id - 1)]
        for i in range(0, len(msg_ids), 100):
            chunk = msg_ids[i : i + 100]
            await _fire_and_ignore_flood(client.delete_messages(chat_id, chunk))
            deleted_total += len(chunk)
        done = await client.send_message(chat_id, f"Purged `{deleted_total}` messages.")
        await asyncio.sleep(3)
        await done.delete()

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}del$"))
    async def del_single_cmd(event):
        replied = await event.get_reply_message()
        ids = [event.id] + ([replied.id] if replied else [])
        await _fire_and_ignore_flood(client.delete_messages(event.chat_id, ids))

    # --- AFK MODE ---
    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}afk(?:\s+(.*))?$"))
    async def afk_cmd(event):
        reason = (event.pattern_match.group(1) or "").strip()
        STATE["afk_enabled"] = True
        STATE["afk_reason"] = reason
        STATE["afk_since"] = time.time()
        STATE["afk_notified"].clear()
        await event.edit(f"Going **AFK**.\n**Reason:** `{reason}`" if reason else "Going **AFK**.")

    @client.on(events.NewMessage(incoming=True))
    async def afk_listener(event):
        if not STATE["afk_enabled"] or not (event.is_private or event.mentioned):
            return
        sender = await event.get_sender()
        if not sender or getattr(sender, "bot", False) or sender.id in STATE["afk_notified"]:
            return
        STATE["afk_notified"].add(sender.id)
        duration = _format_uptime(time.time() - STATE["afk_since"])
        reason_line = f"\n**Reason:** {STATE['afk_reason']}" if STATE["afk_reason"] else ""
        asyncio.create_task(
            _fire_and_ignore_flood(event.reply(f"I'm currently **AFK** (`{duration}`).{reason_line}"))
        )

    # --- UTILITIES ---
    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}alive$"))
    async def alive_cmd(event):
        me = await client.get_me()
        uptime = _format_uptime(time.time() - STATE["start_time"])
        hb_age = int(time.time() - STATE["last_heartbeat"]) if STATE["last_heartbeat"] else 0
        await event.edit(
            f"**{BOT_NAME}** is running.\n\n"
            f"• **Owner:** `{me.first_name}` (`{me.id}`)\n"
            f"• **Developer:** {DEVELOPER}\n"
            f"• **Uptime:** `{uptime}` | **Auto-Reconnects:** `{STATE['reconnect_count']}`\n"
            f"• **Last Heartbeat:** `{hb_age}s ago`\n"
            f"• **Funstat Bot:** `{STATE['funstat_bot']}`\n"
            f"• **Auto-Font:** `{'ON' if STATE['font_enabled'] else 'OFF'}` (`{STATE['font_style']}` / {len(ALL_FONT_NAMES)} styles)\n"
            f"• **Super Spam Workers:** `{STATE['super_spam_workers']}`\n"
            f"• **Auto-Reply Targets:** `{len(STATE['ar_users'])}` | **Saved Texts:** `{len(STATE['ar_messages'])}`\n"
            f"• **Auto-React:** `{'ON' if STATE['autoreact_global'] else 'OFF'}` ({STATE['autoreact_emoji']})"
        )

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}ping$"))
    async def ping_cmd(event):
        t0 = time.perf_counter()
        await event.edit("Pinging...")
        ms = (time.perf_counter() - t0) * 1000
        await event.edit(f"**Pong!** `{ms:.2f} ms` | Dev: {DEVELOPER}")

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}id$"))
    async def id_cmd(event):
        replied = await event.get_reply_message()
        lines = [f"**Chat ID:** `{event.chat_id}`", f"**Your ID:** `{event.sender_id}`"]
        if replied:
            lines.append(f"**Replied User ID:** `{replied.sender_id}`")
            lines.append(f"**Replied Msg ID:** `{replied.id}`")
        await event.edit("\n".join(lines))

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}save$"))
    async def save_cmd(event):
        replied = await event.get_reply_message()
        if not replied:
            return await event.edit("Reply to a message/media to save it to Saved Messages.")
        await event.delete()
        if replied.media:
            path = await client.download_media(replied)
            await client.send_file("me", path, caption=replied.text or "")
        else:
            await client.send_message("me", replied.text or "")

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}type\s+(.+)$"))
    async def type_cmd(event):
        text = event.pattern_match.group(1)
        typed = ""
        for ch in text:
            typed += ch
            await _fire_and_ignore_flood(event.edit(typed + "▌"))
            await asyncio.sleep(0.08)
        await _fire_and_ignore_flood(event.edit(typed))

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}calc\s+(.+)$"))
    async def calc_cmd(event):
        expr = event.pattern_match.group(1).strip()
        try:
            await event.edit(f"`{expr}` = **{_safe_eval_math(expr)}**")
        except Exception:
            await event.edit("Invalid expression. Example: `.calc (25 * 4) + 10`")

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}help$"))
    async def help_cmd(event):
        await event.edit(
            f"**{BOT_NAME} — Command Guide**\n"
            f"**Developer:** {DEVELOPER}\n\n"
            f"**Funstat Full User Info**\n"
            f"• `.info` (reply / `@username` / `user_id` / self) — Telegram + Funstat report\n"
            f"• `.setfunstat @BotUsername` — Switch active Funstat mirror live\n\n"
            f"**Auto-Font ({len(ALL_FONT_NAMES)} Styles — Skips @usernames & Emojis)**\n"
            f"• `.font on/off/list/<style>`\n\n"
            f"**Super Spam (Parallel + FloodWait Auto-Resume)**\n"
            f"• `.sspam <count> <text>` | `.rsspam <count>` (reply) | `.spamworkers <1-15>`\n"
            f"• `.spam <count> <text>` | `.dspam <sec> <count> <text>` | `.rspam <count>`\n"
            f"• `.stopspam`\n\n"
            f"**Instant Target Auto-Reply**\n"
            f"• `.ar` (reply) | `.ar <text>` (reply) | `.ar add <text>` (or reply)\n"
            f"• `.ar del <no>` | `.ar list` | `.ar mode cycle|random` | `.ar dm on|off` | `.ar stop`\n\n"
            f"**Auto-React**\n"
            f"• `.autoreact on [emoji]` | `.autoreact off`\n"
            f"• `.autoreact chat [emoji]` | `.autoreact user [emoji]` (reply)\n\n"
            f"**Purge & Utilities**\n"
            f"• `.purge <no>` | `.purge all` | `.purge` (reply) | `.del`\n"
            f"• `.alive` | `.ping` | `.afk [reason]` | `.id` | `.save` | `.type` | `.calc`"
        )


# ==========================================================
# 7. SELF-HEALING CLIENT MANAGER, WATCHDOG & RENDER SERVER
# ==========================================================
user_client: TelegramClient | None = None
user_task: asyncio.Task | None = None
active_session_str: str = ""
login_lock = asyncio.Lock()
reconnect_lock = asyncio.Lock()


def _build_user_client(session_str: str = "") -> TelegramClient:
    client = TelegramClient(
        StringSession(session_str),
        API_ID,
        API_HASH,
        auto_reconnect=True,
        connection_retries=None,
        retry_delay=2,
        timeout=15,
        request_retries=5,
        receive_updates=True,
    )
    client.flood_sleep_threshold = 0
    return client


async def _stop_current_userbot() -> None:
    global user_client, user_task
    old_task = user_task
    old_client = user_client
    user_task = None
    user_client = None
    if old_task and not old_task.done():
        old_task.cancel()
        try:
            await old_task
        except (asyncio.CancelledError, Exception):
            pass
    if old_client:
        try:
            await asyncio.wait_for(old_client.disconnect(), timeout=5)
        except Exception:
            pass


async def start_userbot_from_client(client: TelegramClient, session_str: str) -> None:
    global user_client, user_task, active_session_str
    await _stop_current_userbot()
    active_session_str = session_str
    client.flood_sleep_threshold = 0
    user_client = client
    me = await user_client.get_me()
    STATE["me_id"] = me.id
    STATE["last_heartbeat"] = time.time()
    register_userbot_handlers(user_client)
    try:
        await asyncio.wait_for(user_client(functions.updates.GetStateRequest()), timeout=10)
    except Exception:
        pass
    log.info("Userbot active for %s (%s)", me.first_name, me.id)
    user_task = asyncio.create_task(user_client.run_until_disconnected())


async def rebuild_userbot_session(bot: TelegramClient, reason: str) -> bool:
    global active_session_str
    if not active_session_str:
        return False

    async with reconnect_lock:
        log.warning("Reconnecting userbot (%s)...", reason)
        await _stop_current_userbot()
        fresh = _build_user_client(active_session_str)
        try:
            await asyncio.wait_for(fresh.connect(), timeout=20)
            if not await fresh.is_user_authorized():
                await fresh.disconnect()
                active_session_str = ""
                await bot.send_message(
                    OWNER_ID,
                    "Userbot session was revoked by Telegram. Run `/login` to sign in again.",
                )
                return False
            STATE["reconnect_count"] += 1
            await start_userbot_from_client(fresh, active_session_str)
            log.info("Userbot reconnected cleanly (#%s).", STATE["reconnect_count"])
            return True
        except (AuthKeyUnregisteredError, UserDeactivatedBanError):
            active_session_str = ""
            await bot.send_message(OWNER_ID, "Session expired or invalid. Run `/login` again.")
            return False
        except Exception as exc:
            log.error("Reconnect attempt failed: %s", exc)
            try:
                await fresh.disconnect()
            except Exception:
                pass
            return False


async def userbot_watchdog(bot: TelegramClient) -> None:
    consecutive_failures = 0
    while True:
        await asyncio.sleep(45)
        if not active_session_str or login_lock.locked():
            consecutive_failures = 0
            continue

        needs_rebuild = False
        reason = ""

        if user_client is None or not user_client.is_connected():
            needs_rebuild = True
            reason = "client disconnected"
        elif user_task is None or user_task.done():
            needs_rebuild = True
            reason = "run_until_disconnected task exited"
        else:
            try:
                await asyncio.wait_for(user_client(functions.updates.GetStateRequest()), timeout=15)
                STATE["last_heartbeat"] = time.time()
                consecutive_failures = 0
            except (AuthKeyUnregisteredError, UserDeactivatedBanError):
                await rebuild_userbot_session(bot, "session invalidated")
                consecutive_failures = 0
                continue
            except Exception as exc:
                consecutive_failures += 1
                log.warning("Heartbeat probe failed (%s/2): %s", consecutive_failures, exc)
                if consecutive_failures >= 2:
                    needs_rebuild = True
                    reason = f"heartbeat failed twice ({type(exc).__name__})"

        if needs_rebuild:
            consecutive_failures = 0
            ok = await rebuild_userbot_session(bot, reason)
            if ok:
                try:
                    await bot.send_message(
                        OWNER_ID,
                        f"**Auto-Healed:** Userbot reconnected automatically (`{reason}`).",
                    )
                except Exception:
                    pass


async def self_ping_loop() -> None:
    if not RENDER_EXTERNAL_URL:
        return
    target = f"{RENDER_EXTERNAL_URL}/health"
    log.info("Self-ping enabled -> %s", target)
    async with ClientSession() as session:
        while True:
            await asyncio.sleep(600)
            try:
                async with session.get(target, timeout=15) as resp:
                    log.debug("Self-ping status: %s", resp.status)
            except Exception as exc:
                log.debug("Self-ping skipped: %s", exc)


async def start_health_server() -> web.AppRunner:
    async def health_handler(_):
        online = bool(user_client and user_client.is_connected() and user_task and not user_task.done())
        status = "ONLINE" if online else ("RECONNECTING" if active_session_str else "NEEDS_LOGIN")
        return web.Response(
            text=f"{BOT_NAME} | Dev: {DEVELOPER} | Userbot: {status} | Reconnects: {STATE['reconnect_count']}"
        )

    app = web.Application()
    app.router.add_get("/", health_handler)
    app.router.add_get("/health", health_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    log.info("Fake health server listening on port %s", PORT)
    return runner


async def main() -> None:
    global active_session_str

    if not all([API_ID, API_HASH, BOT_TOKEN, OWNER_ID]):
        raise RuntimeError("Set API_ID, API_HASH, BOT_TOKEN, and OWNER_ID environment variables.")

    await start_health_server()

    bot = TelegramClient(
        StringSession(),
        API_ID,
        API_HASH,
        auto_reconnect=True,
        connection_retries=None,
        retry_delay=2,
        timeout=15,
    )
    await bot.start(bot_token=BOT_TOKEN)
    log.info("Assistant Bot is online.")

    if STRING_SESSION:
        try:
            existing = _build_user_client(STRING_SESSION)
            await existing.connect()
            if await existing.is_user_authorized():
                await start_userbot_from_client(existing, STRING_SESSION)
                await bot.send_message(OWNER_ID, f"{BOT_NAME} auto-started from `STRING_SESSION`.")
            else:
                await existing.disconnect()
                await bot.send_message(OWNER_ID, "`STRING_SESSION` is expired. Send `/login`.")
        except Exception as exc:
            log.warning("Auto-login failed: %s", exc)
    else:
        try:
            await bot.send_message(
                OWNER_ID,
                f"{BOT_NAME} booted without `STRING_SESSION`. Send `/login` to connect.",
            )
        except Exception:
            pass

    asyncio.create_task(userbot_watchdog(bot))
    asyncio.create_task(self_ping_loop())

    def is_owner(event) -> bool:
        return event.sender_id == OWNER_ID

    @bot.on(events.NewMessage(pattern=r"^/start$"))
    async def start_handler(event):
        if not is_owner(event):
            return await event.reply("Unauthorized.")
        online = bool(user_client and user_client.is_connected() and user_task and not user_task.done())
        status = "Connected" if online else ("Reconnecting..." if active_session_str else "Not Logged In")
        await event.reply(
            f"**{BOT_NAME} — Assistant Panel**\n"
            f"**Developer:** {DEVELOPER}\n"
            f"**Status:** `{status}` | **Auto-Reconnects:** `{STATE['reconnect_count']}`\n\n"
            f"• `/login` — Log in interactively\n"
            f"• `/status` — Live heartbeat & connection check\n"
            f"• `/reconnect` — Force-refresh socket without re-logging in\n"
            f"• `/disconnect` — Stop userbot\n"
            f"• `/logout` — Terminate session"
        )

    @bot.on(events.NewMessage(pattern=r"^/status$"))
    async def status_handler(event):
        if not is_owner(event):
            return
        if user_client and user_client.is_connected() and user_task and not user_task.done():
            try:
                await asyncio.wait_for(user_client(functions.updates.GetStateRequest()), timeout=10)
                STATE["last_heartbeat"] = time.time()
                me = await user_client.get_me()
                return await event.reply(
                    f"Userbot **ONLINE & RESPONSIVE** as `{me.first_name}` (`{me.id}`).\n"
                    f"Auto-Reconnects: `{STATE['reconnect_count']}`"
                )
            except Exception as exc:
                return await event.reply(f"Socket stalled (`{exc}`). Send `/reconnect` or wait 45s for auto-heal.")
        await event.reply("Userbot **OFFLINE**. Send `/login` to connect.")

    @bot.on(events.NewMessage(pattern=r"^/reconnect$"))
    async def reconnect_handler(event):
        if not is_owner(event):
            return
        if not active_session_str:
            return await event.reply("No active session in memory. Send `/login` first.")
        msg = await event.reply("Rebuilding userbot connection...")
        ok = await rebuild_userbot_session(bot, "manual /reconnect")
        await msg.edit("Userbot **reconnected** and listening." if ok else "Reconnect failed. Check Render logs or `/login`.")

    @bot.on(events.NewMessage(pattern=r"^/disconnect$"))
    async def disconnect_handler(event):
        global active_session_str
        if not is_owner(event):
            return
        active_session_str = ""
        await _stop_current_userbot()
        await event.reply("Userbot **disconnected**.")

    @bot.on(events.NewMessage(pattern=r"^/logout$"))
    async def logout_handler(event):
        global active_session_str
        if not is_owner(event):
            return
        active_session_str = ""
        if user_client:
            try:
                await user_client.log_out()
            except Exception:
                pass
        await _stop_current_userbot()
        await event.reply("Logged out and terminated session.")

    @bot.on(events.NewMessage(pattern=r"^/login$"))
    async def login_handler(event):
        if not is_owner(event):
            return await event.reply("Unauthorized.")
        if user_client and user_client.is_connected() and user_task and not user_task.done():
            return await event.reply("Already logged in. Use `/disconnect` first.")
        if login_lock.locked():
            return await event.reply("Login already in progress.")

        async with login_lock:
            temp_client = _build_user_client()
            await temp_client.connect()

            try:
                async with bot.conversation(event.chat_id, timeout=180) as conv:
                    await conv.send_message(
                        "Send your **phone number** with country code (e.g., `+919876543210`).\n"
                        "Send `/cancel` anytime to abort."
                    )
                    phone = (await conv.get_response()).raw_text.strip()
                    if phone.lower() == "/cancel":
                        await temp_client.disconnect()
                        return await conv.send_message("Login cancelled.")

                    try:
                        sent_code = await temp_client.send_code_request(phone)
                    except PhoneNumberInvalidError:
                        await temp_client.disconnect()
                        return await conv.send_message("Invalid phone number. Run `/login` again.")

                    await conv.send_message("Enter the **OTP code** with spaces between digits (e.g., `1 2 3 4 5`):")
                    raw_code = (await conv.get_response()).raw_text.strip()
                    if raw_code.lower() == "/cancel":
                        await temp_client.disconnect()
                        return await conv.send_message("Login cancelled.")

                    code = raw_code.replace(" ", "").replace("-", "")
                    try:
                        await temp_client.sign_in(phone=phone, code=code, phone_code_hash=sent_code.phone_code_hash)
                    except SessionPasswordNeededError:
                        await conv.send_message("Send your **2FA password**:")
                        pwd = (await conv.get_response()).raw_text.strip()
                        if pwd.lower() == "/cancel":
                            await temp_client.disconnect()
                            return await conv.send_message("Login cancelled.")
                        await temp_client.sign_in(password=pwd)
                    except (PhoneCodeInvalidError, PhoneCodeExpiredError):
                        await temp_client.disconnect()
                        return await conv.send_message("Invalid or expired OTP. Run `/login` again.")

                    session_str = temp_client.session.save()
                    await start_userbot_from_client(temp_client, session_str)
                    await conv.send_message(
                        f"**Login Successful!** {BOT_NAME} is live with Watchdog auto-heal.\n\n"
                        f"**IMPORTANT for Render:** Paste the string below into Render's `STRING_SESSION` "
                        f"Environment Variable so Render restarts never log you out:"
                    )
                    await conv.send_message(f"`{session_str}`")
            except asyncio.TimeoutError:
                await temp_client.disconnect()
                await event.reply("Login timed out. Run `/login` again.")
            except Exception as exc:
                await temp_client.disconnect()
                await event.reply(f"Login failed: `{exc}`")

    await bot.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
