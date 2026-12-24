"""Restricted Telegram Bot API client. No tokens or message contents in logs."""
import json
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urlsplit

TOKEN_RE = re.compile(r"[0-9]+:[A-Za-z0-9_-]+")
CHAT_RE = re.compile(r"-?[0-9]+|@[A-Za-z0-9_]+")
METHODS = {"getMe", "getWebhookInfo", "getUpdates", "getChat", "getChatMember", "sendMessage"}
CHAT_TYPES = {"private", "group", "supergroup", "channel"}


class TelegramError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def utc_stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def clean_error(message, token):
    # API descriptions are untrusted; avoid secret-bearing URLs / raw responses.
    s = re.sub(r"https?://\S+", "[URL hidden]", str(message))
    s = TOKEN_RE.sub("[token hidden]", s.replace(token, "[token hidden]"))
    return s[:350]


def chat_record(chat, source, membership=None):
    if not isinstance(chat, dict) or not isinstance(chat.get("id"), int) or chat.get("type") not in CHAT_TYPES:
        return None
    name = chat.get("title") or " ".join(filter(None, (chat.get("first_name"), chat.get("last_name")))) or chat.get("username") or str(chat["id"])
    record = {"id":str(chat["id"]), "name":str(name), "type":chat["type"],
              "username":chat.get("username", ""), "source":source, "seen":utc_stamp()}
    if membership:
        record["membership"] = membership
    for key in ("description", "is_forum", "has_protected_content"):
        if key in chat:
            record[key] = chat[key]
    return record


def merge_chat(old, new):
    if not old:
        return new.copy()
    merged = {**old, **new}
    if old.get("source") != new.get("source"):
        merged["source"] = "Manual + discovered"
    return merged


def discover_chats(updates):
    """Extract only metadata; never retain or display message contents."""
    records = {}
    update_keys = ("message", "edited_message", "channel_post", "edited_channel_post",
                   "business_message", "edited_business_message", "deleted_business_messages",
                   "my_chat_member", "chat_member", "chat_join_request", "message_reaction",
                   "message_reaction_count", "chat_boost", "removed_chat_boost")
    for update in updates:
        if not isinstance(update,dict):
            continue
        for key in update_keys + ("callback_query",):
            obj = update.get(key)
            if not isinstance(obj,dict):
                continue
            if key == "callback_query":
                obj = obj.get("message") or {}
            member = (obj.get("new_chat_member") or {}).get("status") if key=="my_chat_member" else None
            record = chat_record(obj.get("chat"), "Discovered", member)
            if record:
                records[record["id"]] = merge_chat(records.get(record["id"]), record)
    return list(records.values())


def safe_webhook(data):
    url = data.get("url") or ""
    # The webhook path/query can contain a secret, so retain only the hostname.
    host = urlsplit(url).hostname if url else None
    return {"configured":bool(url), "host":host or "", "pending":data.get("pending_update_count",0),
            "last_error_date":data.get("last_error_date"), "max_connections":data.get("max_connections"),
            "allowed_updates":data.get("allowed_updates",[]), "has_custom_certificate":data.get("has_custom_certificate")}


def safe_bot_info(data):
    if not isinstance(data,dict) or not data.get("is_bot") or not isinstance(data.get("id"),int):
        raise TelegramError("This token did not return a valid bot identity.")
    fields = ("id","first_name","username","can_join_groups","can_read_all_group_messages",
              "supports_inline_queries","can_connect_to_business","has_main_web_app",
              "has_topics_enabled","allows_users_to_create_topics")
    return {k:data[k] for k in fields if k in data}


class TelegramClient:
    def __init__(self, token, opener=OPENER):
        self.token = token.strip()
        if not TOKEN_RE.fullmatch(self.token):
            raise TelegramError("Enter a valid BotFather token.")
        self.opener = opener

    def request(self, method, params=None):
        if method not in METHODS:
            raise TelegramError("Unsupported operation.")
        url = f"https://api.telegram.org/bot{self.token}/{method}"
        req = urllib.request.Request(url, data=json.dumps(params or {}).encode(),
                                     headers={"Content-Type":"application/json","Accept":"application/json"})
        try:
            with self.opener.open(req,timeout=15) as response:
                raw=response.read(8000001)
                if len(raw)>8000000:
                    raise TelegramError("Telegram response too large. No updates were acknowledged.")
                data=json.loads(raw)
        except urllib.error.HTTPError as exc:
            try:
                data=json.loads(exc.read(65536))
                message=clean_error(data.get("description","Request failed"),self.token)
            except Exception:
                message="Request failed"
            if exc.code==409:
                message="Conflict: another polling client or webhook may be active. Discovery was stopped."
            raise TelegramError(f"Telegram HTTP {exc.code}: {message}") from None
        except TelegramError:
            raise
        except Exception as exc:
            raise TelegramError(f"Telegram connection failed ({type(exc).__name__}).") from None
        if not isinstance(data,dict) or data.get("ok") is not True:
            raise TelegramError(clean_error(data.get("description","Telegram rejected the request") if isinstance(data,dict) else "Invalid response",self.token))
        return data.get("result")

    def identity(self):
        return safe_bot_info(self.request("getMe"))

    def webhook(self):
        return safe_webhook(self.request("getWebhookInfo"))

    def discover(self):
        # Fresh webhook check. No deletion, offset, or allowed_updates change.
        hook=self.webhook()
        if hook["configured"]:
            raise TelegramError("This bot uses a webhook. Use manual chat lookup instead; the webhook has not been changed.")
        updates=self.request("getUpdates",{"limit":100,"timeout":0})
        if not isinstance(updates,list):
            raise TelegramError("Unexpected discovery response.")
        return discover_chats(updates), hook

    def inspect_chat(self, identifier, bot_id):
        identifier=str(identifier).strip()
        if not CHAT_RE.fullmatch(identifier):
            raise TelegramError("Enter a numeric Chat ID or @channel_username.")
        chat=self.request("getChat",{"chat_id":identifier})
        record=chat_record(chat,"Manual")
        if not record:
            raise TelegramError("Telegram did not return a valid chat.")
        if record["type"]!="private":
            try:
                member=self.request("getChatMember",{"chat_id":record["id"],"user_id":int(bot_id)})
                record["membership"]=member.get("status","Unknown")
                record["permissions"]={k:v for k,v in member.items() if k.startswith("can_") and isinstance(v,bool)}
            except TelegramError:
                record["membership"]="Unavailable"
        return record

    def send(self, chat_id, message):
        chat_id=str(chat_id)
        if not CHAT_RE.fullmatch(chat_id) or not message.strip() or len(message)>4096:
            raise TelegramError("Choose a chat and enter a message of 1–4096 characters.")
        result=self.request("sendMessage",{"chat_id":chat_id,"text":message})
        # Do not persist returned message contents.
        return result.get("message_id") if isinstance(result,dict) else None
