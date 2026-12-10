import os
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "frontend"))

from streamlit.testing.v1 import AppTest
from streamlit.proto.TextInput_pb2 import TextInput
from utils.auth import AuthError, refresh_session, sign_in, sign_out, sign_up, start_session

USER_ID = "c5036749-5e80-41b2-bf2b-126ed38e6329"
IDENTITY = {"id": USER_ID, "email": "user@example.com"}
SESSION = {"access_token": "access", "refresh_token": "refresh",
           "expires_at": time.time() + 3600, "user": IDENTITY}


def response(status=200, data=None):
    result = Mock(status_code=status, ok=200 <= status < 300)
    result.json.return_value = data
    return result


class FrontendAuthTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"SUPABASE_URL": "https://example.supabase.co",
                                     "SUPABASE_PUBLISHABLE_KEY": "publishable"})
        env.start()
        self.addCleanup(env.stop)
        history = patch("utils.persistence.list_conversations", return_value=[])
        history.start()
        self.addCleanup(history.stop)
        self.payload = {"access_token": "access", "refresh_token": "refresh", "expires_in": 3600}

    def test_login_is_verified_by_backend_before_returning_session(self):
        with patch("utils.auth.requests.post", return_value=response(data=self.payload)) as post:
            with patch("utils.auth.requests.get", return_value=response(data=IDENTITY)) as get:
                result = sign_in(" user@example.com ", "password")
        self.assertEqual(result["user"], IDENTITY)
        self.assertEqual(post.call_args.kwargs["json"]["email"], "user@example.com")
        self.assertEqual(post.call_args.kwargs["params"], {"grant_type": "password"})
        self.assertEqual(get.call_args.kwargs["headers"], {"Authorization": "Bearer access"})

    def test_backend_rejection_never_creates_session(self):
        with patch("utils.auth.requests.post", return_value=response(data=self.payload)):
            with patch("utils.auth.requests.get", return_value=response(401, {})):
                with self.assertRaises(AuthError) as error:
                    sign_in("user@example.com", "password")
        self.assertTrue(error.exception.expired)

    def test_signup_with_confirmation_stays_logged_out(self):
        with patch("utils.auth.requests.post", return_value=response(data={"user": IDENTITY})):
            with patch("utils.auth.requests.get") as get:
                self.assertIsNone(sign_up("user@example.com", "password"))
                get.assert_not_called()

    def test_signup_with_immediate_session_still_verifies_backend(self):
        with patch("utils.auth.requests.post", return_value=response(data=self.payload)):
            with patch("utils.auth.requests.get", return_value=response(data=IDENTITY)):
                self.assertEqual(sign_up("user@example.com", "password")["user"], IDENTITY)

    def test_errors_hide_provider_details_and_explain_unconfirmed_email(self):
        with patch("utils.auth.requests.post", return_value=response(400, {
            "error_code": "email_not_confirmed", "msg": "sensitive internal detail",
        })):
            with self.assertRaisesRegex(AuthError, "Confirm your email") as error:
                sign_in("user@example.com", "password")
        self.assertNotIn("sensitive", str(error.exception))

    def test_token_refresh_uses_refresh_token_and_rechecks_identity(self):
        with patch("utils.auth.requests.post", return_value=response(data=self.payload)) as post:
            with patch("utils.auth.requests.get", return_value=response(data=IDENTITY)):
                self.assertEqual(refresh_session(SESSION)["user"], IDENTITY)
        self.assertEqual(post.call_args.kwargs["json"], {"refresh_token": "refresh"})
        self.assertEqual(post.call_args.kwargs["params"], {"grant_type": "refresh_token"})

    def test_refresh_rejection_requires_new_login(self):
        with patch("utils.auth.requests.post", return_value=response(400, {})):
            with self.assertRaises(AuthError) as error:
                refresh_session(SESSION)
        self.assertTrue(error.exception.expired)

    def test_account_switch_clears_old_chats_files_and_pending_prompt(self):
        state = {"conversations": {"someone-else": {}}, "document_uploader": b"old PDF",
                 "pending_prompt": "old request", "login_password": "old password"}
        start_session(state, SESSION)
        self.assertEqual(state["conversations"], {})
        self.assertIsNone(state["pending_prompt"])
        self.assertNotIn("document_uploader", state)
        self.assertNotIn("login_password", state)

    def test_logout_revokes_only_this_session(self):
        with patch("utils.auth.requests.post", return_value=response(204)) as post:
            sign_out(SESSION)
        self.assertEqual(post.call_args.kwargs["params"], {"scope": "local"})
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer access")

    def app(self):
        return AppTest.from_file(str(Path(__file__).resolve().parents[1] / "frontend/app.py"))

    def test_login_screen_blocks_chat_and_shows_password_fields(self):
        app = self.app().run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual([tab.label for tab in app.tabs], ["Sign in", "Create account"])
        self.assertEqual(len(app.chat_input), 0)
        self.assertEqual(app.text_input(key="login_password").proto.type, TextInput.PASSWORD)

    def test_ui_login_and_logout_clear_workspace(self):
        app = self.app().run()
        app.text_input(key="login_email").set_value("user@example.com")
        app.text_input(key="login_password").set_value("password")
        with patch("components.auth.sign_in", return_value=SESSION):
            app.button[0].click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(app.session_state["auth_session"]["user"], IDENTITY)
        self.assertEqual(len(app.chat_input), 1)
        app.session_state["conversations"] = {"old": {"name": "Old chat", "files": [], "messages": []}}
        with patch("components.auth.sign_out"):
            app.button(key="sign_out").click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.chat_input), 0)
        self.assertNotIn("auth_session", app.session_state)
        self.assertNotIn("conversations", app.session_state)

    def test_ui_signup_mismatch_does_not_contact_supabase(self):
        app = self.app().run()
        app.text_input(key="signup_email").set_value("user@example.com")
        app.text_input(key="signup_password").set_value("password1")
        app.text_input(key="signup_confirmation").set_value("password2")
        with patch("components.auth.sign_up") as signup:
            app.button[1].click().run()
            signup.assert_not_called()
        self.assertEqual(app.error[0].value, "Your passwords do not match.")

    def test_login_restores_list_and_click_loads_saved_messages(self):
        row = {"thread_id": USER_ID, "title": "Saved Python chat",
               "created_at": "2026-12-10T10:00:00Z", "updated_at": "2026-12-10T11:00:00Z"}
        app = self.app().run()
        app.text_input(key="login_email").set_value("user@example.com")
        app.text_input(key="login_password").set_value("password")
        with patch("components.auth.sign_in", return_value=SESSION), patch("utils.persistence.list_conversations", return_value=[row]) as listing:
            app.button[0].click().run()
        listing.assert_called_once_with("access")
        self.assertEqual(app.session_state["conversations"][USER_ID]["name"], "Saved Python chat")
        detail = {**row, "messages": [{"role": "user", "content": "Question"}, {"role": "assistant", "content": "Saved answer"}],
                  "files": [{"file_id": "test", "filename": "notes.pdf"}]}
        with patch("utils.conversation.get_conversation", return_value=detail) as get:
            app.button(key=f"conversation_{USER_ID}").click().run()
        self.assertEqual(len(app.exception), 0)
        get.assert_called_once_with(USER_ID, "access")
        self.assertEqual(len(app.chat_message), 2)
        self.assertEqual(app.session_state["conversations"][USER_ID]["files"][0]["filename"], "notes.pdf")

    def test_first_message_creates_owned_chat_before_streaming(self):
        row = {"thread_id": USER_ID, "title": "Hello", "created_at": "2026-12-10T10:00:00Z", "updated_at": "2026-12-10T10:00:00Z"}
        app = self.app()
        app.session_state["auth_session"] = SESSION
        app.run()
        with patch("utils.conversation.save_conversation", return_value=row) as create, patch("utils.chat_processor.stream_chat", return_value=iter(["Answer"])) as stream:
            app.chat_input[0].set_value("Hello").run()
        self.assertEqual(len(app.exception), 0)
        create.assert_called_once_with("Hello", "access")
        self.assertEqual(stream.call_args.kwargs["thread_id"], USER_ID)
        self.assertEqual(stream.call_args.kwargs["access_token"], "access")
        self.assertEqual(app.session_state["conversations"][USER_ID]["messages"][-1]["content"], "Answer")

    def test_expired_session_cannot_open_chat_after_rejected_refresh(self):
        app = self.app()
        app.session_state["auth_session"] = {**SESSION, "expires_at": 0}
        app.session_state["conversations"] = {"old": {}}
        with patch("components.auth.refresh_session", side_effect=AuthError("Expired", expired=True)):
            app.run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.chat_input), 0)
        self.assertNotIn("auth_session", app.session_state)


if __name__ == "__main__":
    unittest.main()
