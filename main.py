import ast
import asyncio
import logging
import operator
import os
import random
import re
import string
import time
import unicodedata
from aiohttp import ClientSession, web
from telethon import TelegramClient, events, functions, types
from telethon.errors import (
    AuthKeyUnregisteredError,
    ChatAdminRequiredError,
    ChatWriteForbiddenError,
    FloodWaitError,
    InviteHashExpiredError,
    MessageIdInvalidError,
    MessageNotModifiedError,
    PhoneCodeExpiredError,
    PhoneCodeInvalidError,
    PhoneNumberInvalidError,
    RPCError,
    ReactionInvalidError,
    SessionPasswordNeededError,
    SlowModeWaitError,
    UserAlreadyParticipantError,
    UserBannedInChannelError,
    UserDeactivatedBanError,
    UserPrivacyRestrictedError,
)
from telethon.sessions import StringSession

# ==========================================================
# 1. CONFIGURATION, MULTI-SESSION ENVS, SUDO & CUSTOM FONT
# ==========================================================
API_ID = int(os.environ.get("API_ID", 0))
API_HASH = os.environ.get("API_HASH", "")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
OWNER_ID = int(os.environ.get("OWNER_ID", 0))
PORT = int(os.environ.get("PORT", 8080))
RENDER_EXTERNAL_URL = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")

# Optional: Comma/space-separated Telegram user IDs with sudo access on startup
# Example: "123456789,987654321"
SUDO_USERS_ENV = os.environ.get("SUDO_USERS", "")

# Multi-Account Session Environment Variables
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

DEVELOPER = "𝓢𝓱𝓲𝓿𝓪𝓶"
BOT_NAME = "𝓢𝓱𝓲𝓿𝓪𝓶 𝓤𝓼𝓮𝓻𝓫𝓸𝓽"
CMD_PREFIX = "."

# ----------------------------------------------------------
# YOUR CUSTOM FONT CHARACTERS (26 letters A-Z)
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

# Max seconds .nc / .ncrevert will wait out a single FloodWait before aborting that ID
NC_MAX_FLOOD_WAIT: int = 300
NC_MAX_RETRIES: int = 3

# ==========================================================
# 2. UNICODE FONT ENGINE (CUSTOM + 20 BUILT-IN STYLES)
# ==========================================================
_MENTION_RE = re.compile(r"((?<![A-Za-z0-9_])@[A-Za-z0-9_]+)")
_ASCII_RUN_RE = re.compile(r"[A-Za-z0-9]+(?:[ \t.,!?;:'\"-]+[A-Za-z0-9]+)*")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_MD_CHARS_RE = re.compile(r"[*_`~]")
_SUPERSCRIPT_MAP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def _to_superscript(num: int) -> str:
    return str(num).translate(_SUPERSCRIPT_MAP)


def _split_graphemes(text: str) -> list[str]:
    glyphs: list[str] = []
    for ch in text:
        if unicodedata.combining(ch) and glyphs:
            glyphs[-1] += ch
        else:
            glyphs.append(ch)
    return glyphs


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
        for src, dst in zip(string.ascii_uppercase, _split_graphemes(upper)):
            mapping[ord(src)] = dst
    if lower:
        for src, dst in zip(string.ascii_lowercase, _split_graphemes(lower)):
            mapping[ord(src)] = dst
    if digits:
        for src, dst in zip(string.digits, _split_graphemes(digits)):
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


def get_font_preview(sample: str = "Shivam") -> str:
    return "\n".join(f"• `{name}` ➝ {convert_font(sample, name)}" for name in ALL_FONT_NAMES)


# ==========================================================
# 3. MULTI-ACCOUNT REGISTRY, SUDO & SHARED STATE
# ==========================================================
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("ShivamUserbot")

# {user_id: {"client": TelegramClient, "session": str, "task": asyncio.Task, "name": str,
#            "username": str, "orig_first_name": str, "orig_last_name": str,
#            "env_key": str, "last_heartbeat": float}}
ACTIVE_CLIENTS: dict[int, dict] = {}


def _env_sort_key(item: tuple[int, dict]) -> tuple[int, int, str]:
    uid, info = item
    key = info.get("env_key", "")
    if key == "STRING_SESSION":
        return (0, 0, "")
    m = re.fullmatch(r"STRING_SESSION_(\d+)", key)
    if m:
        return (0, int(m.group(1)), "")
    if key.startswith("STRING_SESSION"):
        return (1, 0, key)
    return (2, uid, key)


def _parse_sudo_env(raw: str) -> set[int]:
    ids: set[int] = set()
    for token in re.split(r"[\s,]+", raw.strip()):
        if token.isdigit() and int(token) > 0:
            uid = int(token)
            if uid != OWNER_ID:
                ids.add(uid)
    return ids


STATE = {
    "start_time": time.time(),
    "reconnect_count": 0,
    # Sudo Users (managed strictly by OWNER_ID)
    "sudo_users": _parse_sudo_env(SUDO_USERS_ENV),
    "sudo_seen_msgs": {},
    # Font Settings
    "font_enabled": True,
    "font_style": "custom",
    "font_on_autoreply": True,
    "font_on_spam": True,
    "last_font_error": "None",
    "pre_styled_cache": {},
    # Spam & Super Spam
    "spam_active": False,
    "spam_tasks": [],
    "super_spam_workers": DEFAULT_SUPER_SPAM_WORKERS,
    # Instant Target Auto-Reply
    "ar_messages": [m.strip() for m in AUTO_REPLY_MESSAGES if m.strip()],
    "ar_mode": AUTO_REPLY_MODE if AUTO_REPLY_MODE in ("cycle", "random") else "cycle",
    "ar_users": set(),
    "ar_user_custom": {},
    "ar_user_index": {},
    "ar_dm_all": False,
    # Auto-React (Rebuilt with diagnostics & FloodWait cooldown)
    "autoreact_global": False,
    "autoreact_emoji": "❤️",
    "autoreact_chats": {},       # {chat_id: emoji}
    "autoreact_users": {},       # {user_id: emoji}
    "autoreact_flood_until": {}, # {account_id: monotonic_deadline}
    "react_success_count": 0,
    "react_fail_count": 0,
    "last_react_error": "None",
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


def _strip_md(text: str) -> str:
    return _MD_CHARS_RE.sub("", _MD_LINK_RE.sub(r"\1", text)).strip()


def _mark_pre_styled(text: str, ttl: float = 8.0) -> None:
    if not text:
        return
    now = time.monotonic()
    cache = STATE["pre_styled_cache"]
    if len(cache) > 300:
        for k, exp in list(cache.items()):
            if exp < now:
                cache.pop(k, None)
    cache[text] = now + ttl
    stripped = _strip_md(text)
    if stripped:
        cache[stripped] = now + ttl


def _is_pre_styled(text: str) -> bool:
    now = time.monotonic()
    cache = STATE["pre_styled_cache"]
    for candidate in (text, text.strip()):
        exp = cache.get(candidate)
        if exp:
            if now <= exp:
                return True
            cache.pop(candidate, None)
    return False


def _is_sudo_uid(uid: int | None) -> bool:
    return bool(uid and uid in STATE["sudo_users"])


def _sudo_env_string() -> str:
    return ",".join(str(uid) for uid in sorted(STATE["sudo_users"])) or "(empty)"


async def _reply_or_edit(event, text: str, **kwargs):
    if event.out:
        try:
            return await event.edit(text, **kwargs)
        except Exception:
            pass
    _mark_pre_styled(text)
    return await event.reply(text, **kwargs)


async def _try_delete(event) -> None:
    try:
        await event.delete()
    except Exception:
        pass


async def _resolve_user_arg(client: TelegramClient, event, arg: str) -> tuple[int | None, str]:
    if arg:
        if arg.isdigit() and int(arg) > 0:
            uid = int(arg)
            try:
                ent = await client.get_entity(uid)
                name = getattr(ent, "first_name", None) or str(uid)
            except Exception:
                name = str(uid)
            return uid, name
        try:
            ent = await client.get_entity(arg)
            if isinstance(ent, types.User):
                return ent.id, ent.first_name or str(ent.id)
        except Exception:
            return None, ""
        return None, ""

    replied = await event.get_reply_message()
    if replied and replied.sender_id and replied.sender_id > 0:
        try:
            sender = await replied.get_sender()
            name = getattr(sender, "first_name", None) or str(replied.sender_id)
        except Exception:
            name = str(replied.sender_id)
        return replied.sender_id, name
    return None, ""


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
        _mark_pre_styled(styled)
        return styled
    _mark_pre_styled(text)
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


async def _apply_outgoing_font(event, styled: str) -> None:
    for attempt in range(2):
        try:
            await event.edit(styled)
            return
        except MessageNotModifiedError:
            return
        except FloodWaitError as fw:
            STATE["last_font_error"] = f"FloodWait ({fw.seconds}s)"
            return
        except Exception as exc:
            if attempt == 0:
                await asyncio.sleep(0.15)
            else:
                STATE["last_font_error"] = f"{type(exc).__name__}: {exc}"
                log.debug("Auto-font edit skipped: %s", exc)


# ==========================================================
# 4. PROFILE FLOODWAIT & SAFE AUTO-REACT HELPERS
# ==========================================================
async def _update_profile_with_floodwait(
    c: TelegramClient,
    first_name: str,
    last_name: str,
    max_retries: int = NC_MAX_RETRIES,
    max_wait_cap: int = NC_MAX_FLOOD_WAIT,
    on_wait=None,
) -> tuple[bool, str, int]:
    """
    Safely calls account.UpdateProfileRequest with FloodWait backoff & retries.
    Returns (success, status_code, flood_wait_hits).
    """
    flood_hits = 0
    for attempt in range(max_retries + 1):
        try:
            await c(functions.account.UpdateProfileRequest(first_name=first_name, last_name=last_name))
            return True, "OK", flood_hits
        except FloodWaitError as fw:
            flood_hits += 1
            wait_sec = fw.seconds + 1
            log.warning(
                "UpdateProfileRequest hit FloodWait (%ss) [attempt %s/%s]",
                fw.seconds,
                attempt + 1,
                max_retries + 1,
            )
            if fw.seconds > max_wait_cap:
                return False, f"FLOODWAIT_TOO_LONG ({fw.seconds}s)", flood_hits
            if attempt >= max_retries:
                return False, f"FLOODWAIT ({fw.seconds}s)", flood_hits
            if on_wait:
                await on_wait(wait_sec, attempt + 1)
            await asyncio.sleep(wait_sec)
        except (ConnectionError, OSError, asyncio.TimeoutError) as net_err:
            if attempt >= max_retries:
                return False, f"NETWORK ({type(net_err).__name__})", flood_hits
            await asyncio.sleep(2)
        except RPCError as rpc_err:
            err_msg = getattr(rpc_err, "message", "") or type(rpc_err).__name__
            return False, f"RPC:{err_msg}", flood_hits
        except Exception as exc:
            return False, type(exc).__name__, flood_hits
    return False, "MAX_RETRIES", flood_hits


def _emoji_candidates(raw_emoji: str) -> list[str]:
    """Returns variation-selector variants (e.g., ❤️ <-> ❤) for REACTION_INVALID fallback."""
    emoji = (raw_emoji or "").strip()
    if not emoji:
        return []
    candidates = [emoji]
    if "\ufe0f" in emoji:
        stripped = emoji.replace("\ufe0f", "")
        if stripped and stripped not in candidates:
            candidates.append(stripped)
    elif ord(emoji[0]) < 0x1F000:
        with_vs = f"{emoji}\ufe0f"
        if with_vs not in candidates:
            candidates.append(with_vs)
    return candidates


async def _send_reaction_safe(
    c: TelegramClient,
    account_id: int,
    target_msg,
    emoji: str,
    force_test: bool = False,
) -> tuple[bool, str]:
    """
    Sends a Telegram reaction using a properly resolved InputPeer, handles
    variation-selector mismatches, respects per-account FloodWait cooldowns,
    and records diagnostics.
    """
    now = time.monotonic()
    cooldown_until = STATE["autoreact_flood_until"].get(account_id, 0.0)
    if not force_test and now < cooldown_until:
        return False, f"COOLDOWN ({int(cooldown_until - now)}s)"

    # Resolve InputPeer properly (raw int chat_id fails on uncached peers)
    peer = None
    try:
        peer = await target_msg.get_input_chat()
    except Exception:
        pass
    if peer is None:
        try:
            peer = await c.get_input_entity(target_msg.chat_id)
        except Exception as exc:
            err = f"PeerError ({type(exc).__name__})"
            STATE["last_react_error"] = err
            STATE["react_fail_count"] += 1
            return False, err

    candidates = _emoji_candidates(emoji)
    if not candidates:
        return False, "EMPTY_EMOJI"

    last_err = "ReactionInvalidError"
    for cand in candidates:
        try:
            await c(
                functions.messages.SendReactionRequest(
                    peer=peer,
                    msg_id=target_msg.id,
                    big=False,
                    add_to_recent=True,
                    reaction=[types.ReactionEmoji(emoticon=cand)],
                )
            )
            STATE["react_success_count"] += 1
            return True, "OK"
        except MessageNotModifiedError:
            return True, "ALREADY_SET"
        except ReactionInvalidError:
            last_err = f"ReactionInvalid ({emoji} not allowed in this chat)"
            continue
        except FloodWaitError as fw:
            STATE["autoreact_flood_until"][account_id] = time.monotonic() + fw.seconds + 1
            last_err = f"FloodWait ({fw.seconds}s)"
            STATE["last_react_error"] = last_err
            STATE["react_fail_count"] += 1
            return False, last_err
        except (UserBannedInChannelError, ChatWriteForbiddenError):
            last_err = "No permission / banned from reacting here"
            break
        except MessageIdInvalidError:
            last_err = "MessageIdInvalid (service/deleted message)"
            break
        except RPCError as rpc_err:
            err_msg = getattr(rpc_err, "message", "") or type(rpc_err).__name__
            if "REACTIONS_TOO_MANY" in err_msg:
                last_err = "Too many unique reactions on this message"
            elif "REACTION_INVALID" in err_msg:
                last_err = f"ReactionInvalid ({emoji} not allowed in this chat)"
                continue
            else:
                last_err = f"RPC:{err_msg}"
            break
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {exc}"
            break

    STATE["last_react_error"] = last_err
    STATE["react_fail_count"] += 1
    return False, last_err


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

    return {"sent": sent, "requested": count, "flood_hits": flood_hits}


def _stop_all_spam() -> None:
    STATE["spam_active"] = False
    for task in list(STATE["spam_tasks"]):
        if task and not task.done():
            task.cancel()
    STATE["spam_tasks"].clear()


# ==========================================================
# 6. USERBOT COMMANDS & MULTI-ID MASTER/SUDO CONTROLLER
# ==========================================================
def register_userbot_handlers(client: TelegramClient, account_id: int) -> None:
    client.flood_sleep_threshold = 0
    p = "\\" + CMD_PREFIX

    def _is_master_client() -> bool:
        return account_id == OWNER_ID

    def _has_multi_access(event) -> bool:
        if event.out:
            return account_id == OWNER_ID or account_id in STATE["sudo_users"]
        return _is_sudo_uid(event.sender_id)

    def _claim_cmd(event, allow_sudo: bool = True) -> bool:
        if not event.out and event.sender_id in ACTIVE_CLIENTS:
            return False
        if event.out:
            return True
        if not allow_sudo or not _is_sudo_uid(event.sender_id):
            return False
        key = (event.chat_id, event.id)
        now = time.monotonic()
        seen = STATE["sudo_seen_msgs"]
        if len(seen) > 300:
            for k, exp in list(seen.items()):
                if exp < now:
                    seen.pop(k, None)
        if key in seen and seen[key] >= now:
            return False
        seen[key] = now + 10.0
        return True

    # --- AUTO-FONT (NORMAL TEXT) & AFK RESET (STRICTLY OUTGOING) ---
    @client.on(events.NewMessage(outgoing=True))
    async def auto_font_and_afk_reset(event):
        text = event.raw_text or ""

        if STATE["afk_enabled"] and not text.startswith(f"{CMD_PREFIX}afk"):
            elapsed = _format_uptime(time.time() - STATE["afk_since"])
            STATE["afk_enabled"] = False
            STATE["afk_reason"] = ""
            STATE["afk_notified"].clear()
            notice_text = f"🟢 **Back online!** _(Away for `{elapsed}`)_"
            _mark_pre_styled(notice_text)
            notice = await event.respond(notice_text)
            await asyncio.sleep(4)
            await _try_delete(notice)

        if _is_pre_styled(text):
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
            asyncio.create_task(_apply_outgoing_font(event, styled))

    # --- SUDO MANAGEMENT (STRICTLY MASTER ID ONLY) ---
    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}addsudo(?:\s+(.+))?$"))
    async def add_sudo_cmd(event):
        if not _is_master_client():
            return await event.edit("🚫 Only the **Master ID** can add sudo users.")

        arg = (event.pattern_match.group(1) or "").strip()
        uid, name = await _resolve_user_arg(client, event, arg)
        if not uid:
            return await event.edit(
                "ℹ️ **Usage:** `.addsudo <user_id>`, `.addsudo @username`, or reply to a user with `.addsudo`."
            )
        if uid == OWNER_ID:
            return await event.edit("👑 The **Master ID** already has full control.")
        if uid in STATE["sudo_users"]:
            return await event.edit(f"⚠️ `{name}` (`{uid}`) already has sudo access.")

        STATE["sudo_users"].add(uid)
        await event.edit(
            f"✅ **Sudo Granted!**\n"
            f"👤 **User:** `{name}` (`{uid}`)\n"
            f"🛡️ **Total Sudo Users:** `{len(STATE['sudo_users'])}`\n\n"
            f"📌 _To persist across Render restarts, set `SUDO_USERS` to:_\n`{_sudo_env_string()}`"
        )

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}(?:rmsudo|delsudo|unsudo)(?:\s+(.+))?$"))
    async def remove_sudo_cmd(event):
        if not _is_master_client():
            return await event.edit("🚫 Only the **Master ID** can remove sudo users.")

        arg = (event.pattern_match.group(1) or "").strip()
        uid, name = await _resolve_user_arg(client, event, arg)
        if not uid:
            return await event.edit(
                "ℹ️ **Usage:** `.rmsudo <user_id>`, `.rmsudo @username`, or reply to a user with `.rmsudo`."
            )
        if uid == OWNER_ID:
            return await event.edit("👑 Cannot remove the **Master ID**.")
        if uid not in STATE["sudo_users"]:
            return await event.edit(f"⚠️ `{uid}` is not in the sudo list.")

        STATE["sudo_users"].discard(uid)
        await event.edit(
            f"🗑️ **Sudo Removed!**\n"
            f"👤 **User:** `{name}` (`{uid}`)\n"
            f"🛡️ **Remaining Sudo Users:** `{len(STATE['sudo_users'])}`\n"
            f"📌 **Updated `SUDO_USERS`:** `{_sudo_env_string()}`"
        )

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}clearsudo$"))
    async def clear_sudo_cmd(event):
        if not _is_master_client():
            return await event.edit("🚫 Only the **Master ID** can clear sudo users.")

        count = len(STATE["sudo_users"])
        STATE["sudo_users"].clear()
        await event.edit(f"🧹 Cleared **`{count}`** sudo user(s). Only the **Master ID** has control now.")

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}(?:sudolist|sudos)$"))
    async def sudo_list_cmd(event):
        if not _is_master_client():
            return await event.edit("🚫 Only the **Master ID** can view the sudo list.")

        if not STATE["sudo_users"]:
            return await event.edit(
                "🛡️ **No sudo users added yet.**\n"
                "ℹ️ Use `.addsudo <id / @username>` or reply to a user with `.addsudo`."
            )

        lines = [f"🛡️ **Sudo Users ({len(STATE['sudo_users'])})**\n"]
        for i, uid in enumerate(sorted(STATE["sudo_users"]), 1):
            label = f"🔗 {ACTIVE_CLIENTS[uid]['name']}" if uid in ACTIVE_CLIENTS else "👤 External User"
            lines.append(f"`{i}.` `{uid}` — {label}")
        lines.append(f"\n📌 **Render `SUDO_USERS` env:** `{_sudo_env_string()}`")
        await event.edit("\n".join(lines))

    # --- MASTER-ONLY SUB-ID NAME CHANGER (.nc <name>, .ncrevert) WITH FLOODWAIT HANDLER ---
    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}nc(?:\s+(.+))?$"))
    async def rename_sub_ids_cmd(event):
        if not _is_master_client():
            return await event.edit("🚫 Only the **Master ID** can use `.nc`.")

        base_name = (event.pattern_match.group(1) or "").strip()
        if not base_name:
            return await event.edit(
                "✏️ **Sub-ID Name Changer**\n\n"
                "• **Usage:** `.nc <base name>`\n"
                "• **Example:** `.nc Shivam userbots`\n"
                "• **Output:** `Shivam userbots¹`, `Shivam userbots²`, `Shivam userbots³`, ...\n"
                "• **Restore:** `.ncrevert`\n"
                f"• **FloodWait Handler:** Auto-retries up to `{NC_MAX_RETRIES}x` (cap `{NC_MAX_FLOOD_WAIT}s`)"
            )

        sub_entries = sorted(
            ((uid, info) for uid, info in ACTIVE_CLIENTS.items() if uid != OWNER_ID),
            key=_env_sort_key,
        )
        if not sub_entries:
            return await event.edit("⚠️ No linked sub-IDs found. Only the **Master ID** is logged in.")

        status_msg = await event.edit(
            f"⏳ **Renaming `{len(sub_entries)}` sub-ID(s) to `{base_name}¹`...**\n"
            f"_(Auto FloodWait backoff enabled)_"
        )
        status_lock = asyncio.Lock()
        last_edit_ts = [time.monotonic()]

        async def _notify_wait(label: str, wait_sec: int, attempt_no: int) -> None:
            async with status_lock:
                if time.monotonic() - last_edit_ts[0] < 2.0:
                    return
                last_edit_ts[0] = time.monotonic()
                try:
                    await status_msg.edit(
                        f"⏳ **FloodWait on `{label}`** — sleeping `{wait_sec}s` "
                        f"(retry `{attempt_no}/{NC_MAX_RETRIES}`)..."
                    )
                except Exception:
                    pass

        async def _rename_one(idx: int, uid: int, info: dict) -> tuple[str, str, str, int]:
            await asyncio.sleep(0.25 * (idx - 1))  # Stagger to reduce burst FloodWaits
            c: TelegramClient = info["client"]
            old_display = info.get("name") or str(uid)
            sup = _to_superscript(idx)
            if len(base_name) + len(sup) > 64:
                trimmed_base = base_name[: max(1, 64 - len(sup))].rstrip()
            else:
                trimmed_base = base_name
            new_name = f"{trimmed_base}{sup}"

            if not c.is_connected():
                return old_display, new_name, "OFFLINE", 0

            ok, status, fw_hits = await _update_profile_with_floodwait(
                c,
                first_name=new_name,
                last_name="",
                on_wait=lambda s, a: _notify_wait(old_display, s, a),
            )
            if ok:
                info["name"] = new_name
            return old_display, new_name, status, fw_hits

        results = await asyncio.gather(
            *(_rename_one(i, uid, info) for i, (uid, info) in enumerate(sub_entries, 1))
        )

        ok_count = sum(1 for _, _, st, _ in results if st == "OK")
        total_fw = sum(fw for _, _, _, fw in results)
        fw_note = f" • ⏳ `{total_fw}` FloodWait(s) handled" if total_fw else ""
        lines = [f"✨ **Sub-ID Rename Complete** (`{ok_count}/{len(results)}` updated{fw_note})\n"]
        for old_name, new_name, st, fw in results:
            if st == "OK":
                retry_tag = f" _(after {fw} FloodWait)_" if fw else ""
                lines.append(f"✅ `{old_name}` ➝ **{new_name}**{retry_tag}")
            else:
                lines.append(f"❌ `{old_name}` ➝ failed (`{st}`)")
        await status_msg.edit("\n".join(lines))

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}ncrevert$"))
    async def revert_sub_id_names_cmd(event):
        if not _is_master_client():
            return await event.edit("🚫 Only the **Master ID** can use `.ncrevert`.")

        sub_entries = sorted(
            ((uid, info) for uid, info in ACTIVE_CLIENTS.items() if uid != OWNER_ID),
            key=_env_sort_key,
        )
        if not sub_entries:
            return await event.edit("⚠️ No linked sub-IDs found.")

        status_msg = await event.edit(
            f"🔄 **Restoring original names for `{len(sub_entries)}` sub-ID(s)...**"
        )
        status_lock = asyncio.Lock()
        last_edit_ts = [time.monotonic()]

        async def _notify_wait(label: str, wait_sec: int, attempt_no: int) -> None:
            async with status_lock:
                if time.monotonic() - last_edit_ts[0] < 2.0:
                    return
                last_edit_ts[0] = time.monotonic()
                try:
                    await status_msg.edit(
                        f"⏳ **FloodWait on `{label}`** — sleeping `{wait_sec}s` "
                        f"(retry `{attempt_no}/{NC_MAX_RETRIES}`)..."
                    )
                except Exception:
                    pass

        async def _restore_one(idx: int, uid: int, info: dict) -> tuple[str, str, int]:
            await asyncio.sleep(0.25 * (idx - 1))
            c: TelegramClient = info["client"]
            orig_first = info.get("orig_first_name") or info.get("name") or "User"
            orig_last = info.get("orig_last_name") or ""
            full_label = f"{orig_first} {orig_last}".strip()
            if not c.is_connected():
                return full_label, "OFFLINE", 0

            ok, status, fw_hits = await _update_profile_with_floodwait(
                c,
                first_name=orig_first,
                last_name=orig_last,
                on_wait=lambda s, a: _notify_wait(full_label, s, a),
            )
            if ok:
                info["name"] = orig_first
            return full_label, status, fw_hits

        results = await asyncio.gather(
            *(_restore_one(i, uid, info) for i, (uid, info) in enumerate(sub_entries, 1))
        )
        ok_count = sum(1 for _, st, _ in results if st == "OK")
        total_fw = sum(fw for _, _, fw in results)
        fw_note = f" • ⏳ `{total_fw}` FloodWait(s) handled" if total_fw else ""
        lines = [f"♻️ **Sub-ID Names Restored** (`{ok_count}/{len(results)}`{fw_note})\n"]
        for restored_name, st, fw in results:
            if st == "OK":
                retry_tag = f" _(after {fw} FloodWait)_" if fw else ""
                lines.append(f"✅ Restored ➝ **{restored_name}**{retry_tag}")
            else:
                lines.append(f"❌ `{restored_name}` ➝ failed (`{st}`)")
        await status_msg.edit("\n".join(lines))

    # --- FONT CONTROLS (.font, .setfont, .fontar, .fontspam) ---
    @client.on(events.NewMessage(pattern=rf"^{p}font(?:\s+(.*))?$"))
    async def font_cmd(event):
        if not _claim_cmd(event):
            return
        arg = (event.pattern_match.group(1) or "").strip().lower()
        if not arg:
            status = "🟢 ON" if STATE["font_enabled"] else "🔴 OFF"
            sample = convert_font("Shivam", STATE["font_style"])
            return await _reply_or_edit(
                event,
                f"🎨 **Auto-Font Status**\n\n"
                f"• **State:** {status} | **Style:** `{STATE['font_style']}` ({sample})\n"
                f"• **Auto-Reply Font:** `{'ON' if STATE['font_on_autoreply'] else 'OFF'}` (`.fontar on/off`)\n"
                f"• **Spam Font:** `{'ON' if STATE['font_on_spam'] else 'OFF'}` (`.fontspam on/off`)\n"
                f"• **Spam Lock:** `{STATE['spam_active']}` | **Last Error:** `{STATE['last_font_error']}`\n\n"
                f"ℹ️ **Usage:** `.font on` | `.font off` | `.font list` | `.font custom` | `.font <style>`",
            )
        if arg == "on":
            STATE["font_enabled"] = True
            STATE["spam_active"] = False
            return await _reply_or_edit(event, f"🎨 Auto-Font **enabled** (`{STATE['font_style']}`) ✅")
        if arg == "off":
            STATE["font_enabled"] = False
            return await _reply_or_edit(event, "🎨 Auto-Font **disabled** 🔴")
        if arg == "list":
            return await _reply_or_edit(event, f"🎨 **Available Fonts ({len(ALL_FONT_NAMES)})**\n\n{get_font_preview()}")
        if arg in ALL_FONT_NAMES:
            STATE["font_style"] = arg
            STATE["font_enabled"] = True
            STATE["spam_active"] = False
            return await _reply_or_edit(event, f"✨ {convert_font(f'Font set to {arg}', arg)}")
        await _reply_or_edit(event, f"⚠️ Unknown font `{arg}`. Send `.font list` to see all `{len(ALL_FONT_NAMES)}` styles.")

    @client.on(events.NewMessage(pattern=rf"^{p}setfont\s+(upper|lower)\s+(.+)$"))
    async def set_custom_font_cmd(event):
        global CUSTOM_FONT_UPPER, CUSTOM_FONT_LOWER
        if not _claim_cmd(event):
            return
        target = event.pattern_match.group(1).lower()
        chars = event.pattern_match.group(2).strip()
        glyphs = _split_graphemes(chars)
        if len(glyphs) != 26:
            return await _reply_or_edit(
                event,
                f"⚠️ Expected **26** characters for A–Z, but got **`{len(glyphs)}`**.",
            )
        if target == "upper":
            CUSTOM_FONT_UPPER = chars
        else:
            CUSTOM_FONT_LOWER = chars
        FONT_TABLES["custom"] = _build_custom_font_map(CUSTOM_FONT_UPPER, CUSTOM_FONT_LOWER)
        STATE["font_style"] = "custom"
        STATE["font_enabled"] = True
        STATE["spam_active"] = False
        await _reply_or_edit(
            event,
            f"✅ Custom `{target}` font updated (`26/26` chars)!\n"
            f"✨ **Preview:** {convert_font('Shivam Userbot', 'custom')}",
        )

    @client.on(events.NewMessage(pattern=rf"^{p}fontar(?:\s+(on|off))?$"))
    async def font_autoreply_toggle(event):
        if not _claim_cmd(event):
            return
        arg = (event.pattern_match.group(1) or "").lower()
        if arg in ("on", "off"):
            STATE["font_on_autoreply"] = arg == "on"
        state_txt = "🟢 ON" if STATE["font_on_autoreply"] else "🔴 OFF"
        return await _reply_or_edit(event, f"💬 Font on Auto-Reply: **{state_txt}**")

    @client.on(events.NewMessage(pattern=rf"^{p}fontspam(?:\s+(on|off))?$"))
    async def font_spam_toggle(event):
        if not _claim_cmd(event):
            return
        arg = (event.pattern_match.group(1) or "").lower()
        if arg in ("on", "off"):
            STATE["font_on_spam"] = arg == "on"
        state_txt = "🟢 ON" if STATE["font_on_spam"] else "🔴 OFF"
        return await _reply_or_edit(event, f"💥 Font on Spam: **{state_txt}**")

    # --- INDIVIDUAL .READY REPLY FROM EVERY LOGGED-IN ID (NO USER ID SHOWN) ---
    @client.on(events.NewMessage(pattern=rf"^{p}ready$"))
    async def ready_cmd(event):
        if not _claim_cmd(event) or not _has_multi_access(event):
            return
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
                msg_text = f"⚡ I m ready 𝓢𝓱𝓲𝓿𝓪𝓶 BOSS 😈 ({ms} ms)"
                _mark_pre_styled(msg_text)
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

    # --- MASTER / SUDO MULTI-ACCOUNT COMMANDS ---
    @client.on(events.NewMessage(pattern=rf"^{p}accounts$"))
    async def accounts_cmd(event):
        if not _claim_cmd(event):
            return
        if not _has_multi_access(event):
            return await _reply_or_edit(event, "🚫 Only the **Master ID** or **Sudo users** can view all accounts.")
        if not ACTIVE_CLIENTS:
            return await _reply_or_edit(event, "⚠️ No logged-in accounts.")
        lines = [f"👥 **Logged-In Accounts ({len(ACTIVE_CLIENTS)})**\n"]
        for i, (uid, info) in enumerate(sorted(ACTIVE_CLIENTS.items(), key=_env_sort_key), 1):
            role = "👑 Master" if uid == OWNER_ID else ("🛡️ Sudo" if _is_sudo_uid(uid) else "🔗 Linked")
            uname = f"@{info['username']}" if info.get("username") else "no username"
            env_tag = info.get("env_key") or "Runtime Login"
            status = "🟢 Online" if info["client"].is_connected() else "🔴 Offline"
            lines.append(f"`{i}.` `{info['name']}` ({uname} | `{uid}`) — {role} | `{env_tag}` | {status}")
        await _reply_or_edit(event, "\n".join(lines))

    @client.on(events.NewMessage(pattern=rf"^{p}allspam\s+(\d+)\s+(.+)$"))
    async def all_spam_cmd(event):
        if not _claim_cmd(event):
            return
        if not _has_multi_access(event):
            return await _reply_or_edit(event, "🚫 Only the **Master ID** or **Sudo users** can control all accounts.")
        count = int(event.pattern_match.group(1))
        styled_text = _apply_font_if_enabled(event.pattern_match.group(2), "font_on_spam")
        chat_id = event.chat_id
        await _try_delete(event)

        async def _account_loop(c: TelegramClient):
            for _ in range(count):
                if not STATE["spam_active"]:
                    break
                await _fire_and_ignore_flood(c.send_message(chat_id, styled_text))

        async def _run_all_accounts():
            STATE["spam_active"] = True
            workers = [asyncio.create_task(_account_loop(info["client"])) for info in list(ACTIVE_CLIENTS.values())]
            STATE["spam_tasks"].extend(workers)
            try:
                await asyncio.gather(*workers, return_exceptions=True)
            finally:
                STATE["spam_active"] = False
                for w in workers:
                    if w in STATE["spam_tasks"]:
                        STATE["spam_tasks"].remove(w)

        t = asyncio.create_task(_run_all_accounts())
        STATE["spam_tasks"].append(t)

    @client.on(events.NewMessage(pattern=rf"^{p}allsspam\s+(\d+)\s+(.+)$"))
    async def all_super_spam_cmd(event):
        if not _claim_cmd(event):
            return
        if not _has_multi_access(event):
            return await _reply_or_edit(event, "🚫 Only the **Master ID** or **Sudo users** can control all accounts.")
        count = int(event.pattern_match.group(1))
        styled_text = _apply_font_if_enabled(event.pattern_match.group(2), "font_on_spam")
        chat_id = event.chat_id
        reply_to = event.reply_to_msg_id
        await _try_delete(event)

        async def _run_all_super():
            STATE["spam_active"] = True
            workers = [
                asyncio.create_task(run_super_spam(info["client"], chat_id, styled_text, count, reply_to=reply_to))
                for info in list(ACTIVE_CLIENTS.values())
            ]
            STATE["spam_tasks"].extend(workers)
            try:
                await asyncio.gather(*workers, return_exceptions=True)
            finally:
                STATE["spam_active"] = False
                for w in workers:
                    if w in STATE["spam_tasks"]:
                        STATE["spam_tasks"].remove(w)

        t = asyncio.create_task(_run_all_super())
        STATE["spam_tasks"].append(t)

    @client.on(events.NewMessage(pattern=rf"^{p}allar(?:\s+(.*))?$"))
    async def all_autoreply_cmd(event):
        if not _claim_cmd(event):
            return
        if not _has_multi_access(event):
            return await _reply_or_edit(event, "🚫 Only the **Master ID** or **Sudo users** can control all accounts.")
        raw = (event.pattern_match.group(1) or "").strip()
        replied = await event.get_reply_message()

        if raw.lower() == "stop":
            STATE["ar_users"].clear()
            STATE["ar_user_custom"].clear()
            return await _reply_or_edit(event, "🛑 Stopped Auto-Reply across **all** logged-in accounts.")

        if not replied:
            return await _reply_or_edit(
                event,
                "ℹ️ Reply to a target user with `.allar` (saved list) or `.allar <custom text>`.",
            )

        uid = replied.sender_id
        if not uid or uid in ACTIVE_CLIENTS:
            return await _reply_or_edit(event, "⚠️ Cannot target one of your own logged-in accounts.")

        if raw:
            STATE["ar_user_custom"][uid] = raw
            STATE["ar_users"].add(uid)
            return await _reply_or_edit(
                event,
                f"🚀 All **`{len(ACTIVE_CLIENTS)}`** ID(s) now **Auto-Replying** to `{uid}`!\n💬 **Text:** `{raw}`",
            )

        if uid in STATE["ar_users"]:
            STATE["ar_users"].discard(uid)
            STATE["ar_user_custom"].pop(uid, None)
            return await _reply_or_edit(event, f"🛑 Stopped Auto-Reply on `{uid}` across all accounts.")

        if not STATE["ar_messages"]:
            return await _reply_or_edit(event, "⚠️ Auto-reply list is empty. Add texts in `main.py` or `.ar add <text>`.")

        STATE["ar_users"].add(uid)
        await _reply_or_edit(
            event,
            f"🚀 All **`{len(ACTIVE_CLIENTS)}`** ID(s) now **Auto-Replying** to `{uid}` (`{len(STATE['ar_messages'])}` saved texts).",
        )

    @client.on(events.NewMessage(pattern=rf"^{p}(?:stopspam|allstop)$"))
    async def stop_spam_cmd(event):
        if not _claim_cmd(event):
            return
        if not _has_multi_access(event):
            return await _reply_or_edit(event, "🚫 Only the **Master ID** or **Sudo users** can stop all spam.")
        _stop_all_spam()
        await _reply_or_edit(event, "🛑 All spam tasks across all accounts stopped immediately.")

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

    @client.on(events.NewMessage(pattern=rf"^{p}(?:ar|autoreply)(?:\s+(.*))?$"))
    async def autoreply_cmd(event):
        if not _claim_cmd(event):
            return
        raw = (event.pattern_match.group(1) or "").strip()
        replied = await event.get_reply_message()

        parts = raw.split(maxsplit=1)
        sub = parts[0].lower() if parts else ""
        val = parts[1].strip() if len(parts) > 1 else ""

        if sub == "add":
            if not val and replied:
                val = (replied.raw_text or "").strip()
            if not val:
                return await _reply_or_edit(event, "ℹ️ **Usage:** `.ar add <text>` or reply to a message with `.ar add`.")
            STATE["ar_messages"].append(val)
            return await _reply_or_edit(event, f"✅ Added auto-reply **`#{len(STATE['ar_messages'])}`**:\n`{val}`")

        if replied and sub not in ("del", "list", "mode", "dm", "stop", "clear"):
            uid = replied.sender_id
            if not uid or uid == account_id or uid in ACTIVE_CLIENTS:
                return await _reply_or_edit(event, "⚠️ Cannot target your own account.")

            if raw.lower() == "off":
                STATE["ar_users"].discard(uid)
                STATE["ar_user_custom"].pop(uid, None)
                return await _reply_or_edit(event, f"🛑 Auto-Reply **stopped** for `{uid}`.")

            if raw:
                STATE["ar_user_custom"][uid] = raw
                STATE["ar_users"].add(uid)
                return await _reply_or_edit(event, f"⚡ Instant Auto-Reply **ON** for `{uid}`\n💬 **Text:** `{raw}`")

            if uid in STATE["ar_users"]:
                STATE["ar_users"].discard(uid)
                STATE["ar_user_custom"].pop(uid, None)
                return await _reply_or_edit(event, f"🛑 Auto-Reply **OFF** for `{uid}`.")

            if not STATE["ar_messages"]:
                return await _reply_or_edit(
                    event,
                    "⚠️ Your auto-reply list is empty. Add text in `main.py` (`AUTO_REPLY_MESSAGES`) or run `.ar add <text>`.",
                )
            STATE["ar_users"].add(uid)
            return await _reply_or_edit(
                event,
                f"⚡ Instant Auto-Reply **ON** for `{uid}` (`{len(STATE['ar_messages'])}` saved texts, mode: `{STATE['ar_mode']}`).",
            )

        if sub == "del" and val.isdigit():
            idx = int(val) - 1
            if 0 <= idx < len(STATE["ar_messages"]):
                removed = STATE["ar_messages"].pop(idx)
                return await _reply_or_edit(event, f"🗑️ Removed **`#{val}`**: `{removed}`")
            return await _reply_or_edit(event, "⚠️ Invalid message number. Check `.ar list`.")

        if sub == "clear":
            STATE["ar_messages"].clear()
            return await _reply_or_edit(event, "🧹 Cleared all saved auto-reply texts.")

        if sub == "stop":
            STATE["ar_users"].clear()
            STATE["ar_user_custom"].clear()
            STATE["ar_dm_all"] = False
            return await _reply_or_edit(event, "🛑 Stopped auto-reply for all targeted users and DMs.")

        if sub == "mode" and val.lower() in ("cycle", "random"):
            STATE["ar_mode"] = val.lower()
            return await _reply_or_edit(event, f"🔁 Auto-Reply mode set to **`{STATE['ar_mode']}`**.")

        if sub == "dm" and val.lower() in ("on", "off"):
            STATE["ar_dm_all"] = val.lower() == "on"
            state_txt = "🟢 ON" if STATE["ar_dm_all"] else "🔴 OFF"
            return await _reply_or_edit(event, f"📩 All-DM Auto-Reply: **{state_txt}**")

        if sub == "list" or not sub:
            lines = [
                "💬 **Instant Auto-Reply Status**\n",
                f"• **Font on AR:** `{'ON' if STATE['font_on_autoreply'] else 'OFF'}` (`{STATE['font_style']}`)",
                f"• **Targets:** `{len(STATE['ar_users'])}` {list(STATE['ar_users']) or ''}",
                f"• **All DMs:** `{'ON' if STATE['ar_dm_all'] else 'OFF'}` | **Mode:** `{STATE['ar_mode']}`\n",
                "📝 **Saved Texts:**",
            ]
            if STATE["ar_messages"]:
                for i, msg in enumerate(STATE["ar_messages"], 1):
                    lines.append(f"`{i}.` {msg}")
            else:
                lines.append("_(empty — add in `AUTO_REPLY_MESSAGES` or `.ar add <text>`)_")
            lines.append(
                "\nℹ️ **Usage:** Reply with `.ar` / `.ar <text>` | `.ar add <text>` | `.ar del <no>` | `.ar stop` | `.allar`"
            )
            return await _reply_or_edit(event, "\n".join(lines))

        await _reply_or_edit(event, "⚠️ Invalid `.ar` usage. Send `.ar` to view commands.")

    # --- STANDARD & SUPER SPAM SUITE (FONT-STYLED) ---
    @client.on(events.NewMessage(pattern=rf"^{p}(?:sspam|superspam)\s+(\d+)\s+(.+)$"))
    async def super_spam_cmd(event):
        if not _claim_cmd(event):
            return
        if STATE["spam_active"]:
            return await _reply_or_edit(event, "⚠️ A spam task is already running. Send `.stopspam` first.")
        count = int(event.pattern_match.group(1))
        styled_text = _apply_font_if_enabled(event.pattern_match.group(2), "font_on_spam")
        if count <= 0:
            return await _reply_or_edit(event, "⚠️ Count must be greater than `0`.")
        reply_to = event.reply_to_msg_id
        await _try_delete(event)

        async def _wrapped():
            try:
                await run_super_spam(client, event.chat_id, styled_text, count, reply_to=reply_to)
            finally:
                STATE["spam_active"] = False

        t = asyncio.create_task(_wrapped())
        STATE["spam_tasks"].append(t)

    @client.on(events.NewMessage(pattern=rf"^{p}rsspam\s+(\d+)$"))
    async def reply_super_spam_cmd(event):
        if not _claim_cmd(event):
            return
        if STATE["spam_active"]:
            return await _reply_or_edit(event, "⚠️ A spam task is already running. Send `.stopspam` first.")
        replied = await event.get_reply_message()
        if not replied:
            return await _reply_or_edit(event, "ℹ️ Reply to a message/media to super-spam it.")
        count = int(event.pattern_match.group(1))
        if count <= 0:
            return await _reply_or_edit(event, "⚠️ Count must be greater than `0`.")
        await _try_delete(event)

        async def _wrapped():
            try:
                await run_super_spam(client, event.chat_id, replied, count)
            finally:
                STATE["spam_active"] = False

        t = asyncio.create_task(_wrapped())
        STATE["spam_tasks"].append(t)

    @client.on(events.NewMessage(pattern=rf"^{p}spamworkers(?:\s+(\d+))?$"))
    async def spam_workers_cmd(event):
        if not _claim_cmd(event):
            return
        val = event.pattern_match.group(1)
        if not val:
            return await _reply_or_edit(
                event,
                f"🚀 **Super Spam Workers:** `{STATE['super_spam_workers']}` _(Range: `1–15`)_\n"
                f"ℹ️ **Usage:** `.spamworkers <number>`",
            )
        n = max(1, min(int(val), 15))
        STATE["super_spam_workers"] = n
        await _reply_or_edit(event, f"🚀 Super Spam parallel workers set to **`{n}`** ✅")

    @client.on(events.NewMessage(pattern=rf"^{p}spam\s+(\d+)\s+(.+)$"))
    async def spam_cmd(event):
        if not _claim_cmd(event):
            return
        count = int(event.pattern_match.group(1))
        styled_text = _apply_font_if_enabled(event.pattern_match.group(2), "font_on_spam")
        await _try_delete(event)
        STATE["spam_active"] = True
        try:
            for _ in range(count):
                if not STATE["spam_active"]:
                    break
                await _fire_and_ignore_flood(client.send_message(event.chat_id, styled_text))
        finally:
            STATE["spam_active"] = False

    @client.on(events.NewMessage(pattern=rf"^{p}dspam\s+(\d+(?:\.\d+)?)\s+(\d+)\s+(.+)$"))
    async def delay_spam_cmd(event):
        if not _claim_cmd(event):
            return
        delay = float(event.pattern_match.group(1))
        count = int(event.pattern_match.group(2))
        styled_text = _apply_font_if_enabled(event.pattern_match.group(3), "font_on_spam")
        await _try_delete(event)
        STATE["spam_active"] = True
        try:
            for _ in range(count):
                if not STATE["spam_active"]:
                    break
                await _fire_and_ignore_flood(client.send_message(event.chat_id, styled_text))
                await _interruptible_sleep(delay)
        finally:
            STATE["spam_active"] = False

    @client.on(events.NewMessage(pattern=rf"^{p}rspam\s+(\d+)$"))
    async def reply_spam_cmd(event):
        if not _claim_cmd(event):
            return
        replied = await event.get_reply_message()
        if not replied:
            return await _reply_or_edit(event, "ℹ️ Reply to a message/media to repeat it.")
        count = int(event.pattern_match.group(1))
        await _try_delete(event)
        STATE["spam_active"] = True
        try:
            for _ in range(count):
                if not STATE["spam_active"]:
                    break
                await _fire_and_ignore_flood(client.send_message(event.chat_id, replied))
        finally:
            STATE["spam_active"] = False

    # --- INVITE & MULTI-ID JOIN (.invite, .inviteids, .alljoin) ---
    async def _add_user_to_current_chat(inviter: TelegramClient, chat, target_user) -> str:
        try:
            if isinstance(chat, types.Channel):
                await inviter(functions.channels.InviteToChannelRequest(channel=chat, users=[target_user]))
            elif isinstance(chat, types.Chat):
                await inviter(
                    functions.messages.AddChatUserRequest(
                        chat_id=chat.id,
                        user_id=target_user,
                        fwd_limit=50,
                    )
                )
            else:
                return "NOT_A_GROUP"
            return "ADDED"
        except UserAlreadyParticipantError:
            return "ALREADY_IN"
        except UserPrivacyRestrictedError:
            return "PRIVACY_BLOCKED"
        except ChatAdminRequiredError:
            return "NO_PERMISSION"
        except FloodWaitError as fw:
            return f"FLOODWAIT_{fw.seconds}S"
        except Exception as exc:
            return f"ERROR_{type(exc).__name__}"

    async def _resolve_linked_account(inviter: TelegramClient, target_uid: int):
        try:
            return await inviter.get_input_entity(target_uid)
        except Exception:
            pass

        entry = ACTIVE_CLIENTS.get(target_uid)
        if not entry:
            return None

        try:
            other_me = await entry["client"].get_me()
            entry["username"] = (other_me.username or "").lower()
            if getattr(other_me, "username", None):
                return await inviter.get_input_entity(other_me.username)
            if getattr(other_me, "phone", None):
                imported = await inviter(
                    functions.contacts.ImportContactsRequest(
                        contacts=[
                            types.InputPhoneContact(
                                client_id=random.randrange(-2**63, 2**63),
                                phone=f"+{other_me.phone.lstrip('+')}",
                                first_name=other_me.first_name or "ID",
                                last_name="",
                            )
                        ]
                    )
                )
                if imported.users:
                    return await inviter.get_input_entity(imported.users[0].id)
        except Exception:
            pass
        return None

    @client.on(events.NewMessage(pattern=rf"^{p}invite(?:\s+(.+))?$"))
    async def invite_user_cmd(event):
        if not _claim_cmd(event):
            return
        if event.is_private:
            return await _reply_or_edit(event, "⚠️ Run `.invite` inside a group or channel.")

        arg = (event.pattern_match.group(1) or "").strip()
        replied = await event.get_reply_message()
        chat = await event.get_chat()

        target = None
        if arg:
            lookup = int(arg) if arg.isdigit() else arg
            try:
                target = await client.get_input_entity(lookup)
            except Exception:
                return await _reply_or_edit(event, f"❌ Could not find user `{arg}`.")
        elif replied and replied.sender_id:
            try:
                target = await client.get_input_entity(replied.sender_id)
            except Exception:
                return await _reply_or_edit(event, "❌ Could not resolve the replied user.")
        else:
            return await _reply_or_edit(
                event,
                "ℹ️ **Usage:** `.invite @username`, `.invite <user_id>`, or reply to a user with `.invite`.",
            )

        status_msg = await _reply_or_edit(event, "⏳ Inviting user...")
        res = await _add_user_to_current_chat(client, chat, target)
        if res == "ADDED":
            await status_msg.edit("✅ User **invited** successfully!")
        elif res == "ALREADY_IN":
            await status_msg.edit("ℹ️ User is **already** in this chat.")
        elif res == "PRIVACY_BLOCKED":
            await status_msg.edit("🔒 User's Telegram privacy settings restrict group invites.")
        elif res == "NO_PERMISSION":
            await status_msg.edit("🚫 You don't have permission to add members here.")
        else:
            await status_msg.edit(f"❌ Invite failed (`{res}`).")

    @client.on(events.NewMessage(pattern=rf"^{p}inviteids$"))
    async def invite_all_logged_ids_cmd(event):
        if not _claim_cmd(event):
            return
        if not _has_multi_access(event):
            return await _reply_or_edit(event, "🚫 Only the **Master ID** or **Sudo users** can invite linked accounts.")
        if event.is_private:
            return await _reply_or_edit(event, "⚠️ Run `.inviteids` inside a group or channel.")

        other_ids = [uid for uid in ACTIVE_CLIENTS if uid != account_id]
        if not other_ids:
            return await _reply_or_edit(event, "⚠️ No other logged-in IDs found in memory. Check `.accounts`.")

        chat = await event.get_chat()
        status_msg = await _reply_or_edit(event, f"⏳ Adding **`{len(other_ids)}`** linked ID(s) into this chat...")

        pending_link_join: list[int] = []
        report_lines: list[str] = []

        for uid in other_ids:
            name = ACTIVE_CLIENTS[uid]["name"]
            target = await _resolve_linked_account(client, uid)
            if not target:
                pending_link_join.append(uid)
                continue

            status = await _add_user_to_current_chat(client, chat, target)
            if status in ("ADDED", "ALREADY_IN"):
                report_lines.append(f"✅ `{name}` — **{status}**")
            else:
                pending_link_join.append(uid)
            await asyncio.sleep(0.4)

        if pending_link_join:
            invite_hash = None
            public_username = getattr(chat, "username", None)
            if not public_username:
                try:
                    exported = await client(functions.messages.ExportChatInviteRequest(peer=chat))
                    link = getattr(exported, "link", "")
                    m = re.search(r"(?:t\.me/\+|t\.me/joinchat/)([A-Za-z0-9_-]+)", link)
                    if m:
                        invite_hash = m.group(1)
                except Exception:
                    pass

            for uid in pending_link_join:
                info = ACTIVE_CLIENTS.get(uid)
                if not info:
                    continue
                name = info["name"]
                other_c: TelegramClient = info["client"]
                try:
                    if public_username:
                        await other_c(functions.channels.JoinChannelRequest(public_username))
                        report_lines.append(f"✅ `{name}` — **JOINED_PUBLIC**")
                    elif invite_hash:
                        await other_c(functions.messages.ImportChatInviteRequest(invite_hash))
                        report_lines.append(f"✅ `{name}` — **JOINED_VIA_LINK**")
                    else:
                        report_lines.append(
                            f"❌ `{name}` — **FAILED** _(Set `@username` or allow invite links)_"
                        )
                except UserAlreadyParticipantError:
                    report_lines.append(f"ℹ️ `{name}` — **ALREADY_IN**")
                except FloodWaitError as fw:
                    report_lines.append(f"⏳ `{name}` — **FLOODWAIT ({fw.seconds}s)**")
                except Exception as exc:
                    report_lines.append(f"❌ `{name}` — **FAILED ({type(exc).__name__})**")
                await asyncio.sleep(0.4)

        await status_msg.edit(
            f"📨 **Multi-ID Invite Report ({len(other_ids)} Linked IDs)**\n\n" + "\n".join(report_lines)
        )

    @client.on(events.NewMessage(pattern=rf"^{p}alljoin\s+(.+)$"))
    async def all_accounts_join_cmd(event):
        if not _claim_cmd(event):
            return
        if not _has_multi_access(event):
            return await _reply_or_edit(event, "🚫 Only the **Master ID** or **Sudo users** can run `.alljoin`.")

        target_link = event.pattern_match.group(1).strip()
        invite_match = re.search(r"(?:t\.me/\+|t\.me/joinchat/)([A-Za-z0-9_-]+)", target_link)

        status_msg = await _reply_or_edit(event, f"⏳ Joining **`{len(ACTIVE_CLIENTS)}`** logged-in ID(s)...")

        async def _join_one(c: TelegramClient) -> str:
            try:
                if invite_match:
                    await c(functions.messages.ImportChatInviteRequest(invite_match.group(1)))
                else:
                    clean = target_link.replace("https://t.me/", "").replace("http://t.me/", "").strip("/")
                    await c(functions.channels.JoinChannelRequest(clean))
                return "JOINED"
            except UserAlreadyParticipantError:
                return "ALREADY"
            except InviteHashExpiredError:
                return "EXPIRED"
            except FloodWaitError:
                return "FLOOD"
            except Exception:
                return "FAILED"

        results = await asyncio.gather(*(_join_one(info["client"]) for info in list(ACTIVE_CLIENTS.values())))
        joined = results.count("JOINED")
        already = results.count("ALREADY")
        failed = len(results) - joined - already

        await status_msg.edit(
            f"🚀 **Multi-ID Join Complete**\n\n"
            f"✅ **Joined:** `{joined}`\n"
            f"ℹ️ **Already In:** `{already}`\n"
            f"❌ **Failed / Expired:** `{failed}`"
        )

    # --- REBUILT AUTO-REACT SYSTEM (FIXED PEER, FALLBACK, COOLDOWN, DIAGNOSTICS) ---
    @client.on(events.NewMessage(incoming=True))
    async def auto_react_listener(event):
        if event.out or isinstance(event.message, types.MessageService) or getattr(event.message, "action", None):
            return
        sender_id = event.sender_id
        if sender_id == account_id:
            return

        emoji = None
        if sender_id is not None and sender_id in STATE["autoreact_users"]:
            emoji = STATE["autoreact_users"][sender_id]
        elif event.chat_id in STATE["autoreact_chats"]:
            if sender_id is not None and sender_id in ACTIVE_CLIENTS:
                return
            emoji = STATE["autoreact_chats"][event.chat_id]
        elif STATE["autoreact_global"]:
            if sender_id is not None and sender_id in ACTIVE_CLIENTS:
                return
            emoji = STATE["autoreact_emoji"]

        if not emoji:
            return

        async def _do_react():
            ok, status = await _send_reaction_safe(client, account_id, event, emoji)
            if not ok and not status.startswith("COOLDOWN"):
                log.warning(
                    "Auto-React failed [acct=%s chat=%s msg=%s emoji=%s]: %s",
                    account_id,
                    event.chat_id,
                    event.id,
                    emoji,
                    status,
                )

        asyncio.create_task(_do_react())

    @client.on(events.NewMessage(pattern=rf"^{p}autoreact(?:\s+(.*))?$"))
    async def autoreact_cmd(event):
        if not _claim_cmd(event):
            return
        raw = (event.pattern_match.group(1) or "").strip()
        parts = raw.split()

        if not parts or parts[0].lower() in ("status", "list"):
            now = time.monotonic()
            cooling = [
                f"{uid} ({int(until - now)}s)"
                for uid, until in STATE["autoreact_flood_until"].items()
                if until > now
            ]
            chat_lines = "\n".join(f"  • `{cid}` ➝ {em}" for cid, em in STATE["autoreact_chats"].items()) or "  _(none)_"
            user_lines = "\n".join(f"  • `{uid}` ➝ {em}" for uid, em in STATE["autoreact_users"].items()) or "  _(none)_"
            g_state = f"🟢 ON ({STATE['autoreact_emoji']})" if STATE["autoreact_global"] else "🔴 OFF"
            return await _reply_or_edit(
                event,
                f"😍 **Auto-React Control Panel**\n\n"
                f"• **Global:** {g_state}\n"
                f"• **Sent / Failed:** `{STATE['react_success_count']}` ✅ / `{STATE['react_fail_count']}` ❌\n"
                f"• **Flood Cooldowns:** `{', '.join(cooling) if cooling else 'None'}`\n"
                f"• **Last Error:** `{STATE['last_react_error']}`\n\n"
                f"💬 **Active Chats ({len(STATE['autoreact_chats'])}):**\n{chat_lines}\n\n"
                f"👤 **Active Users ({len(STATE['autoreact_users'])}):**\n{user_lines}\n\n"
                f"ℹ️ **Commands:**\n"
                f"• `.autoreact on 🔥` | `.autoreact off` | `.autoreact global off`\n"
                f"• `.autoreact chat ❤️` | `.autoreact chat off`\n"
                f"• `.autoreact user 😎` _(reply or `@user`)_ | `.autoreact deluser`\n"
                f"• `.autoreact test 🔥` _(reply to test in this chat)_ | `.autoreact reset`",
            )

        sub = parts[0].lower()
        rest = parts[1:]

        if sub == "on":
            emoji = rest[0].strip() if rest else STATE["autoreact_emoji"]
            STATE["autoreact_global"] = True
            STATE["autoreact_emoji"] = emoji
            return await _reply_or_edit(event, f"🟢 Global Auto-React **ON** with {emoji}")

        if sub == "off":
            STATE["autoreact_global"] = False
            STATE["autoreact_chats"].clear()
            STATE["autoreact_users"].clear()
            STATE["autoreact_flood_until"].clear()
            return await _reply_or_edit(event, "🔴 All Auto-React rules **cleared & disabled**.")

        if sub == "global":
            if rest and rest[0].lower() == "off":
                STATE["autoreact_global"] = False
                return await _reply_or_edit(event, "🔴 Global Auto-React **OFF** _(chat/user rules kept)_.")
            emoji = rest[0].strip() if rest else STATE["autoreact_emoji"]
            STATE["autoreact_global"] = True
            STATE["autoreact_emoji"] = emoji
            return await _reply_or_edit(event, f"🟢 Global Auto-React **ON** with {emoji}")

        if sub == "reset":
            STATE["react_success_count"] = 0
            STATE["react_fail_count"] = 0
            STATE["last_react_error"] = "None"
            STATE["autoreact_flood_until"].clear()
            return await _reply_or_edit(event, "♻️ Auto-React counters, error log & cooldowns **reset**!")

        if sub == "delchat":
            removed = STATE["autoreact_chats"].pop(event.chat_id, None)
            return await _reply_or_edit(
                event,
                "🗑️ Chat Auto-React **disabled** here." if removed else "ℹ️ This chat had no Auto-React rule.",
            )

        if sub == "chat":
            if rest and rest[0].lower() == "off":
                STATE["autoreact_chats"].pop(event.chat_id, None)
                return await _reply_or_edit(event, "🔴 Chat Auto-React **OFF** for this chat.")
            if not rest and event.chat_id in STATE["autoreact_chats"]:
                STATE["autoreact_chats"].pop(event.chat_id, None)
                return await _reply_or_edit(event, "🔴 Chat Auto-React **OFF** for this chat.")
            emoji = rest[0].strip() if rest else STATE["autoreact_emoji"]
            STATE["autoreact_chats"][event.chat_id] = emoji
            return await _reply_or_edit(
                event,
                f"✅ Chat Auto-React **ON** with {emoji}\n_(Run `.autoreact test {emoji}` on a message to verify chat permissions)_",
            )

        if sub in ("user", "deluser"):
            replied = await event.get_reply_message()
            explicit_target = bool(rest and (rest[0].startswith("@") or rest[0].isdigit()))
            if explicit_target:
                uid, tname = await _resolve_user_arg(client, event, rest[0])
                opt = rest[1].strip() if len(rest) > 1 else ""
            elif replied and replied.sender_id:
                uid = replied.sender_id
                try:
                    s = await replied.get_sender()
                    tname = getattr(s, "first_name", None) or str(uid)
                except Exception:
                    tname = str(uid)
                opt = rest[0].strip() if rest else ""
            else:
                return await _reply_or_edit(
                    event,
                    "ℹ️ Reply to a user's message with `.autoreact user 🔥` or pass `.autoreact user @username 🔥`.",
                )

            if not uid:
                return await _reply_or_edit(event, "❌ Could not resolve that user.")

            if sub == "deluser" or opt.lower() == "off":
                removed = STATE["autoreact_users"].pop(uid, None)
                return await _reply_or_edit(
                    event,
                    f"🗑️ User Auto-React **OFF** for `{tname}` (`{uid}`)."
                    if removed
                    else f"ℹ️ No Auto-React rule found for `{uid}`.",
                )

            if not opt and uid in STATE["autoreact_users"]:
                STATE["autoreact_users"].pop(uid, None)
                return await _reply_or_edit(event, f"🔴 User Auto-React **OFF** for `{tname}` (`{uid}`).")

            emoji = opt or STATE["autoreact_emoji"]
            STATE["autoreact_users"][uid] = emoji
            return await _reply_or_edit(event, f"✅ User Auto-React **ON** for `{tname}` (`{uid}`) with {emoji}")

        if sub == "test":
            replied = await event.get_reply_message()
            target_msg = replied or event
            emoji = rest[0].strip() if rest else STATE["autoreact_emoji"]
            ok, status = await _send_reaction_safe(client, account_id, target_msg, emoji, force_test=True)
            if ok:
                return await _reply_or_edit(event, f"✅ **Reaction Test Passed!** Sent {emoji} (`{status}`)")
            return await _reply_or_edit(event, f"❌ **Reaction Test Failed:** `{status}`")

        await _reply_or_edit(event, "⚠️ Invalid option. Send `.autoreact` to open the control panel.")

    # --- PURGER (.purge, .del, .purgeid, .purgeids) ---
    @client.on(events.NewMessage(pattern=rf"^{p}purge(?:\s+(all|\d+))?$"))
    async def purge_cmd(event):
        if not _claim_cmd(event):
            return
        arg = (event.pattern_match.group(1) or "").lower()
        chat_id = event.chat_id
        deleted_total = 0

        if arg == "all":
            status_msg = await _reply_or_edit(event, "🧹 Purging all of your messages in this chat...")
            batch = []
            async for msg in client.iter_messages(chat_id, from_user="me"):
                if msg.id == status_msg.id:
                    continue
                batch.append(msg.id)
                if len(batch) >= 100:
                    await _fire_and_ignore_flood(client.delete_messages(chat_id, batch))
                    deleted_total += len(batch)
                    batch.clear()
            if batch:
                await _fire_and_ignore_flood(client.delete_messages(chat_id, batch))
                deleted_total += len(batch)
            done = await status_msg.edit(f"🧹 Purged **`{deleted_total}`** messages ✅")
            await asyncio.sleep(3)
            return await _try_delete(done)

        if arg.isdigit():
            count = int(arg)
            if count <= 0:
                return await _reply_or_edit(event, "⚠️ Provide a number greater than `0`.")
            fetch_limit = count + 1 if event.out else count
            msg_ids = [
                msg.id
                async for msg in client.iter_messages(chat_id, from_user="me", limit=fetch_limit)
            ]
            for i in range(0, len(msg_ids), 100):
                chunk = msg_ids[i : i + 100]
                await _fire_and_ignore_flood(client.delete_messages(chat_id, chunk))
                deleted_total += len(chunk)
            report = f"🧹 Purged **`{max(deleted_total - 1, 0) if event.out else deleted_total}`** messages ✅"
            _mark_pre_styled(report)
            done = await client.send_message(chat_id, report)
            await asyncio.sleep(3)
            return await _try_delete(done)

        replied = await event.get_reply_message()
        if not replied:
            return await _reply_or_edit(
                event,
                "ℹ️ **Usage:** `.purge <number>`, `.purge all`, or reply to a message with `.purge`.",
            )

        msg_ids = [msg.id async for msg in client.iter_messages(chat_id, from_user="me", min_id=replied.id - 1)]
        for i in range(0, len(msg_ids), 100):
            chunk = msg_ids[i : i + 100]
            await _fire_and_ignore_flood(client.delete_messages(chat_id, chunk))
            deleted_total += len(chunk)
        report = f"🧹 Purged **`{deleted_total}`** messages ✅"
        _mark_pre_styled(report)
        done = await client.send_message(chat_id, report)
        await asyncio.sleep(3)
        await _try_delete(done)

    @client.on(events.NewMessage(pattern=rf"^{p}del$"))
    async def del_single_cmd(event):
        if not _claim_cmd(event):
            return
        replied = await event.get_reply_message()
        ids = ([event.id] if event.out else []) + ([replied.id] if replied else [])
        if ids:
            await _fire_and_ignore_flood(client.delete_messages(event.chat_id, ids))

    @client.on(events.NewMessage(pattern=rf"^{p}purgeid(?:\s+(all|\d+))?$"))
    async def purge_all_ids_cmd(event):
        if not _claim_cmd(event):
            return
        if not _has_multi_access(event):
            return await _reply_or_edit(event, "🚫 Only the **Master ID** or **Sudo users** can run `.purgeid`.")

        arg = (event.pattern_match.group(1) or "").lower()
        replied = await event.get_reply_message()
        if not arg and not replied:
            return await _reply_or_edit(
                event,
                "ℹ️ **Usage:** `.purgeid <number>`, `.purgeid all`, or reply to a message with `.purgeid`.",
            )
        if arg.isdigit() and int(arg) <= 0:
            return await _reply_or_edit(event, "⚠️ Provide a number greater than `0`.")

        chat_id = event.chat_id
        cmd_msg_id = event.id
        status_msg = await _reply_or_edit(event, f"🧹 Purging messages across **`{len(ACTIVE_CLIENTS)}`** ID(s)...")

        async def _purge_for_account(uid: int, info: dict) -> int:
            c: TelegramClient = info["client"]
            if not c.is_connected():
                return 0
            deleted = 0
            try:
                if arg == "all":
                    batch = []
                    async for msg in c.iter_messages(chat_id, from_user="me"):
                        if msg.id == status_msg.id:
                            continue
                        batch.append(msg.id)
                        if len(batch) >= 100:
                            await _fire_and_ignore_flood(c.delete_messages(chat_id, batch, revoke=True))
                            deleted += len(batch)
                            batch.clear()
                    if batch:
                        await _fire_and_ignore_flood(c.delete_messages(chat_id, batch, revoke=True))
                        deleted += len(batch)
                elif arg.isdigit():
                    limit_n = int(arg)
                    fetch_limit = limit_n + 2
                    msg_ids = [
                        msg.id
                        async for msg in c.iter_messages(chat_id, from_user="me", limit=fetch_limit)
                        if msg.id not in (cmd_msg_id, status_msg.id)
                    ][:limit_n]
                    for i in range(0, len(msg_ids), 100):
                        chunk = msg_ids[i : i + 100]
                        await _fire_and_ignore_flood(c.delete_messages(chat_id, chunk, revoke=True))
                        deleted += len(chunk)
                elif replied:
                    msg_ids = [
                        msg.id
                        async for msg in c.iter_messages(chat_id, from_user="me", min_id=replied.id - 1)
                        if msg.id not in (cmd_msg_id, status_msg.id)
                    ]
                    for i in range(0, len(msg_ids), 100):
                        chunk = msg_ids[i : i + 100]
                        await _fire_and_ignore_flood(c.delete_messages(chat_id, chunk, revoke=True))
                        deleted += len(chunk)
            except Exception:
                pass
            return deleted

        counts = await asyncio.gather(
            *(_purge_for_account(uid, info) for uid, info in list(ACTIVE_CLIENTS.items()))
        )
        total_deleted = sum(counts)
        summary = f"🧹 Purged **`{total_deleted}`** messages across **`{len(ACTIVE_CLIENTS)}`** ID(s) ✅"

        try:
            await status_msg.edit(summary)
            await asyncio.sleep(3)
            await _try_delete(status_msg)
        except Exception:
            _mark_pre_styled(summary)
            done = await client.send_message(chat_id, summary)
            await asyncio.sleep(3)
            await _try_delete(done)

    # --- MASTER-ONLY TARGETED SUB-ID PURGER (.purgeids <@users/all> <no/all>) ---
    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}purgeids(?:\s+(.+))?$"))
    async def purge_specific_sub_ids_cmd(event):
        if not _is_master_client():
            return await event.edit("🚫 Only the **Master ID** can use `.purgeids`.")

        raw = (event.pattern_match.group(1) or "").strip()
        tokens = [t for t in re.split(r"[\s,]+", raw) if t]
        if len(tokens) < 2:
            return await event.edit(
                "🧹 **Targeted Sub-ID Purger**\n\n"
                "• `.purgeids @a @b @c 7` — Deletes `7` msgs each from `@a`, `@b`, `@c`\n"
                "• `.purgeids @a @b all` — Deletes all msgs from `@a` and `@b`\n"
                "• `.purgeids all 7` — Deletes `7` msgs each from all linked sub-IDs"
            )

        count_arg = tokens[-1].lower()
        target_tokens = tokens[:-1]

        if count_arg != "all" and (not count_arg.isdigit() or int(count_arg) <= 0):
            return await event.edit(
                "⚠️ Last argument must be `all` or a positive number (e.g., `.purgeids @a @b 7`)."
            )

        target_uids: list[int] = []
        not_found: list[str] = []
        refreshed_usernames = False

        def _find_by_username(clean_uname: str) -> int | None:
            for a_uid, a_info in ACTIVE_CLIENTS.items():
                if (a_info.get("username") or "").lower() == clean_uname:
                    return a_uid
            return None

        for tok in target_tokens:
            low = tok.lower()
            if low == "all":
                for sub_uid in ACTIVE_CLIENTS:
                    if sub_uid != OWNER_ID and sub_uid not in target_uids:
                        target_uids.append(sub_uid)
                continue

            clean = tok.lstrip("@").strip().lower()
            if not clean:
                continue

            matched_uid: int | None = None
            if clean.isdigit():
                cand = int(clean)
                if cand in ACTIVE_CLIENTS:
                    matched_uid = cand
            else:
                matched_uid = _find_by_username(clean)
                if matched_uid is None and not refreshed_usernames:
                    refreshed_usernames = True
                    for a_info in list(ACTIVE_CLIENTS.values()):
                        try:
                            a_me = await a_info["client"].get_me()
                            a_info["username"] = (a_me.username or "").lower()
                        except Exception:
                            pass
                    matched_uid = _find_by_username(clean)

                if matched_uid is None:
                    try:
                        ent = await client.get_entity(tok)
                        if isinstance(ent, types.User) and ent.id in ACTIVE_CLIENTS:
                            matched_uid = ent.id
                    except Exception:
                        pass

            if matched_uid is not None:
                if matched_uid not in target_uids:
                    target_uids.append(matched_uid)
            else:
                not_found.append(tok)

        if not target_uids:
            msg = "⚠️ No matching logged-in sub-IDs found."
            if not_found:
                msg += f"\n❌ Unmatched: `{', '.join(not_found)}`"
            return await event.edit(msg)

        chat_id = event.chat_id
        cmd_msg_id = event.id
        status_msg = await event.edit(
            f"🧹 Purging **`{count_arg}`** message(s) each from **`{len(target_uids)}`** ID(s)..."
        )

        async def _purge_for_sub_id(uid: int, info: dict) -> tuple[str, int, str]:
            c: TelegramClient = info["client"]
            uname = info.get("username")
            label = f"@{uname}" if uname else f"{info['name']} (`{uid}`)"
            if not c.is_connected():
                return label, 0, "OFFLINE"

            peer = account_id if (event.is_private and event.chat_id == uid) else chat_id
            skip_ids = {cmd_msg_id, status_msg.id} if uid == account_id else set()
            deleted = 0

            try:
                if count_arg == "all":
                    batch: list[int] = []
                    async for msg in c.iter_messages(peer, from_user="me"):
                        if msg.id in skip_ids:
                            continue
                        batch.append(msg.id)
                        if len(batch) >= 100:
                            try:
                                await c.delete_messages(peer, batch, revoke=True)
                                deleted += len(batch)
                            except FloodWaitError as fw:
                                return label, deleted, f"FLOODWAIT_{fw.seconds}s"
                            except Exception as exc:
                                return label, deleted, type(exc).__name__
                            batch.clear()
                    if batch:
                        try:
                            await c.delete_messages(peer, batch, revoke=True)
                            deleted += len(batch)
                        except FloodWaitError as fw:
                            return label, deleted, f"FLOODWAIT_{fw.seconds}s"
                        except Exception as exc:
                            return label, deleted, type(exc).__name__
                else:
                    limit_n = int(count_arg)
                    fetch_limit = limit_n + len(skip_ids)
                    msg_ids: list[int] = []
                    async for msg in c.iter_messages(peer, from_user="me", limit=fetch_limit):
                        if msg.id in skip_ids:
                            continue
                        msg_ids.append(msg.id)
                        if len(msg_ids) >= limit_n:
                            break
                    for i in range(0, len(msg_ids), 100):
                        chunk = msg_ids[i : i + 100]
                        try:
                            await c.delete_messages(peer, chunk, revoke=True)
                            deleted += len(chunk)
                        except FloodWaitError as fw:
                            return label, deleted, f"FLOODWAIT_{fw.seconds}s"
                        except Exception as exc:
                            return label, deleted, type(exc).__name__
                return label, deleted, "OK"
            except Exception as exc:
                return label, deleted, type(exc).__name__

        results = await asyncio.gather(
            *(_purge_for_sub_id(uid, ACTIVE_CLIENTS[uid]) for uid in target_uids if uid in ACTIVE_CLIENTS)
        )

        total_deleted = sum(cnt for _, cnt, _ in results)
        has_issues = bool(not_found) or any(status != "OK" for _, _, status in results)

        lines = [f"🧹 **Sub-ID Purge Complete** (`{total_deleted}` total deleted)\n"]
        for label, cnt, status in results:
            if status == "OK":
                lines.append(f"✅ {label} — deleted `{cnt}` msg(s)")
            else:
                lines.append(f"⚠️ {label} — deleted `{cnt}`, stopped (`{status}`)")
        if not_found:
            lines.append(f"\n❌ **Not logged in / unmatched:** `{', '.join(not_found)}`")

        summary = "\n".join(lines)
        try:
            await status_msg.edit(summary)
            if not has_issues:
                await asyncio.sleep(4)
                await _try_delete(status_msg)
        except Exception:
            _mark_pre_styled(summary)
            done = await client.send_message(chat_id, summary)
            if not has_issues:
                await asyncio.sleep(4)
                await _try_delete(done)

    # --- AFK MODE (STRICTLY OUTGOING) ---
    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}afk(?:\s+(.*))?$"))
    async def afk_cmd(event):
        reason = (event.pattern_match.group(1) or "").strip()
        STATE["afk_enabled"] = True
        STATE["afk_reason"] = reason
        STATE["afk_since"] = time.time()
        STATE["afk_notified"].clear()
        msg = f"💤 **Going AFK**\n📝 **Reason:** `{reason}`" if reason else "💤 **Going AFK.**"
        await event.edit(msg)

    @client.on(events.NewMessage(incoming=True))
    async def afk_listener(event):
        if not STATE["afk_enabled"] or not (event.is_private or event.mentioned):
            return
        sender = await event.get_sender()
        if not sender or getattr(sender, "bot", False) or sender.id in STATE["afk_notified"]:
            return
        STATE["afk_notified"].add(sender.id)
        duration = _format_uptime(time.time() - STATE["afk_since"])
        reason_line = f"\n📝 **Reason:** {STATE['afk_reason']}" if STATE["afk_reason"] else ""
        reply_text = f"💤 I'm currently **AFK** _(for `{duration}`)_.{reason_line}"
        _mark_pre_styled(reply_text)
        asyncio.create_task(_fire_and_ignore_flood(event.reply(reply_text)))

    # --- UTILITIES ---
    @client.on(events.NewMessage(pattern=rf"^{p}alive$"))
    async def alive_cmd(event):
        if not _claim_cmd(event):
            return
        me = await client.get_me()
        uptime = _format_uptime(time.time() - STATE["start_time"])
        await _reply_or_edit(
            event,
            f"✨ **{BOT_NAME}** ✨\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"👑 **Developer:** {DEVELOPER}\n"
            f"👤 **Active ID:** `{me.first_name}` (`{me.id}`)\n"
            f"🔗 **Connected IDs:** `{len(ACTIVE_CLIENTS)}` | 🛡️ **Sudo:** `{len(STATE['sudo_users'])}`\n"
            f"⏱️ **Uptime:** `{uptime}` | 🔄 **Reconnects:** `{STATE['reconnect_count']}`\n"
            f"🎨 **Font:** `{'ON' if STATE['font_enabled'] else 'OFF'}` (`{STATE['font_style']}` | AR:`{STATE['font_on_autoreply']}` Spam:`{STATE['font_on_spam']}`)\n"
            f"💬 **AR Targets:** `{len(STATE['ar_users'])}` | 📝 **Saved:** `{len(STATE['ar_messages'])}`\n"
            f"😍 **Auto-React:** `{'ON' if STATE['autoreact_global'] else 'OFF'}` (`{STATE['react_success_count']}` ✅ / `{STATE['react_fail_count']}` ❌)\n"
            f"━━━━━━━━━━━━━━━━━━",
        )

    @client.on(events.NewMessage(pattern=rf"^{p}ping$"))
    async def ping_cmd(event):
        if not _claim_cmd(event):
            return
        t0 = time.perf_counter()
        msg = await _reply_or_edit(event, "⚡ Pinging...")
        ms = (time.perf_counter() - t0) * 1000
        await msg.edit(f"🏓 **Pong!** `{ms:.2f} ms` | 👑 {DEVELOPER}")

    @client.on(events.NewMessage(pattern=rf"^{p}id$"))
    async def id_cmd(event):
        if not _claim_cmd(event):
            return
        replied = await event.get_reply_message()
        lines = [
            "🆔 **Telegram IDs**\n",
            f"• **Chat ID:** `{event.chat_id}`",
            f"• **Sender ID:** `{event.sender_id}`",
        ]
        if replied:
            lines.append(f"• **Replied User ID:** `{replied.sender_id}`")
            lines.append(f"• **Replied Msg ID:** `{replied.id}`")
        await _reply_or_edit(event, "\n".join(lines))

    @client.on(events.NewMessage(pattern=rf"^{p}info$"))
    async def info_cmd(event):
        if not _claim_cmd(event):
            return
        replied = await event.get_reply_message()
        if replied:
            user = await replied.get_sender()
        else:
            user = await client.get_me() if event.out else await event.get_sender()
        uname = f"@{user.username}" if getattr(user, "username", None) else "None"
        await _reply_or_edit(
            event,
            f"👤 **User Info**\n\n"
            f"• **Name:** `{user.first_name or ''} {user.last_name or ''}`\n"
            f"• **Username:** {uname}\n"
            f"• **User ID:** `{user.id}`\n"
            f"• **Bot:** `{getattr(user, 'bot', False)}`",
        )

    @client.on(events.NewMessage(outgoing=True, pattern=rf"^{p}save$"))
    async def save_cmd(event):
        replied = await event.get_reply_message()
        if not replied:
            return await event.edit("ℹ️ Reply to a message or media to save it to **Saved Messages**.")
        await event.delete()
        if replied.media:
            path = await client.download_media(replied)
            await client.send_file("me", path, caption=replied.text or "")
        else:
            await client.send_message("me", replied.text or "")

    @client.on(events.NewMessage(pattern=rf"^{p}type\s+(.+)$"))
    async def type_cmd(event):
        if not _claim_cmd(event):
            return
        text = event.pattern_match.group(1)
        target_msg = event if event.out else await _reply_or_edit(event, "▌")
        typed = ""
        for ch in text:
            typed += ch
            await _fire_and_ignore_flood(target_msg.edit(typed + "▌"))
            await asyncio.sleep(0.08)
        await _fire_and_ignore_flood(target_msg.edit(typed))

    @client.on(events.NewMessage(pattern=rf"^{p}calc\s+(.+)$"))
    async def calc_cmd(event):
        if not _claim_cmd(event):
            return
        expr = event.pattern_match.group(1).strip()
        try:
            await _reply_or_edit(event, f"🧮 `{expr}` = **`{_safe_eval_math(expr)}`**")
        except Exception:
            await _reply_or_edit(event, "⚠️ Invalid expression. Example: `.calc (25 * 4) + 10`")

    @client.on(events.NewMessage(pattern=rf"^{p}help$"))
    async def help_cmd(event):
        if not _claim_cmd(event):
            return
        await _reply_or_edit(
            event,
            f"✨ **{BOT_NAME} — Command Guide** ✨\n"
            f"👑 **Developer:** {DEVELOPER}\n\n"
            f"🔐 **Master-Only Controls**\n"
            f"• `.nc <base name>` — Rename sub-IDs (`¹`, `²`, `³`...) w/ FloodWait retry\n"
            f"• `.ncrevert` — Restore original sub-ID names\n"
            f"• `.addsudo` / `.rmsudo` / `.sudolist` / `.clearsudo`\n"
            f"• `.purgeids <@users/all> <no/all>` — Purge per sub-ID\n\n"
            f"🚀 **Multi-ID Control (Master & Sudo)**\n"
            f"• `.ready` — Every logged-in ID replies live\n"
            f"• `.accounts` — List all IDs & roles\n"
            f"• `.inviteids` | `.alljoin <link/@group>` | `.invite <@user/id>`\n"
            f"• `.purgeid <no/all>` — Purge across all IDs\n"
            f"• `.allspam` / `.allsspam` / `.allar` / `.allstop`\n\n"
            f"🎨 **Fonts (Text, Auto-Reply & Spam)**\n"
            f"• `.font on/off/list/custom/<style>`\n"
            f"• `.setfont upper/lower <26_chars>` | `.fontar` | `.fontspam`\n\n"
            f"💥 **Spam & Auto-Reply**\n"
            f"• `.sspam` | `.rsspam` | `.spamworkers <1-15>`\n"
            f"• `.spam` | `.dspam` | `.rspam` | `.stopspam`\n"
            f"• `.ar` (reply) | `.ar add` | `.ar del` | `.ar list` | `.ar stop`\n\n"
            f"😍 **Auto-React (Upgraded)**\n"
            f"• `.autoreact` (status) | `on/off/global off`\n"
            f"• `.autoreact chat [emoji/off]` | `delchat`\n"
            f"• `.autoreact user [emoji/off]` | `deluser` | `test [emoji]` | `reset`\n\n"
            f"🧰 **Purge & Utilities**\n"
            f"• `.purge <no/all>` | `.del` | `.afk [reason]`\n"
            f"• `.alive` | `.ping` | `.id` | `.info` | `.save` | `.type` | `.calc`",
        )


# ==========================================================
# 7. SELF-HEALING MULTI-ACCOUNT MANAGER & RENDER SERVER
# ==========================================================
login_locks: dict[int, asyncio.Lock] = {}
reconnect_lock = asyncio.Lock()


def _collect_env_sessions() -> list[tuple[str, str]]:
    ordered_keys = ["STRING_SESSION"] + [f"STRING_SESSION_{i}" for i in range(1, 11)]
    for k in sorted(os.environ.keys()):
        if k.startswith("STRING_SESSION") and k not in ordered_keys:
            ordered_keys.append(k)

    collected: list[tuple[str, str]] = []
    seen_sessions: set[str] = set()

    for key in ordered_keys:
        raw_val = os.environ.get(key, "").strip()
        if not raw_val:
            continue
        for item in re.split(r"[\s,]+", raw_val):
            sess = item.strip()
            if sess and sess not in seen_sessions:
                seen_sessions.add(sess)
                collected.append((key, sess))

    return collected


def _next_available_env_slot() -> str:
    used_keys = {info.get("env_key", "") for info in ACTIVE_CLIENTS.values()}
    if not os.environ.get("STRING_SESSION", "").strip() and "STRING_SESSION" not in used_keys:
        return "STRING_SESSION"
    for i in range(1, 50):
        candidate = f"STRING_SESSION_{i}"
        if not os.environ.get(candidate, "").strip() and candidate not in used_keys:
            return candidate
    return "STRING_SESSION_NEXT"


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


async def _remove_account(uid: int) -> None:
    entry = ACTIVE_CLIENTS.pop(uid, None)
    if not entry:
        return
    task = entry.get("task")
    c = entry.get("client")
    if task and not task.done():
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass
    if c:
        try:
            await asyncio.wait_for(c.disconnect(), timeout=5)
        except Exception:
            pass


async def register_logged_in_client(
    client: TelegramClient,
    session_str: str,
    env_key: str = "Runtime Login",
    orig_first_name: str | None = None,
    orig_last_name: str | None = None,
) -> types.User:
    client.flood_sleep_threshold = 0
    me = await client.get_me()
    uid = me.id
    await _remove_account(uid)

    register_userbot_handlers(client, uid)
    try:
        await asyncio.wait_for(client(functions.updates.GetStateRequest()), timeout=10)
    except Exception:
        pass

    task = asyncio.create_task(client.run_until_disconnected())
    ACTIVE_CLIENTS[uid] = {
        "client": client,
        "session": session_str,
        "task": task,
        "name": me.first_name or str(uid),
        "username": (me.username or "").lower(),
        "orig_first_name": orig_first_name if orig_first_name is not None else (me.first_name or str(uid)),
        "orig_last_name": orig_last_name if orig_last_name is not None else (me.last_name or ""),
        "env_key": env_key,
        "last_heartbeat": time.time(),
    }
    log.info(
        "Registered userbot account: %s (%s) via %s | Total active=%s",
        me.first_name,
        uid,
        env_key,
        len(ACTIVE_CLIENTS),
    )
    return me


async def rebuild_account_session(bot: TelegramClient, uid: int, reason: str) -> bool:
    entry = ACTIVE_CLIENTS.get(uid)
    if not entry or not entry.get("session"):
        return False

    session_str = entry["session"]
    env_key = entry.get("env_key", "Runtime Login")
    orig_first = entry.get("orig_first_name")
    orig_last = entry.get("orig_last_name")
    async with reconnect_lock:
        log.warning("Reconnecting account %s (%s)...", uid, reason)
        await _remove_account(uid)
        fresh = _build_user_client(session_str)
        try:
            await asyncio.wait_for(fresh.connect(), timeout=20)
            if not await fresh.is_user_authorized():
                await fresh.disconnect()
                await bot.send_message(
                    OWNER_ID,
                    f"⚠️ Account `{uid}` (`{env_key}`) session expired. Run `/login` to re-add it.",
                )
                return False
            STATE["reconnect_count"] += 1
            await register_logged_in_client(
                fresh,
                session_str,
                env_key=env_key,
                orig_first_name=orig_first,
                orig_last_name=orig_last,
            )
            return True
        except (AuthKeyUnregisteredError, UserDeactivatedBanError):
            await bot.send_message(OWNER_ID, f"🚫 Account `{uid}` (`{env_key}`) session was revoked.")
            return False
        except Exception as exc:
            log.error("Reconnect failed for %s: %s", uid, exc)
            try:
                await fresh.disconnect()
            except Exception:
                pass
            return False


async def multi_account_watchdog(bot: TelegramClient) -> None:
    fail_counts: dict[int, int] = {}
    while True:
        await asyncio.sleep(45)
        for uid, info in list(ACTIVE_CLIENTS.items()):
            c: TelegramClient = info["client"]
            task: asyncio.Task = info["task"]
            needs_rebuild = False
            reason = ""

            if not c.is_connected():
                needs_rebuild = True
                reason = "disconnected"
            elif task is None or task.done():
                needs_rebuild = True
                reason = "update loop exited"
            else:
                try:
                    await asyncio.wait_for(c(functions.updates.GetStateRequest()), timeout=15)
                    info["last_heartbeat"] = time.time()
                    fail_counts[uid] = 0
                except (AuthKeyUnregisteredError, UserDeactivatedBanError):
                    await rebuild_account_session(bot, uid, "session invalidated")
                    fail_counts.pop(uid, None)
                    continue
                except Exception as exc:
                    fail_counts[uid] = fail_counts.get(uid, 0) + 1
                    if fail_counts[uid] >= 2:
                        needs_rebuild = True
                        reason = f"heartbeat failed ({type(exc).__name__})"

            if needs_rebuild:
                fail_counts[uid] = 0
                ok = await rebuild_account_session(bot, uid, reason)
                if ok:
                    try:
                        await bot.send_message(
                            OWNER_ID,
                            f"🩺 **Auto-Healed:** Account `{uid}` reconnected (`{reason}`).",
                        )
                    except Exception:
                        pass


async def self_ping_loop() -> None:
    if not RENDER_EXTERNAL_URL:
        return
    target = f"{RENDER_EXTERNAL_URL}/health"
    async with ClientSession() as session:
        while True:
            await asyncio.sleep(600)
            try:
                async with session.get(target, timeout=15):
                    pass
            except Exception:
                pass


async def start_health_server() -> web.AppRunner:
    async def health_handler(_):
        return web.Response(
            text=(
                f"✨ {BOT_NAME} | Dev: {DEVELOPER} | Active IDs: {len(ACTIVE_CLIENTS)} "
                f"| Sudo: {len(STATE['sudo_users'])} | Reconnects: {STATE['reconnect_count']}"
            )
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

    env_sessions = _collect_env_sessions()
    loaded_summary = []
    for env_key, raw_sess in env_sessions:
        try:
            existing = _build_user_client(raw_sess)
            await existing.connect()
            if await existing.is_user_authorized():
                me = await register_logged_in_client(existing, raw_sess, env_key=env_key)
                loaded_summary.append(f"✅ `{me.first_name}` (`{me.id}`) ← `{env_key}`")
            else:
                await existing.disconnect()
                log.warning("%s is expired or unauthorized.", env_key)
        except Exception as exc:
            log.warning("Failed loading %s: %s", env_key, exc)

    if loaded_summary:
        try:
            await bot.send_message(
                OWNER_ID,
                f"🚀 **{BOT_NAME}** auto-started **`{len(loaded_summary)}`** ID(s)!\n\n"
                + "\n".join(loaded_summary),
            )
        except Exception:
            pass

    asyncio.create_task(multi_account_watchdog(bot))
    asyncio.create_task(self_ping_loop())

    def can_login(sender_id: int) -> bool:
        return sender_id == OWNER_ID or ALLOW_MULTI_LOGIN

    def is_owner(sender_id: int) -> bool:
        return sender_id == OWNER_ID

    @bot.on(events.NewMessage(pattern=r"^/start$"))
    async def start_handler(event):
        if not can_login(event.sender_id):
            return await event.reply("🚫 Unauthorized. This assistant bot is private.")
        await event.reply(
            f"✨ **{BOT_NAME} — Assistant Panel** ✨\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"👑 **Developer:** {DEVELOPER}\n"
            f"🔗 **Active IDs:** `{len(ACTIVE_CLIENTS)}` | 🛡️ **Sudo:** `{len(STATE['sudo_users'])}`\n\n"
            f"• `/login` — Interactive login (supports multiple IDs)\n"
            f"• `/accounts` — View connected IDs & env slots _(Owner)_\n"
            f"• `/addsudo <id/@user>` — Grant sudo _(Owner only)_\n"
            f"• `/rmsudo <id/@user>` — Remove sudo _(Owner only)_\n"
            f"• `/sudolist` — View sudo list _(Owner only)_\n"
            f"• `/reconnect` — Force-refresh all sockets _(Owner)_\n"
            f"• `/logout <user_id>` — Log out a specific ID _(Owner)_\n"
            f"━━━━━━━━━━━━━━━━━━"
        )

    @bot.on(events.NewMessage(pattern=r"^/addsudo(?:\s+(.+))?$"))
    async def bot_addsudo_handler(event):
        if not is_owner(event.sender_id):
            return await event.reply("🚫 Only the **Master ID** can add sudo users.")
        arg = (event.pattern_match.group(1) or "").strip()
        if not arg:
            return await event.reply("ℹ️ **Usage:** `/addsudo <user_id>` or `/addsudo @username`.")
        if arg.isdigit() and int(arg) > 0:
            uid = int(arg)
        else:
            try:
                ent = await bot.get_entity(arg)
                uid = ent.id if isinstance(ent, types.User) else 0
            except Exception:
                return await event.reply(f"❌ Could not find user `{arg}`.")
        if not uid:
            return await event.reply("⚠️ Invalid user.")
        if uid == OWNER_ID:
            return await event.reply("👑 Master ID already has full control.")
        STATE["sudo_users"].add(uid)
        await event.reply(
            f"✅ Granted **sudo** to `{uid}`.\n📌 Render `SUDO_USERS`: `{_sudo_env_string()}`"
        )

    @bot.on(events.NewMessage(pattern=r"^/rmsudo(?:\s+(.+))?$"))
    async def bot_rmsudo_handler(event):
        if not is_owner(event.sender_id):
            return await event.reply("🚫 Only the **Master ID** can remove sudo users.")
        arg = (event.pattern_match.group(1) or "").strip()
        if not arg:
            return await event.reply("ℹ️ **Usage:** `/rmsudo <user_id>` or `/rmsudo @username`.")
        if arg.isdigit() and int(arg) > 0:
            uid = int(arg)
        else:
            try:
                ent = await bot.get_entity(arg)
                uid = ent.id if isinstance(ent, types.User) else 0
            except Exception:
                return await event.reply(f"❌ Could not find user `{arg}`.")
        if uid == OWNER_ID:
            return await event.reply("👑 Cannot remove the Master ID.")
        if uid not in STATE["sudo_users"]:
            return await event.reply(f"⚠️ `{uid}` is not in the sudo list.")
        STATE["sudo_users"].discard(uid)
        await event.reply(
            f"🗑️ Removed **sudo** from `{uid}`.\n📌 Updated `SUDO_USERS`: `{_sudo_env_string()}`"
        )

    @bot.on(events.NewMessage(pattern=r"^/sudolist$"))
    async def bot_sudolist_handler(event):
        if not is_owner(event.sender_id):
            return await event.reply("🚫 Only the **Master ID** can view sudo users.")
        if not STATE["sudo_users"]:
            return await event.reply("🛡️ No sudo users configured yet.")
        lines = [f"🛡️ **Sudo Users ({len(STATE['sudo_users'])})**\n"]
        for i, uid in enumerate(sorted(STATE["sudo_users"]), 1):
            label = f"🔗 {ACTIVE_CLIENTS[uid]['name']}" if uid in ACTIVE_CLIENTS else "👤 External User"
            lines.append(f"`{i}.` `{uid}` — {label}")
        lines.append(f"\n📌 Render `SUDO_USERS`: `{_sudo_env_string()}`")
        await event.reply("\n".join(lines))

    @bot.on(events.NewMessage(pattern=r"^/accounts$"))
    async def bot_accounts_handler(event):
        if not is_owner(event.sender_id):
            return await event.reply("🚫 Only the **Master Owner** can inspect all connected IDs.")
        if not ACTIVE_CLIENTS:
            return await event.reply("⚠️ No accounts logged in yet. Send `/login`.")
        lines = [f"👥 **Connected Accounts ({len(ACTIVE_CLIENTS)})**\n"]
        for uid, info in sorted(ACTIVE_CLIENTS.items(), key=_env_sort_key):
            role = "👑 Master" if uid == OWNER_ID else ("🛡️ Sudo" if _is_sudo_uid(uid) else "🔗 Linked")
            uname = f"@{info['username']}" if info.get("username") else "no username"
            lines.append(f"• `{info['name']}` ({uname} | `{uid}`) — {role}, `{info.get('env_key', 'Runtime')}`")
        await event.reply("\n".join(lines))

    @bot.on(events.NewMessage(pattern=r"^/reconnect$"))
    async def bot_reconnect_handler(event):
        if not is_owner(event.sender_id):
            return
        if not ACTIVE_CLIENTS:
            return await event.reply("⚠️ No accounts in memory. Send `/login` first.")
        msg = await event.reply(f"🔄 Rebuilding **`{len(ACTIVE_CLIENTS)}`** connection(s)...")
        ok_count = 0
        for uid in list(ACTIVE_CLIENTS.keys()):
            if await rebuild_account_session(bot, uid, "manual /reconnect"):
                ok_count += 1
        await msg.edit(f"✅ Reconnected **`{ok_count}/{len(ACTIVE_CLIENTS)}`** account(s).")

    @bot.on(events.NewMessage(pattern=r"^/logout(?:\s+(\d+))?$"))
    async def bot_logout_handler(event):
        if not is_owner(event.sender_id):
            return
        arg = event.pattern_match.group(1)
        if not arg:
            return await event.reply("ℹ️ **Usage:** `/logout <user_id>` (see `/accounts` for IDs).")
        uid = int(arg)
        entry = ACTIVE_CLIENTS.get(uid)
        if not entry:
            return await event.reply(f"⚠️ Account `{uid}` is not logged in.")
        try:
            await entry["client"].log_out()
        except Exception:
            pass
        await _remove_account(uid)
        await event.reply(f"👋 Logged out and removed `{uid}`.")

    @bot.on(events.NewMessage(pattern=r"^/login$"))
    async def login_handler(event):
        if not can_login(event.sender_id):
            return await event.reply("🚫 Unauthorized.")
        lock = login_locks.setdefault(event.sender_id, asyncio.Lock())
        if lock.locked():
            return await event.reply("⏳ You already have a login in progress.")

        async with lock:
            temp_client = _build_user_client()
            await temp_client.connect()

            try:
                async with bot.conversation(event.chat_id, timeout=180) as conv:
                    await conv.send_message(
                        "📱 Send the **phone number** with country code (e.g., `+919876543210`).\n"
                        "Send `/cancel` anytime to abort."
                    )
                    phone = (await conv.get_response()).raw_text.strip()
                    if phone.lower() == "/cancel":
                        await temp_client.disconnect()
                        return await conv.send_message("❌ Login cancelled.")

                    try:
                        sent_code = await temp_client.send_code_request(phone)
                    except PhoneNumberInvalidError:
                        await temp_client.disconnect()
                        return await conv.send_message("⚠️ Invalid phone number. Run `/login` again.")

                    await conv.send_message("🔐 Enter the **OTP code** with spaces between digits (e.g., `1 2 3 4 5`):")
                    raw_code = (await conv.get_response()).raw_text.strip()
                    if raw_code.lower() == "/cancel":
                        await temp_client.disconnect()
                        return await conv.send_message("❌ Login cancelled.")

                    code = raw_code.replace(" ", "").replace("-", "")
                    try:
                        await temp_client.sign_in(phone=phone, code=code, phone_code_hash=sent_code.phone_code_hash)
                    except SessionPasswordNeededError:
                        await conv.send_message("🔑 Two-Step Verification enabled. Send your **2FA password**:")
                        pwd = (await conv.get_response()).raw_text.strip()
                        if pwd.lower() == "/cancel":
                            await temp_client.disconnect()
                            return await conv.send_message("❌ Login cancelled.")
                        await temp_client.sign_in(password=pwd)
                    except (PhoneCodeInvalidError, PhoneCodeExpiredError):
                        await temp_client.disconnect()
                        return await conv.send_message("❌ Invalid or expired OTP. Run `/login` again.")

                    session_str = temp_client.session.save()
                    suggested_env = _next_available_env_slot()
                    me = await register_logged_in_client(temp_client, session_str, env_key=suggested_env)
                    await conv.send_message(
                        f"🎉 **Login Successful!**\n\n"
                        f"👤 **Account:** `{me.first_name}` (`{me.id}`)\n"
                        f"🔗 **Total Connected IDs:** `{len(ACTIVE_CLIENTS)}`\n"
                        f"⚡ Send `.ready` in any chat to see every ID reply live!"
                    )
                    await bot.send_message(
                        OWNER_ID,
                        f"📌 Save this in Render **Environment Variables** as **`{suggested_env}`** "
                        f"so `{me.first_name}` never needs to re-login:",
                    )
                    await bot.send_message(OWNER_ID, f"`{session_str}`")
            except asyncio.TimeoutError:
                await temp_client.disconnect()
                await event.reply("⏰ Login timed out. Run `/login` again.")
            except Exception as exc:
                await temp_client.disconnect()
                await event.reply(f"❌ Login failed: `{exc}`")

    await bot.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
