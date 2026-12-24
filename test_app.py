import io
import json
import sys
import tempfile
import unittest
import urllib.error
from unittest.mock import Mock, patch
from app import ArkadiaApp, destination_table_text
from pathlib import Path

from telegram_api import TelegramClient, TelegramError, discover_chats, merge_chat, safe_webhook
from vault import BotVault, VaultError, protect, unprotect

TOKEN = "123456:fake_test_token"


class FakeOpener:
    def __init__(self, responses):
        self.responses=responses
        self.calls=[]
    def open(self,request,timeout):
        method=request.full_url.split("/")[-1]
        payload=json.loads(request.data)
        self.calls.append((method,payload))
        result=self.responses[method]
        if isinstance(result,Exception):raise result
        return io.BytesIO(json.dumps({"ok":True,"result":result}).encode())


class ApiTests(unittest.TestCase):
    def test_bot_identity(self):
        client=TelegramClient(TOKEN,FakeOpener({"getMe":{"id":17,"is_bot":True,"first_name":"Demo","username":"demo_bot","can_join_groups":True,"secret":"not retained"}}))
        info=client.identity()
        self.assertEqual(info["id"],17)
        self.assertNotIn("secret",info)

    def test_discovery_only_metadata_no_acknowledgement(self):
        updates=[
            {"message":{"chat":{"id":12,"type":"private","first_name":"Example"},"text":"private message"}},
            {"channel_post":{"chat":{"id":-100123,"type":"channel","title":"Status"},"text":"private post"}},
            {"my_chat_member":{"chat":{"id":-100456,"type":"supergroup","title":"Alerts"},"new_chat_member":{"status":"administrator"}}},
            {"callback_query":{"message":{"chat":{"id":12,"type":"private","first_name":"Example"}}}},
        ]
        opener=FakeOpener({"getWebhookInfo":{"url":"","pending_update_count":4},"getUpdates":updates})
        records,hook=TelegramClient(TOKEN,opener).discover()
        self.assertEqual(len(records),3)
        self.assertEqual(opener.calls,[("getWebhookInfo",{}),("getUpdates",{"limit":100,"timeout":0})])
        self.assertNotIn("private message",json.dumps(records))
        self.assertNotIn("private post",json.dumps(records))
        self.assertEqual(next(r for r in records if r["id"]=="-100456")["membership"],"administrator")
        self.assertFalse(hook["configured"])

    def test_webhook_never_changed(self):
        opener=FakeOpener({"getWebhookInfo":{"url":"https://example.com/secret-token?secret=value","pending_update_count":2}})
        with self.assertRaises(TelegramError):
            TelegramClient(TOKEN,opener).discover()
        self.assertEqual(opener.calls,[("getWebhookInfo",{})])
        hook=safe_webhook(opener.responses["getWebhookInfo"])
        self.assertEqual(hook["host"],"example.com")
        self.assertNotIn("secret",json.dumps(hook))

    def test_chat_lookup_and_permissions(self):
        opener=FakeOpener({"getChat":{"id":-100123,"type":"channel","title":"Channel"},
                           "getChatMember":{"status":"administrator","can_post_messages":True,"user":{"id":17}},
                           "sendMessage":{"message_id":8,"text":"discard"}})
        c=TelegramClient(TOKEN,opener)
        record=c.inspect_chat("@channel",17)
        self.assertTrue(record["permissions"]["can_post_messages"])
        self.assertEqual(record["membership"],"administrator")
        self.assertEqual(c.send(record["id"],"A test"),8)
        self.assertEqual(opener.calls[-1],("sendMessage",{"chat_id":"-100123","text":"A test"}))

    def test_errors_do_not_expose_token(self):
        error=urllib.error.HTTPError("https://api.telegram.org/bot"+TOKEN+"/getMe",401,"Unauthorized",{},io.BytesIO(json.dumps({"description":f"Bad {TOKEN}"}).encode()))
        with self.assertRaises(TelegramError) as found:
            TelegramClient(TOKEN,FakeOpener({"getMe":error})).identity()
        self.assertNotIn(TOKEN,str(found.exception))

    def test_manual_discovery_merge(self):
        new=discover_chats([{"channel_post":{"chat":{"id":-1001,"type":"channel","title":"New name"}}}])[0]
        result=merge_chat({"id":"-1001","source":"Manual","membership":"administrator"},new)
        self.assertEqual(result["source"],"Manual + discovered")
        self.assertEqual(result["membership"],"administrator")


class ClipboardTests(unittest.TestCase):
    def test_destination_export_preserves_order_and_ids(self):
        rows=[("Alerts","Channel","-1001234567890123"),
              ("Testing","Supergroup","-1009876543210987"),
              ("J","Private","123456789")]
        self.assertEqual(destination_table_text(rows),
            "Name\tType\tChat ID\nAlerts\tChannel\t-1001234567890123\n"
            "Testing\tSupergroup\t-1009876543210987\nJ\tPrivate\t123456789")

    def test_destination_export_keeps_control_chars_in_one_cell(self):
        self.assertEqual(destination_table_text([("one\ttwo\nthree","Group","-12")]),
                         "Name\tType\tChat ID\none two three\tGroup\t-12")

    def test_copy_all_uses_only_current_table_and_ignores_selection(self):
        app=Mock()
        app.busy=False
        app.current.return_value={"token":TOKEN}
        app.tree.get_children.return_value=("1","2")
        app.tree.item.side_effect=[("Status","Channel","-1001"),("Alerts","Group","-1002")]
        ArkadiaApp.copy_all_destinations(app)
        app.copy.assert_called_once_with(
            "Name\tType\tChat ID\nStatus\tChannel\t-1001\nAlerts\tGroup\t-1002",
            "2 destinations")
        app.tree.selection.assert_not_called()

    def test_empty_table_does_not_clear_clipboard(self):
        app=Mock()
        app.busy=False
        app.current.return_value={"chats":{}}
        app.tree.get_children.return_value=()
        ArkadiaApp.copy_all_destinations(app)
        app.copy.assert_not_called()

    def test_no_bot_or_busy_does_not_copy(self):
        app=Mock()
        app.busy=True
        ArkadiaApp.copy_all_destinations(app)
        app.copy.assert_not_called()
        app.busy=False
        app.current.return_value=None
        ArkadiaApp.copy_all_destinations(app)
        app.copy.assert_not_called()


class TestMessageTests(unittest.TestCase):
    def setUp(self):
        self.app=Mock()
        self.app.busy=False
        self.bot={"token":TOKEN,"info":{"first_name":"Test bot","id":1}}
        self.chat={"id":"-100123","name":"Alerts","type":"channel"}
        self.app.current.return_value=self.bot
        self.app.current_chat.return_value=self.chat

    def test_opening_composer_does_not_send(self):
        ArkadiaApp.test_message(self.app)
        self.app.compose_test_message.assert_called_once_with(self.bot,self.chat)
        self.app.run.assert_not_called()

    def test_invalid_messages_never_send(self):
        for value in (None,"","   ","a"*4097):
            with self.subTest(value=str(value)[:20]):
                ArkadiaApp.send_test_message(self.app,self.bot,self.chat,value,Mock(),Mock())
                self.app.run.assert_not_called()

    def test_repeated_messages_to_same_destination(self):
        on_success=Mock()
        on_failure=Mock()
        with patch("app.TelegramClient") as client:
            client.return_value.send.side_effect=[42,43]
            for message,expected in (("First line\nSecond line",42),("Edited message",43)):
                ArkadiaApp.send_test_message(self.app,self.bot,self.chat,message,on_success,on_failure)
                _,job,success=self.app.run.call_args.args
                self.assertIs(self.app.run.call_args.kwargs["failure"],on_failure)
                self.assertEqual(job(),expected)
                client.return_value.send.assert_called_with("-100123",message)
                success(expected)
            self.assertEqual(client.return_value.send.call_count,2)
            self.assertEqual(on_success.call_count,2)
            on_success.assert_called_with(43)
            on_failure.assert_not_called()

    def test_busy_does_not_send_twice(self):
        self.app.busy=True
        ArkadiaApp.send_test_message(self.app,self.bot,self.chat,"Message",Mock(),Mock())
        self.app.run.assert_not_called()

    def test_busy_or_missing_destination_does_not_open_composer(self):
        self.app.busy=True
        ArkadiaApp.test_message(self.app)
        self.app.busy=False
        self.app.current_chat.return_value=None
        ArkadiaApp.test_message(self.app)
        self.app.compose_test_message.assert_not_called()


class VaultTests(unittest.TestCase):
    def test_roundtrip_multiple_bots_and_atomic_store(self):
        # A fake reversible codec tests file handling only, never used by the app.
        codec=lambda value:bytes(x^123 for x in value)
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"bots.dat"
            vault=BotVault(path,codec,codec)
            bots=[{"token":TOKEN,"info":{"id":1},"chats":{}},{"token":"22222:second_token","info":{"id":2},"chats":{}}]
            vault.save(bots)
            self.assertNotIn(TOKEN.encode(),path.read_bytes())
            self.assertEqual(BotVault(path,codec,codec).load(),bots)
            self.assertFalse(path.with_suffix(".tmp").exists())

    def test_corrupt_vault_not_overwritten(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"bots.dat";path.write_bytes(b"corrupted")
            vault=BotVault(path,lambda b:b,lambda b:b)
            with self.assertRaises(VaultError):vault.load()
            self.assertEqual(path.read_bytes(),b"corrupted")

    @unittest.skipUnless(sys.platform=="win32","Windows DPAPI required")
    def test_windows_dpapi(self):
        plaintext=b"fake credential for test only"
        ciphertext=protect(plaintext)
        self.assertNotIn(plaintext,ciphertext)
        self.assertEqual(unprotect(ciphertext),plaintext)


if __name__=="__main__":
    unittest.main()
