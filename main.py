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
    ChatAdminRequiredError,
    ChatWriteForbiddenError,
    FloodWaitError,
    InviteHashExpiredError,
    InviteHashInvalidError,
    InviteRequestSentError,
    PeerFloodError,
    PhoneCodeExpiredError,
    PhoneCodeInvalidError,
    PhoneNumberInvalidError,
    SessionPasswordNeededError,
    SlowModeWaitError,
    UserAlreadyParticipantError,
    UserDeactivatedBanError,
    UserNotMutualContactError,
    UserPrivacyRestrictedError,
)
from telethon.sessions import StringSession

# ==========================================================
# 1. CONFIGURATION, MULTI-SESSION ENVS & CUSTOM FONT
# ==========================================================
API_ID = int(os.environ.get("API_ID", 0))
API_HASH = os.environ.get("API_HASH", "")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
OWNER_ID = int(os.environ.get("OWNER_ID", 0))
PORT = int(os.environ.get("PORT", 8080))
RENDER_EXTERNAL_URL = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")

# Multi-Account Session Environment Variables (Add as many IDs as you want in Render)
STRING_SESSION = os.environ.get("STRING_SESSION", "")
STRING_SESSION_1 = os.environ.get("STRING_SESSION_1", "")
STRING_SESSION_2 = os.environ.get("STRING_SESSION_2", "")
STRING_SESSION_3 = os.environ.get("STRING_SESSION_3", "")
STRING_SESSION_4 = os.environ.get("STRING_SESSION_4", "")
STRING_SESSION_5 = os.environ.get("STRING_SESSION_5", "")
STRING_SESSION_6 = os.environ.get("STRING_SESSION_6", "")
STRING_SESSION_7 = os.environ.get("STRING_SESSION_7", "")
STRING_SESSION_8 = os.environ.get("STRING_SESSION_8", "")
STRING_SESSION_9 = os.environ.get("STRING_SESSION_9", "")
STRING_SESSION_10 = os.environ.get("STRING_SESSION_10", "")

# Set True so your alternate IDs / other users can also log in via /login
ALLOW_MULTI_LOGIN: bool = True

DEVELOPER = "𝓐𝓭𝓲𝓽𝓲"
BOT_NAME = "𝓐𝓭𝓲𝓽𝓲 𝓤𝓼𝓮𝓻𝓫𝓸𝓽"
CMD_PREFIX = "."

# ----------------------------------------------------------
# YOUR CUSTOM FONT CHARACTERS (26 chars A-Z)
# ----------------------------------------------------------
CUSTOM_FONT_LOWER = "abcdefghijklmnopqrstuvwxyz"
CUSTOM_FONT_UPPER = "ꫝ𝕭ℭ𝕯乇ꘘᎶ卄ɪℑӃレℳƝøᎮ𝕼𐍂ꢺᑌꪊꪜꪝ乄Ⴤ乙"

# ----------------------------------------------------------
# DIRECT AUTO-REPLY TEXTS (No trigger words needed)
# Empty "" lines are automatically ignored.
# ----------------------------------------------------------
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
# 2. UNICODE FONT ENGINE (CUSTOM + 20 BUILT-IN STYLES)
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


def _build_custom_font_map(upper_str: str, lower_str: str) -> dict[int, str]:
    effective_lower = (
        upper_str
        if (lower_str == string.ascii_lowercase and upper_str != string.ascii_uppercase)
        else lower_str
    )
    return _make_str_map(upper=upper_str, lower=effective_lower)


_BUBBLE_MAP = _make_range_map(0x24B6, 0x24D0)
_BUBBLE_MAP[ord("0")] = "⓪"
for _i in range(1, 10):
    _BUBBLE_MAP[ord(str(_i))] = chr(0x2460 + _i - 1)

_DARK_BUBBLE_CHARS = "🅐🅑🅒🅓🅔🅕🅖🅗🅘🅙🅚🅛🅜🅝🅞🅟🅠🅡🅢🅣🅤🅥🅦🅧🅨🅩"
_SQUARE_CHARS = "🄰🄱🄲🄳🄴🄵🄶🄷🄸🄹🄺🄻🄼🄽🄾🄿🅀🅁🅂🅃🅄🅅🅆🅇🅈🅉"
_DARK_SQUARE_CHARS = "🅰🅱🅲🅳🅴🅵🅶🅷🅸🅹🅺🅻🅼🅽🅾🅿🆀🆁🆂🆃🆄🆅🆆🆇🆈🆉"

FONT_TABLES: dict[str, dict[int, str]] = {
    "custom": _build_custom_font_map(CUSTOM_FONT_UPPER, CUSTOM_FONT_LOWER),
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


def convert_font(text: str, style: str = "custom") -> str:
    """Applies font styling while keeping @username tags and emojis untouched."""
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
# 3. MULTI-ACCOUNT REGISTRY & SHARED STATE
# ==========================================================
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("AditiUserbot")

# {user_id: {"client": TelegramClient, "session": str, "task": asyncio.Task, "name": str, "username": str, "env_key": str, "last_heartbeat": float}}
ACTIVE_CLIENTS: dict[int, dict] = {}

STATE = {
    "start_time": time.time(),
    "reconnect_count": 0,
    # Font Settings (Applies to normal text, auto-reply, and spam)
    "font_enabled": True,
    "font_style": "custom",
    "font_on_autoreply": True,
    "font_on_spam": True,
    "pre_styled_texts": set(),
    # Spam & Super Spam
    "spam_active": False,
    "spam_tasks": [],
    "super_spam_workers": DEFAULT_SUPER_SPAM_WORKERS,
    # Instant Target Auto-Reply
    "ar_messages": [m.strip() for m in AUTO_REPLY_MESSAGES if m.strip()],
    "ar_mode": AUTO_REPLY_MODE if AUTO_REPLY_MODE in ("cycle", "random") else "cycle",
    "ar_users": set(),         # Global target user IDs across all logged-in accounts
    "ar_user_custom": {},      # {target_uid: custom_text}
    "ar_user_index": {},       # {(account_uid, target_uid): next_idx}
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


def _apply_font_if_enabled(text: str, toggle_key: str) -> str:
    if not text:
        return text
    if STATE["font_enabled"] and STATE.get(toggle_key, True):
        styled = convert_font(text, STATE["font_style"])
        STATE["pre_styled_texts"].add(styled)
        return styled
    STATE["pre_styled_texts"].add(text)
    return text


def _next_auto_reply_text(account_id: int, target_uid: int) -> str:
    if target_uid in STATE["ar_user_custom"]:
        raw = STATE["ar_user_custom"][target_uid]
    else:
        msgs = STATE["ar_messages"]
        if not msgs:
            return ""
        if STATE["ar_mode"] == "random":
            raw = random.choice(msgs)
        else:
            key = (account_id, target_uid)
            idx = STATE["ar_user_index"].get(key, 0) % len(msgs)
            STATE["ar_user_index"][key] = idx + 1
            raw = msgs[idx]
    return _apply_font_if_enabled(raw, "font_on_autoreply")


async def _fire_and_ignore_flood(coro) -> None:
    try:
        await coro
    except FloodWaitError:
        pass
    except Exception:
        pass


# ==========================================================
# 4. GROUP INVITE / AUTO-JOIN / JOIN-REQUEST HELPERS
# ==========================================================
_INVITE_LINK_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me|telegram\.dog)/(?:\+|joinchat/)([A-Za-z0-9_-]+)",
    re.IGNORECASE,
)
_PUBLIC_LINK_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me|telegram\.dog)/([A-Za-z0-9_]{4,})",
    re.IGNORECASE,
)


def _parse_join_target(raw: str) -> tuple[str, str] | None:
    """Parses an invite link, +hash, or @username into ('invite', hash) or ('public', username)."""
    text = (raw or "").strip()
    if not text:
        return None

    m_inv = _INVITE_LINK_RE.search(text)
    if m_inv:
        return ("invite", m_inv.group(1))

    if text.startswith("+") and len(text) > 5:
        return ("invite", text[1:])

    m_pub = _PUBLIC_LINK_RE.search(text)
    if m_pub and m_pub.group(1).lower() not in ("joinchat", "s", "c"):
        return ("public", m_pub.group(1))

    if text.startswith("@") and len(text) > 3:
        return ("public", text[1:])

    return None


async def _join_or_request_via_target(c: TelegramClient, target: tuple[str, str]) -> str:
    """Makes a linked client join a group or submit a join request if approval is enabled."""
    kind, value = target
    try:
        if kind == "invite":
            await c(functions.messages.ImportChatInviteRequest(value))
            return "Joined via invite link"
        await c(functions.channels.JoinChannelRequest(value))
        return "Joined group"
    except InviteRequestSentError:
        return "Join Request Sent (awaiting approval)"
    except UserAlreadyParticipantError:
        return "Already in group"
    except (InviteHashExpiredError, InviteHashInvalidError):
        return "Invite link invalid or expired"
    except FloodWaitError as e:
        return f"FloodWait ({e.seconds}s)"
    except Exception as exc:
        return f"Join failed ({type(exc).__name__})"


async def _resolve_user_for_invite(master_client: TelegramClient, uid: int, info: dict):
    """Resolves the target ID's InputPeer on the Master client via ID or cached username."""
    try:
        return await master_client.get_input_entity(uid)
    except Exception:
        pass
    uname = info.get("username")
    if uname:
        try:
            return await master_client.get_input_entity(uname)
        except Exception:
            pass
    try:
        return await master_client.get_entity(uid)
    except Exception:
        return None


# ==========================================================
# 5. SUPER SPAM ENGINE (CONCURRENT + FLOODWAIT HANDLER)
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


def _stop_all_spam() -> None:
    STATE["spam_active"] = False
    for task in list(STATE["spam_tasks"]):
        if task and not task.done():
            task.cancel()
    STATE["spam_tasks"].clear()


# ==========================================================
# 6. USERBOT COMMANDS & MULTI-ID MASTER CONTROLLER
# ==========================================================
def register_userbot_handlers(client: TelegramClient, account_id: int) -> None:
    client.flood_sleep_threshold = 0
    p = "\\" + CMD_PREFIX

    def is_master() -> bool:
        return account_id == OWNER_ID

    # --- AUTO-FONT (NORMAL TEXT) & AFK RESET ---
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

        if text in STATE["pre_styled_texts"]:
            STATE["pre_styled_texts"].discard(text)
            return

        if (
            not STATE["font_enabled"]
            or STATE["spam_active"]
            or event.sticker
            or not text
            or text.startswith(CMD_PREFIX)
            or event.forward
        ):
            return

        styled = convert_font(text, STATE["font_style"])
        if styled != text:
            asyncio.create_task(_fire_and_ignore_flood(event.edit(styled)))

    # --- FONT CONTROLS (.font, .setfont, .fontar, .fontspam) ---
    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}font(?:\s+(.*))?$"))
    async def font_cmd(event):
        arg = (event.pattern_match.group(1) or "").strip().lower()
        if not arg:
            status = "ON" if STATE["font_enabled"] else "OFF"
            return await event.edit(
                f"**Auto-Font:** `{status}` | **Style:** `{STATE['font_style']}` (`{len(ALL_FONT_NAMES)}` styles)\n"
                f"• **Auto-Reply Font:** `{'ON' if STATE['font_on_autoreply'] else 'OFF'}` (`.fontar on/off`)\n"
                f"• **Spam Font:** `{'ON' if STATE['font_on_spam'] else 'OFF'}` (`.fontspam on/off`)\n\n"
                f"Usage: `.font on` | `.font off` | `.font list` | `.font custom` | `.font <style>`"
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

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}setfont\s+(upper|lower)\s+(.+)$"))
    async def set_custom_font_cmd(event):
        global CUSTOM_FONT_UPPER, CUSTOM_FONT_LOWER
        target = event.pattern_match.group(1).lower()
        chars = event.pattern_match.group(2).strip()
        if len(chars) != 26:
            return await event.edit(
                f"Expected **26** characters for A–Z, but you gave **{len(chars)}**."
            )
        if target == "upper":
            CUSTOM_FONT_UPPER = chars
        else:
            CUSTOM_FONT_LOWER = chars
        FONT_TABLES["custom"] = _build_custom_font_map(CUSTOM_FONT_UPPER, CUSTOM_FONT_LOWER)
        STATE["font_style"] = "custom"
        STATE["font_enabled"] = True
        await event.edit(
            f"Custom `{target}` font updated (`26/26` chars)!\n"
            f"Preview: {convert_font('Aditi Userbot', 'custom')}"
        )

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}fontar(?:\s+(on|off))?$"))
    async def font_autoreply_toggle(event):
        arg = (event.pattern_match.group(1) or "").lower()
        if arg in ("on", "off"):
            STATE["font_on_autoreply"] = arg == "on"
        return await event.edit(f"Font on Auto-Reply: **`{'ON' if STATE['font_on_autoreply'] else 'OFF'}`**")

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}fontspam(?:\s+(on|off))?$"))
    async def font_spam_toggle(event):
        arg = (event.pattern_match.group(1) or "").lower()
        if arg in ("on", "off"):
            STATE["font_on_spam"] = arg == "on"
        return await event.edit(f"Font on Spam: **`{'ON' if STATE['font_on_spam'] else 'OFF'}`**")

    # --- INDIVIDUAL .READY REPLY FROM EVERY LOGGED-IN ID (NO USER ID SHOWN) ---
    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}ready$"))
    async def ready_cmd(event):
        if not ACTIVE_CLIENTS:
            return

        chat_id = event.chat_id
        reply_to_id = event.id

        async def _reply_from_id(info: dict) -> None:
            c: TelegramClient = info["client"]
            if not c.is_connected() or (info["task"] and info["task"].done()):
                return
            t0 = time.perf_counter()
            try:
                await asyncio.wait_for(c(functions.updates.GetStateRequest()), timeout=8)
                ms = int((time.perf_counter() - t0) * 1000)
                info["last_heartbeat"] = time.time()
                msg_text = f"I m ready 𝓐𝓭𝓲𝓽𝓲 BOSS 😈 ({ms} ms)"
                STATE["pre_styled_texts"].add(msg_text)
                try:
                    await c.send_message(chat_id, msg_text, reply_to=reply_to_id)
                except Exception:
                    await c.send_message(chat_id, msg_text)
            except FloodWaitError:
                pass
            except Exception:
                pass

        for info in list(ACTIVE_CLIENTS.values()):
            asyncio.create_task(_reply_from_id(info))

    # --- .INVITEALL: ADD ALL LOGGED-IN IDS TO GROUP OR AUTO-REQUEST TO JOIN ---
    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}inviteall(?:\s+(.+))?$"))
    async def invite_all_cmd(event):
        if not is_master():
            return await event.edit("Only the Master ID can control all accounts.")

        raw_arg = (event.pattern_match.group(1) or "").strip()
        explicit_target = _parse_join_target(raw_arg) if raw_arg else None

        # Mode 1: Explicit invite link or @username supplied (.inviteall https://t.me/+... or @group)
        if explicit_target:
            await event.edit(f"Joining / requesting to join via link across `{len(ACTIVE_CLIENTS)}` ID(s)...")
            lines = []
            for uid, info in list(ACTIVE_CLIENTS.items()):
                c: TelegramClient = info["client"]
                if not c.is_connected():
                    lines.append(f"• `{info['name']}` — Offline")
                    continue
                outcome = await _join_or_request_via_target(c, explicit_target)
                lines.append(f"• `{info['name']}` — {outcome}")
                await asyncio.sleep(0.35)
            return await event.edit("**Group Join / Request Summary**\n\n" + "\n".join(lines))

        # Mode 2: Executed directly inside a group chat
        if not (event.is_group or event.is_channel):
            return await event.edit(
                "Run `.inviteall` inside a group chat, or pass a group link:\n"
                "`.inviteall https://t.me/+InviteHash` or `.inviteall @groupusername`"
            )

        linked = [(uid, info) for uid, info in list(ACTIVE_CLIENTS.items()) if uid != account_id]
        if not linked:
            return await event.edit("No other logged-in IDs found to add. Log in another ID via `/login` first.")

        chat = await event.get_chat()
        await event.edit(f"Adding `{len(linked)}` linked ID(s) to this group...")

        # Lazy resolver for group's public username or invite link if direct add requires permission
        fallback_cached = False
        fallback_target: tuple[str, str] | None = None

        async def _get_group_join_target() -> tuple[str, str] | None:
            nonlocal fallback_cached, fallback_target
            if fallback_cached:
                return fallback_target
            fallback_cached = True

            if getattr(chat, "username", None):
                fallback_target = ("public", chat.username)
                return fallback_target

            # Check existing exported invite link on the group
            try:
                if isinstance(chat, types.Channel):
                    full = await client(functions.channels.GetFullChannelRequest(chat))
                else:
                    full = await client(functions.messages.GetFullChatRequest(chat.id))
                inv = getattr(getattr(full, "full_chat", None), "exported_invite", None)
                link = getattr(inv, "link", None)
                if link:
                    fallback_target = _parse_join_target(link)
                    if fallback_target:
                        return fallback_target
            except Exception:
                pass

            # Try exporting a fresh invite link if permitted
            try:
                exported = await client(functions.messages.ExportChatInviteRequest(peer=chat))
                link = getattr(exported, "link", None)
                if link:
                    fallback_target = _parse_join_target(link)
            except Exception:
                pass

            return fallback_target

        results = []
        for uid, info in linked:
            c: TelegramClient = info["client"]
            if not c.is_connected():
                results.append(f"• `{info['name']}` — Offline")
                continue

            # 1. Check if the linked ID is already inside this group
            try:
                await c.get_permissions(chat.id, uid)
                results.append(f"• `{info['name']}` — Already in group")
                continue
            except Exception:
                pass

            # 2. Attempt direct add if the group permits adding members
            direct_ok = False
            needs_join_fallback = False
            fail_reason = ""

            target_peer = await _resolve_user_for_invite(client, uid, info)
            if target_peer is not None:
                try:
                    if isinstance(chat, types.Channel):
                        await client(functions.channels.InviteToChannelRequest(channel=chat, users=[target_peer]))
                    else:
                        await client(
                            functions.messages.AddChatUserRequest(
                                chat_id=chat.id,
                                user_id=target_peer,
                                fwd_limit=50,
                            )
                        )
                    direct_ok = True
                    results.append(f"• `{info['name']}` — Added directly")
                except UserAlreadyParticipantError:
                    direct_ok = True
                    results.append(f"• `{info['name']}` — Already in group")
                except (
                    ChatAdminRequiredError,
                    ChatWriteForbiddenError,
                    UserPrivacyRestrictedError,
                    UserNotMutualContactError,
                    PeerFloodError,
                ):
                    needs_join_fallback = True
                except FloodWaitError as e:
                    fail_reason = f"FloodWait ({e.seconds}s)"
                except Exception as exc:
                    needs_join_fallback = True
                    fail_reason = type(exc).__name__
            else:
                needs_join_fallback = True
                fail_reason = "Entity not cached"

            # 3. Fallback: Group requires permission / privacy blocks add -> auto-join or send join request
            if not direct_ok and needs_join_fallback:
                join_target = await _get_group_join_target()
                if join_target:
                    outcome = await _join_or_request_via_target(c, join_target)
                    results.append(f"• `{info['name']}` — {outcome}")
                else:
                    detail = f" ({fail_reason})" if fail_reason else ""
                    results.append(
                        f"• `{info['name']}` — Permission required & no invite link accessible{detail}"
                    )

            await asyncio.sleep(0.4)

        footer = ""
        if any("no invite link accessible" in r for r in results):
            footer = "\n\nTip: Pass an invite link manually: `.inviteall https://t.me/+YourLink`"

        await event.edit("**Invite All Summary**\n\n" + "\n".join(results) + footer)

    # --- MASTER MULTI-ACCOUNT COMMANDS (.accounts, .allspam, .allsspam, .allar, .allstop) ---
    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}accounts$"))
    async def accounts_cmd(event):
        if not ACTIVE_CLIENTS:
            return await event.edit("No logged-in accounts.")
        lines = [f"**Logged-In Accounts ({len(ACTIVE_CLIENTS)}):**\n"]
        for i, (uid, info) in enumerate(ACTIVE_CLIENTS.items(), 1):
            role = "Master" if uid == OWNER_ID else "Linked ID"
            env_tag = info.get("env_key") or "Runtime Login"
            status = "Online" if info["client"].is_connected() else "Offline"
            lines.append(f"`{i}.` `{info['name']}` (`{uid}`) — **{role}** | `{env_tag}` | `{status}`")
        await event.edit("\n".join(lines))

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}allspam\s+(\d+)\s+(.+)$"))
    async def all_spam_cmd(event):
        if not is_master():
            return await event.edit("Only the Master ID can control all accounts.")
        count = int(event.pattern_match.group(1))
        styled_text = _apply_font_if_enabled(event.pattern_match.group(2), "font_on_spam")
        chat_id = event.chat_id
        await event.delete()

        STATE["spam_active"] = True

        async def _account_loop(c: TelegramClient):
            for _ in range(count):
                if not STATE["spam_active"]:
                    break
                await _fire_and_ignore_flood(c.send_message(chat_id, styled_text))

        for info in list(ACTIVE_CLIENTS.values()):
            t = asyncio.create_task(_account_loop(info["client"]))
            STATE["spam_tasks"].append(t)

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}allsspam\s+(\d+)\s+(.+)$"))
    async def all_super_spam_cmd(event):
        if not is_master():
            return await event.edit("Only the Master ID can control all accounts.")
        count = int(event.pattern_match.group(1))
        styled_text = _apply_font_if_enabled(event.pattern_match.group(2), "font_on_spam")
        chat_id = event.chat_id
        reply_to = event.reply_to_msg_id
        await event.delete()

        for info in list(ACTIVE_CLIENTS.values()):
            t = asyncio.create_task(
                run_super_spam(info["client"], chat_id, styled_text, count, reply_to=reply_to)
            )
            STATE["spam_tasks"].append(t)

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}allar(?:\s+(.*))?$"))
    async def all_autoreply_cmd(event):
        if not is_master():
            return await event.edit("Only the Master ID can control all accounts.")
        raw = (event.pattern_match.group(1) or "").strip()
        replied = await event.get_reply_message()

        if raw.lower() == "stop":
            STATE["ar_users"].clear()
            STATE["ar_user_custom"].clear()
            return await event.edit("Stopped Auto-Reply across **all** logged-in accounts.")

        if not replied:
            return await event.edit(
                "Reply to a target user's message with `.allar` (uses saved list) or `.allar <custom text>`."
            )

        uid = replied.sender_id
        if not uid or uid in ACTIVE_CLIENTS:
            return await event.edit("Cannot target one of your own logged-in accounts.")

        if raw:
            STATE["ar_user_custom"][uid] = raw
            STATE["ar_users"].add(uid)
            return await event.edit(
                f"All `{len(ACTIVE_CLIENTS)}` ID(s) now **Auto-Replying** to `{uid}` with font-styled text:\n`{raw}`"
            )

        if uid in STATE["ar_users"]:
            STATE["ar_users"].discard(uid)
            STATE["ar_user_custom"].pop(uid, None)
            return await event.edit(f"Stopped Auto-Reply on `{uid}` across all accounts.")

        if not STATE["ar_messages"]:
            return await event.edit("Auto-reply list is empty. Add texts in `main.py` or `.ar add <text>`.")

        STATE["ar_users"].add(uid)
        await event.edit(
            f"All `{len(ACTIVE_CLIENTS)}` ID(s) now **Auto-Replying** to `{uid}` (`{len(STATE['ar_messages'])}` saved texts)."
        )

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}(?:stopspam|allstop)$"))
    async def stop_spam_cmd(event):
        _stop_all_spam()
        await event.edit("All spam tasks across all accounts stopped immediately.")

    # --- INSTANT TARGET AUTO-REPLY (FONT-STYLED + ZERO DELAY) ---
    @client.on(events.NewMessage(incoming=True))
    async def instant_auto_reply_listener(event):
        uid = event.sender_id
        if not uid or uid == account_id or uid in ACTIVE_CLIENTS:
            return

        if uid in STATE["ar_users"] or uid in STATE["ar_user_custom"]:
            reply_text = _next_auto_reply_text(account_id, uid)
            if reply_text:
                asyncio.create_task(_fire_and_ignore_flood(event.reply(reply_text)))
            return

        if STATE["ar_dm_all"] and event.is_private:
            sender = await event.get_sender()
            if sender and not getattr(sender, "bot", False):
                reply_text = _next_auto_reply_text(account_id, uid)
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
            if not uid or uid == account_id or uid in ACTIVE_CLIENTS:
                return await event.edit("Cannot target your own account.")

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
                f"• **Font on Auto-Reply:** `{'ON' if STATE['font_on_autoreply'] else 'OFF'}` (`{STATE['font_style']}`)",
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
                "`.ar add <text>` | `.ar del <no>` | `.ar stop` | `.allar` (all IDs)"
            )
            return await event.edit("\n".join(lines))

        await event.edit("Invalid `.ar` usage. Send `.ar` to view commands.")

    # --- STANDARD & SUPER SPAM SUITE (FONT-STYLED) ---
    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}(?:sspam|superspam)\s+(\d+)\s+(.+)$"))
    async def super_spam_cmd(event):
        if STATE["spam_active"]:
            return await event.edit("A spam task is already running. Send `.stopspam` first.")
        count = int(event.pattern_match.group(1))
        styled_text = _apply_font_if_enabled(event.pattern_match.group(2), "font_on_spam")
        if count <= 0:
            return await event.edit("Count must be greater than 0.")
        reply_to = event.reply_to_msg_id
        await event.delete()
        t = asyncio.create_task(run_super_spam(client, event.chat_id, styled_text, count, reply_to=reply_to))
        STATE["spam_tasks"].append(t)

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
        t = asyncio.create_task(run_super_spam(client, event.chat_id, replied, count))
        STATE["spam_tasks"].append(t)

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
        styled_text = _apply_font_if_enabled(event.pattern_match.group(2), "font_on_spam")
        await event.delete()
        STATE["spam_active"] = True
        try:
            for _ in range(count):
                if not STATE["spam_active"]:
                    break
                await _fire_and_ignore_flood(client.send_message(event.chat_id, styled_text))
        finally:
            STATE["spam_active"] = False

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}dspam\s+(\d+(?:\.\d+)?)\s+(\d+)\s+(.+)$"))
    async def delay_spam_cmd(event):
        delay = float(event.pattern_match.group(1))
        count = int(event.pattern_match.group(2))
        styled_text = _apply_font_if_enabled(event.pattern_match.group(3), "font_on_spam")
        await event.delete()
        STATE["spam_active"] = True
        try:
            for _ in range(count):
                if not STATE["spam_active"]:
                    break
                await _fire_and_ignore_flood(client.send_message(event.chat_id, styled_text))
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

    # --- AUTO-REACT (Global, Per-Chat, Per-User) ---
    @client.on(events.NewMessage(incoming=True))
    async def auto_react_listener(event):
        if event.sender_id == account_id or event.sender_id in ACTIVE_CLIENTS:
            return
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
            msg_ids = [msg.id async for msg in client.iter_messages(chat_id, from_user="me", limit=count + 1
