__version__ = "2.0.0"
"""
Event Registration and Attendance System - Version 2.0
Python + Kivy + SQLite offline storage + Supabase Auth/REST synchronization.

Before use:
1. Create a Supabase project.
2. Run supabase_schema.sql in Supabase SQL Editor.
3. Set SUPABASE_URL and SUPABASE_ANON_KEY below.
4. Enable Email, Google, Facebook, X, and GitHub providers in Supabase Auth.
5. Configure provider credentials and redirect URLs in Supabase.
6. For OAuth, this app opens the provider in a browser. After login, copy the
   final redirect URL and paste it into the app's OAuth callback field.
   This manual callback method avoids pretending an Android deep link is
   configured when it has not been added to the APK manifest.
"""

import os
import json
import uuid
import socket
import sqlite3
import threading
import urllib.request
import urllib.parse
import urllib.error
import hashlib
import base64
from datetime import datetime, timezone

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.animation import Animation
from kivy.utils import get_color_from_hex
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.core.window import Window
from kivy.core.text import LabelBase

# ---------------------------------------------------------
# SUPABASE PROJECT CONFIGURATION
# Replace these two values with your own Supabase project values.
# Never put a service_role key in a mobile app.
# ---------------------------------------------------------
SUPABASE_URL = ""       # Example: https://YOUR_PROJECT.supabase.co
SUPABASE_ANON_KEY = ""  # Supabase publishable/anon key only
OAUTH_REDIRECT_URL = "https://YOUR_PROJECT.supabase.co"  # Must be in Supabase Auth > URL Configuration > Redirect URLs

# ---------------------------------------------------------
# COLORS / OPTIONAL FONTS
# ---------------------------------------------------------
BG = "#101A3A"
PANEL = "#1B2A50"
BLUE = "#2677F5"
PURPLE = "#7546D8"
GREEN = "#20A66B"
ORANGE = "#E69A32"
WHITE = "#F5F7FF"
MUTED = "#C4D0F2"
PIXEL_DARK = "#111827"
Window.clearcolor = get_color_from_hex(BG)


def find_font(candidates):
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    return None


GENSHIN_PATH = find_font([
    "/storage/emulated/0/Download/Genshin-Impact-Font/zh-cn.ttf",
    "/storage/emulated/0/Download/zh-cn.ttf",
    "/sdcard/Download/zh-cn.ttf", "zh-cn.ttf"
])
HEADER_PATH = find_font([
    "/storage/emulated/0/Download/dnf-bit-bit/DNFBitBitTFF.ttf",
    "/storage/emulated/0/Download/dnf-bit-bit/DNFBitBitTTF.ttf",
    "/sdcard/Download/DNFBitBitTTF.ttf", "DNFBitBit.ttf"
])

if GENSHIN_PATH:
    LabelBase.register(name="GenshinFont", fn_regular=GENSHIN_PATH)
    BODY_FONT = "GenshinFont"
else:
    BODY_FONT = "Roboto"

if HEADER_PATH:
    LabelBase.register(name="HeaderFont", fn_regular=HEADER_PATH)
    TITLE_FONT = "HeaderFont"
else:
    TITLE_FONT = "Roboto"


def label(text, size=15, color=WHITE, height=48, bold=False,
          header=False, halign="center"):
    w = Label(
        text=text, font_size=sp(size), color=get_color_from_hex(color),
        size_hint_y=None, height=dp(height), bold=bold,
        font_name=TITLE_FONT if header else BODY_FONT,
        halign=halign, valign="middle"
    )
    w.bind(size=lambda obj, val: setattr(obj, "text_size", (val[0]-dp(12), None)))
    return w


class PixelButton(Button):
    """Square pixel-like button with a held-down/depressed animation."""
    def __init__(self, pixel_color=BLUE, **kwargs):
        self.pixel_color = pixel_color
        kwargs.setdefault("background_normal", "")
        kwargs.setdefault("background_down", "")
        kwargs.setdefault("background_color", get_color_from_hex(pixel_color))
        kwargs.setdefault("color", get_color_from_hex(WHITE))
        kwargs.setdefault("font_name", BODY_FONT)
        kwargs.setdefault("font_size", sp(15))
        kwargs.setdefault("bold", True)
        kwargs.setdefault("border", (0, 0, 0, 0))
        super().__init__(**kwargs)
        self._base_height = self.height
        self.bind(on_press=self._press_effect, on_release=self._release_effect)

    def _press_effect(self, *_):
        Animation.cancel_all(self)
        Animation(
            opacity=0.78,
            background_color=get_color_from_hex("#26334D"),
            duration=0.08
        ).start(self)

    def _release_effect(self, *_):
        Animation.cancel_all(self)
        Animation(
            opacity=1,
            background_color=get_color_from_hex(self.pixel_color),
            duration=0.13
        ).start(self)


def button(text, callback, color=BLUE, height=50):
    w = PixelButton(
        text=text, pixel_color=color, size_hint_y=None, height=dp(height)
    )
    w.bind(on_release=callback)
    return w


def field(hint, password=False):
    return TextInput(
        hint_text=hint, password=password, multiline=False,
        size_hint_y=None, height=dp(48),
        padding=(dp(12), dp(12)),
        background_normal="", background_active="",
        background_color=get_color_from_hex("#F2F4FF"),
        foreground_color=get_color_from_hex("#172044"),
        hint_text_color=get_color_from_hex("#68738F"),
        font_size=sp(15), font_name=BODY_FONT
    )


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def pkce_pair():
    verifier = base64.urlsafe_b64encode(os.urandom(48)).decode().rstrip("=")
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    return verifier, challenge


# ---------------------------------------------------------
# SUPABASE REST CLIENT - uses Python standard library
# ---------------------------------------------------------
class SupabaseClient:
    def __init__(self, url, anon_key):
        self.url = url.rstrip("/")
        self.anon_key = anon_key

    @property
    def configured(self):
        return bool(self.url.startswith("https://") and self.anon_key)

    def request(self, path, method="GET", payload=None, token=None,
                extra_headers=None):
        if not self.configured:
            raise RuntimeError("Add your Supabase URL and anon key in Main(2).py.")
        url = self.url + path
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {
            "apikey": self.anon_key,
            "Authorization": "Bearer " + (token or self.anon_key),
            "Content-Type": "application/json",
        }
        if extra_headers:
            headers.update(extra_headers)
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=18) as response:
                raw = response.read().decode("utf-8")
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(detail)
                detail = parsed.get("msg") or parsed.get("message") or parsed.get("error_description") or detail
            except Exception:
                pass
            raise RuntimeError(f"Supabase {exc.code}: {detail}")
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Network error: {exc.reason}")

    def signup(self, email, password):
        return self.request(
            "/auth/v1/signup", "POST",
            {"email": email, "password": password}
        )

    def password_login(self, email, password):
        return self.request(
            "/auth/v1/token?grant_type=password", "POST",
            {"email": email, "password": password}
        )

    def exchange_pkce(self, code, verifier):
        return self.request(
            "/auth/v1/token?grant_type=pkce", "POST",
            {"auth_code": code, "code_verifier": verifier}
        )

    def oauth_url(self, provider, challenge):
        query = urllib.parse.urlencode({
            "provider": provider,
            "redirect_to": OAUTH_REDIRECT_URL,
            "code_challenge": challenge,
            "code_challenge_method": "s256",
        })
        return self.url + "/auth/v1/authorize?" + query

    def rest(self, table, method, token, payload=None, query="",
             prefer="return=representation"):
        path = "/rest/v1/" + table
        if query:
            path += "?" + query
        headers = {"Prefer": prefer}
        return self.request(path, method, payload, token, headers)


# ---------------------------------------------------------
# MAIN APP
# ---------------------------------------------------------
class EventApp(App):
    def build(self):
        self.title = "Event Registration and Attendance"
        self.db_path = os.path.join(self.user_data_dir, "events.db")
        self.setup_db()
        self.api = SupabaseClient(SUPABASE_URL, SUPABASE_ANON_KEY)
        self.session = None
        self.user = None
        self.oauth_verifier = None
        self.sync_busy = False

        root = BoxLayout(orientation="vertical", padding=dp(9), spacing=dp(5))
        self.net = label("OFFLINE-READY | Checking connection...", 11, MUTED, 27)
        root.add_widget(self.net)

        self.sm = ScreenManager()
        self.login_screen = Screen(name="login")
        self.login_screen.add_widget(self.login_page())
        self.sm.add_widget(self.login_screen)

        self.main_screens = [
            ("home", self.home), ("register", self.register),
            ("participants", self.participants), ("events", self.events),
            ("attendance", self.attendance), ("records", self.records),
            ("search", self.search), ("account", self.account_page)
        ]
        for name, builder in self.main_screens:
            screen = Screen(name=name)
            screen.add_widget(builder())
            self.sm.add_widget(screen)

        self.sm.current = "login"
        root.add_widget(self.sm)
        Clock.schedule_once(lambda dt: self.check_net(), 1)
        Clock.schedule_interval(lambda dt: self.check_net(), 25)
        return root

    # -------------------- SQLite -------------------------
    def db(self):
        return sqlite3.connect(self.db_path)

    def setup_db(self):
        with self.db() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS participants(
                id INTEGER PRIMARY KEY, name TEXT NOT NULL,
                created TEXT DEFAULT CURRENT_TIMESTAMP)""")
            c.execute("""CREATE TABLE IF NOT EXISTS events(
                id INTEGER PRIMARY KEY, title TEXT NOT NULL,
                date TEXT DEFAULT '')""")
            c.execute("""CREATE TABLE IF NOT EXISTS attendance(
                id INTEGER PRIMARY KEY, participant_id INTEGER,
                event_id INTEGER, recorded TEXT DEFAULT CURRENT_TIMESTAMP)""")
            # Add sync columns safely to existing Version 1 databases.
            migrations = {
                "participants": [
                    ("sync_id", "TEXT"), ("owner_id", "TEXT"),
                    ("updated_at", "TEXT"), ("deleted", "INTEGER DEFAULT 0")
                ],
                "events": [
                    ("sync_id", "TEXT"), ("owner_id", "TEXT"),
                    ("updated_at", "TEXT"), ("deleted", "INTEGER DEFAULT 0")
                ],
                "attendance": [
                    ("sync_id", "TEXT"), ("owner_id", "TEXT"),
                    ("participant_sync_id", "TEXT"), ("event_sync_id", "TEXT"),
                    ("updated_at", "TEXT"), ("deleted", "INTEGER DEFAULT 0")
                ],
            }
            for table, columns in migrations.items():
                existing = {row[1] for row in c.execute(f"PRAGMA table_info({table})")}
                for name, definition in columns:
                    if name not in existing:
                        c.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
            c.execute("CREATE INDEX IF NOT EXISTS idx_part_owner ON participants(owner_id)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_event_owner ON events(owner_id)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_att_owner ON attendance(owner_id)")

    def claim_legacy_rows(self):
        """Assign old local records to the currently signed-in account once."""
        owner = self.user["id"]
        now = utc_now()
        with self.db() as c:
            for table in ("participants", "events", "attendance"):
                rows = c.execute(
                    f"SELECT id, sync_id FROM {table} WHERE owner_id IS NULL OR owner_id=''"
                ).fetchall()
                for local_id, sync_id in rows:
                    c.execute(
                        f"UPDATE {table} SET owner_id=?, sync_id=?, updated_at=? WHERE id=?",
                        (owner, sync_id or str(uuid.uuid4()), now, local_id)
                    )
            # Backfill attendance foreign sync identifiers.
            rows = c.execute("""
                SELECT a.id, p.sync_id, e.sync_id
                FROM attendance a
                LEFT JOIN participants p ON p.id=a.participant_id
                LEFT JOIN events e ON e.id=a.event_id
                WHERE a.owner_id=?
            """, (owner,)).fetchall()
            for aid, psync, esync in rows:
                c.execute("""
                    UPDATE attendance
                    SET participant_sync_id=?, event_sync_id=?
                    WHERE id=?
                """, (psync, esync, aid))

    # -------------------- Network ------------------------
    def check_net(self):
        def worker():
            online = False
            try:
                s = socket.create_connection(("1.1.1.1", 53), timeout=2)
                s.close()
                online = True
            except OSError:
                pass
            Clock.schedule_once(lambda dt: self.set_net(online), 0)
        threading.Thread(target=worker, daemon=True).start()

    def set_net(self, online):
        if online:
            self.net.text = "ONLINE | Local records + cloud sync available"
            self.net.color = get_color_from_hex(GREEN)
        else:
            self.net.text = "NO INTERNET CONNECTION | Offline mode active"
            self.net.color = get_color_from_hex(ORANGE)

    def run_background(self, work, done=None):
        def worker():
            try:
                result = work()
                if done:
                    Clock.schedule_once(lambda dt: done(result, None), 0)
            except Exception as exc:
                if done:
                    Clock.schedule_once(lambda dt: done(None, str(exc)), 0)
        threading.Thread(target=worker, daemon=True).start()

    # -------------------- UI layout -----------------------
    def page(self, title, header=False):
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(7))
        box.add_widget(label(title, 21, WHITE, 56, True, header))
        scroll = ScrollView()
        content = GridLayout(cols=1, spacing=dp(8), padding=(0, dp(4)),
                             size_hint_y=None)
        content.bind(minimum_height=content.setter("height"))
        scroll.add_widget(content)
        box.add_widget(scroll)
        return box, content

    def footer(self, content):
        content.add_widget(button("HOME", lambda *_: self.go("home"), PURPLE, 43))
        content.add_widget(button("ACCOUNT / SYNC", lambda *_: self.go("account"), BLUE, 43))

    def go(self, name):
        self.sm.current = name

    def set_status(self, widget, message, color=GREEN):
        widget.text = message
        widget.color = get_color_from_hex(color)

    # -------------------- Authentication -----------------
    def login_page(self):
        box, content = self.page("EVENT SYSTEM 2.0", True)
        content.add_widget(label("PIXEL EDITION", 13, MUTED, 30, True))
        self.email_input = field("Email address")
        self.password_input = field("Password", password=True)
        self.auth_status = label(
            "Sign in or create an account. Offline records remain on this device.",
            12, MUTED, 65
        )
        content.add_widget(self.email_input)
        content.add_widget(self.password_input)
        content.add_widget(button("EMAIL SIGN IN", self.email_login, GREEN))
        content.add_widget(button("CREATE EMAIL ACCOUNT", self.email_signup, BLUE))
        content.add_widget(label("OR CONTINUE WITH", 13, MUTED, 34, True))

        providers = [
            ("GOOGLE", "google", "#4285F4"),
            ("FACEBOOK", "facebook", "#1877F2"),
            ("X", "twitter", "#202020"),
            ("GITHUB", "github", "#333333"),
        ]
        for title, provider, color in providers:
            content.add_widget(
                button(title, lambda _, p=provider: self.start_oauth(p), color)
            )

        content.add_widget(self.auth_status)
        content.add_widget(label(
            "OAuth note: after provider sign-in, copy the final callback URL "
            "from the browser and paste it in the next screen.",
            11, MUTED, 70
        ))
        return box

    def auth_ready(self):
        if not self.api.configured:
            self.set_status(
                self.auth_status,
                "Configure SUPABASE_URL and SUPABASE_ANON_KEY in the file first.",
                ORANGE
            )
            return False
        return True

    def email_signup(self, *_):
        if not self.auth_ready():
            return
        email = self.email_input.text.strip()
        password = self.password_input.text
        if not email or len(password) < 6:
            self.set_status(self.auth_status, "Enter an email and password (at least 6 characters).", ORANGE)
            return

        self.set_status(self.auth_status, "Creating account...", MUTED)
        def work():
            return self.api.signup(email, password)
        def done(result, error):
            if error:
                self.set_status(self.auth_status, error, ORANGE)
            elif result and result.get("access_token"):
                self.accept_session(result)
            else:
                self.set_status(self.auth_status, "Check your email to confirm the account, then sign in.", GREEN)
        self.run_background(work, done)

    def email_login(self, *_):
        if not self.auth_ready():
            return
        email = self.email_input.text.strip()
        password = self.password_input.text
        if not email or not password:
            self.set_status(self.auth_status, "Enter your email and password.", ORANGE)
            return
        self.set_status(self.auth_status, "Signing in...", MUTED)
        self.run_background(
            lambda: self.api.password_login(email, password),
            lambda result, error: self.auth_error_or_session(result, error)
        )

    def auth_error_or_session(self, result, error):
        if error:
            self.set_status(self.auth_status, error, ORANGE)
        else:
            self.accept_session(result)

    def start_oauth(self, provider):
        if not self.auth_ready():
            return
        if "YOUR_PROJECT" in OAUTH_REDIRECT_URL:
            self.set_status(self.auth_status, "Set OAUTH_REDIRECT_URL to your real Supabase callback URL.", ORANGE)
            return
        self.oauth_verifier, challenge = pkce_pair()
        url = self.api.oauth_url(provider, challenge)
        try:
            from kivy.utils import platform
            if platform == "android":
                from jnius import autoclass
                PythonActivity = autoclass("org.kivy.android.PythonActivity")
                Intent = autoclass("android.content.Intent")
                Uri = autoclass("android.net.Uri")
                intent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
                PythonActivity.mActivity.startActivity(intent)
            else:
                import webbrowser
                webbrowser.open(url)
            self.show_oauth_callback()
        except Exception as exc:
            self.set_status(self.auth_status, f"Could not open browser: {exc}", ORANGE)

    def show_oauth_callback(self):
        if self.sm.has_screen("oauth"):
            self.sm.remove_widget(self.sm.get_screen("oauth"))
        box, content = self.page("COMPLETE SOCIAL SIGN-IN")
        content.add_widget(label(
            "After signing in with your provider, copy the full redirect URL "
            "from the browser address bar and paste it below.",
            13, MUTED, 85
        ))
        self.oauth_callback_input = TextInput(
            hint_text="Paste callback URL here", multiline=True,
            size_hint_y=None, height=dp(110),
            background_color=get_color_from_hex("#F2F4FF"),
            foreground_color=get_color_from_hex("#172044")
        )
        content.add_widget(self.oauth_callback_input)
        status = label("", 13, GREEN, 55)
        content.add_widget(button(
            "VERIFY CALLBACK",
            lambda *_: self.complete_oauth(status),
            GREEN
        ))
        content.add_widget(status)
        content.add_widget(button("BACK TO LOGIN", lambda *_: self.go("login"), PURPLE))
        screen = Screen(name="oauth")
        screen.add_widget(box)
        self.sm.add_widget(screen)
        self.sm.current = "oauth"

    def complete_oauth(self, status):
        raw = self.oauth_callback_input.text.strip()
        try:
            parsed = urllib.parse.urlparse(raw)
            query = urllib.parse.parse_qs(parsed.query)
            fragment = urllib.parse.parse_qs(parsed.fragment)
            code = (query.get("code") or [None])[0]
            if not code:
                error = (query.get("error_description") or fragment.get("error_description") or ["No authorization code found"])[0]
                raise ValueError(error)
            if not self.oauth_verifier:
                raise ValueError("OAuth verifier is missing. Start sign-in again.")
            self.set_status(status, "Verifying provider sign-in...", MUTED)
            self.run_background(
                lambda: self.api.exchange_pkce(code, self.oauth_verifier),
                lambda result, err: self.oauth_done(result, err, status)
            )
        except Exception as exc:
            self.set_status(status, str(exc), ORANGE)

    def oauth_done(self, result, error, status):
        if error:
            self.set_status(status, error, ORANGE)
        else:
            self.oauth_verifier = None
            self.accept_session(result)

    def accept_session(self, session):
        if not session or not session.get("access_token"):
            self.set_status(self.auth_status, "No active session returned. Check email confirmation settings.", ORANGE)
            return
        self.session = session
        self.user = session.get("user") or {}
        if not self.user.get("id"):
            self.set_status(self.auth_status, "Login response did not include a user ID.", ORANGE)
            return
        self.claim_legacy_rows()
        self.go("home")
        self.sync_now()

    def sign_out(self, *_):
        token = self.session.get("access_token") if self.session else None
        self.session = None
        self.user = None
        if token and self.api.configured:
            self.run_background(
                lambda: self.api.request("/auth/v1/logout", "POST", {}, token),
                lambda result, error: self.go("login")
            )
        else:
            self.go("login")

    # -------------------- Cloud sync ---------------------
    def sync_now(self, *_):
        if not self.session or not self.user or self.sync_busy:
            return
        if not self.api.configured:
            return
        self.sync_busy = True
        self.run_background(self.sync_worker, self.sync_finished)

    def sync_worker(self):
        token = self.session["access_token"]
        owner = self.user["id"]

        # Upload local changes first. Supabase uses sync_id as stable client UUID.
        with self.db() as c:
            participants = c.execute("""
                SELECT sync_id, owner_id, name, created, updated_at, deleted
                FROM participants WHERE owner_id=?
            """, (owner,)).fetchall()
            events = c.execute("""
                SELECT sync_id, owner_id, title, date, updated_at, deleted
                FROM events WHERE owner_id=?
            """, (owner,)).fetchall()
            attendance = c.execute("""
                SELECT sync_id, owner_id, participant_sync_id, event_sync_id,
                       recorded, updated_at, deleted
                FROM attendance WHERE owner_id=?
            """, (owner,)).fetchall()

        def upload(table, rows, columns):
            payload = [dict(zip(columns, row)) for row in rows if row[0]]
            if payload:
                self.api.rest(
                    table, "POST", token, payload,
                    query="on_conflict=sync_id",
                    prefer="resolution=merge-duplicates,return=minimal"
                )

        upload("app_participants", participants,
               ["sync_id", "owner_id", "name", "created", "updated_at", "deleted"])
        upload("app_events", events,
               ["sync_id", "owner_id", "title", "date", "updated_at", "deleted"])
        upload("app_attendance", attendance,
               ["sync_id", "owner_id", "participant_sync_id", "event_sync_id",
                "recorded", "updated_at", "deleted"])

        # Pull cloud state and merge rows by sync_id. Newer updated_at wins.
        def pull(table):
            return self.api.rest(
                table, "GET", token, query=urllib.parse.urlencode({
                    "owner_id": "eq." + owner,
                    "select": "*",
                    "order": "updated_at.asc"
                })
            ) or []

        cloud_p = pull("app_participants")
        cloud_e = pull("app_events")
        cloud_a = pull("app_attendance")

        with self.db() as c:
            for row in cloud_p:
                local = c.execute(
                    "SELECT id, updated_at FROM participants WHERE sync_id=?",
                    (row["sync_id"],)
                ).fetchone()
                if not local or (row.get("updated_at") or "") >= (local[1] or ""):
                    if local:
                        c.execute("""
                            UPDATE participants SET owner_id=?, name=?, created=?,
                            updated_at=?, deleted=? WHERE id=?
                        """, (owner, row["name"], row.get("created"), row.get("updated_at"),
                              int(row.get("deleted") or 0), local[0]))
                    else:
                        c.execute("""
                            INSERT INTO participants(sync_id,owner_id,name,created,updated_at,deleted)
                            VALUES(?,?,?,?,?,?)
                        """, (row["sync_id"], owner, row["name"], row.get("created"),
                              row.get("updated_at"), int(row.get("deleted") or 0)))

            for row in cloud_e:
                local = c.execute(
                    "SELECT id, updated_at FROM events WHERE sync_id=?",
                    (row["sync_id"],)
                ).fetchone()
                if not local or (row.get("updated_at") or "") >= (local[1] or ""):
                    if local:
                        c.execute("""
                            UPDATE events SET owner_id=?, title=?, date=?,
                            updated_at=?, deleted=? WHERE id=?
                        """, (owner, row["title"], row.get("date") or "",
                              row.get("updated_at"), int(row.get("deleted") or 0), local[0]))
                    else:
                        c.execute("""
                            INSERT INTO events(sync_id,owner_id,title,date,updated_at,deleted)
                            VALUES(?,?,?,?,?,?)
                        """, (row["sync_id"], owner, row["title"], row.get("date") or "",
                              row.get("updated_at"), int(row.get("deleted") or 0)))

            for row in cloud_a:
                p = c.execute(
                    "SELECT id FROM participants WHERE sync_id=? AND owner_id=?",
                    (row["participant_sync_id"], owner)
                ).fetchone()
                e = c.execute(
                    "SELECT id FROM events WHERE sync_id=? AND owner_id=?",
                    (row["event_sync_id"], owner)
                ).fetchone()
                if not p or not e:
                    continue
                local = c.execute(
                    "SELECT id, updated_at FROM attendance WHERE sync_id=?",
                    (row["sync_id"],)
                ).fetchone()
                if not local:
                    c.execute("""
                        INSERT INTO attendance(
                            sync_id,owner_id,participant_id,event_id,
                            participant_sync_id,event_sync_id,recorded,updated_at,deleted
                        ) VALUES(?,?,?,?,?,?,?,?,?)
                    """, (row["sync_id"], owner, p[0], e[0],
                          row["participant_sync_id"], row["event_sync_id"],
                          row.get("recorded"), row.get("updated_at"),
                          int(row.get("deleted") or 0)))
        return (len(cloud_p), len(cloud_e), len(cloud_a))

    def sync_finished(self, result, error):
        self.sync_busy = False
        if error:
            self.sync_message = "Sync paused: " + error
        else:
            self.sync_message = (
                f"Synced: {result[0]} participants, {result[1]} events, "
                f"{result[2]} attendance records."
            )
        if self.sm.current == "account":
            self.go("account")
            self.refresh_account_status()

    # -------------------- Main app screens ----------------
    def home(self):
        box, c = self.page("EVENT REGISTRATION\nAND ATTENDANCE", True)
        c.add_widget(label("PIXEL EDITION • VERSION 2.0", 13, MUTED, 32, True))
        c.add_widget(label("Welcome!", 24, WHITE, 54, True))
        c.add_widget(label("Offline-first event management with optional cloud sync.", 13, MUTED, 58))
        items = [
            ("REGISTER PARTICIPANT", "register", BLUE),
            ("VIEW PARTICIPANTS", "participants", PURPLE),
            ("MANAGE EVENTS", "events", GREEN),
            ("RECORD ATTENDANCE", "attendance", ORANGE),
            ("ATTENDANCE RECORDS", "records", BLUE),
            ("SEARCH PARTICIPANT", "search", PURPLE),
            ("ACCOUNT / CLOUD SYNC", "account", GREEN),
        ]
        for title, target, color in items:
            c.add_widget(button(title, lambda _, t=target: self.go(t), color, 52))
        return box

    def register(self):
        box, c = self.page("REGISTER PARTICIPANT")
        name = field("Participant full name")
        status = label("", 13, GREEN, 52)
        c.add_widget(name)

        def save(*_):
            value = name.text.strip()
            if not value:
                self.set_status(status, "Enter a participant name.", ORANGE)
                return
            owner = self.user["id"] if self.user else None
            with self.db() as d:
                d.execute("""
                    INSERT INTO participants(name,owner_id,sync_id,updated_at)
                    VALUES(?,?,?,?)
                """, (value, owner, str(uuid.uuid4()), utc_now()))
            name.text = ""
            self.set_status(status, "Saved locally. Cloud sync will run when available.")
            self.sync_now()
        c.add_widget(button("SAVE REGISTRATION", save, GREEN))
        c.add_widget(status)
        self.footer(c)
        return box

    def participants(self):
        box, c = self.page("REGISTERED PARTICIPANTS")
        owner = self.user["id"] if self.user else None
        with self.db() as d:
            rows = d.execute("""
                SELECT id,name,created FROM participants
                WHERE owner_id IS ? AND COALESCE(deleted,0)=0 ORDER BY name
            """, (owner,)).fetchall()
        if not rows:
            c.add_widget(label("No participants registered yet.", 14, MUTED, 55))
        for pid, name, created in rows:
            c.add_widget(label(f"#{pid}  {name}\n{created or ''}", 13, WHITE, 58))
        self.footer(c)
        return box

    def events(self):
        box, c = self.page("MANAGE EVENTS")
        title = field("Event title")
        date = field("Event date (YYYY-MM-DD)")
        status = label("", 13, GREEN, 42)
        listing = GridLayout(cols=1, spacing=dp(5), size_hint_y=None)
        listing.bind(minimum_height=listing.setter("height"))
        c.add_widget(title)
        c.add_widget(date)

        def refresh():
            listing.clear_widgets()
            owner = self.user["id"] if self.user else None
            with self.db() as d:
                rows = d.execute("""
                    SELECT title,date FROM events
                    WHERE owner_id IS ? AND COALESCE(deleted,0)=0
                    ORDER BY title
                """, (owner,)).fetchall()
            for event_title, event_date in rows:
                listing.add_widget(label(
                    f"{event_title}\n{event_date or 'Date not set'}",
                    13, MUTED, 54
                ))

        def add_event(*_):
            t, dt = title.text.strip(), date.text.strip()
            if not t:
                self.set_status(status, "Enter an event title.", ORANGE)
                return
            owner = self.user["id"] if self.user else None
            with self.db() as d:
                exists = d.execute("""
                    SELECT id FROM events WHERE title=? COLLATE NOCASE
                    AND owner_id IS ?
                """, (t, owner)).fetchone()
                if exists:
                    self.set_status(status, "That event already exists.", ORANGE)
                    return
                d.execute("""
                    INSERT INTO events(title,date,owner_id,sync_id,updated_at)
                    VALUES(?,?,?,?,?)
                """, (t, dt, owner, str(uuid.uuid4()), utc_now()))
            title.text = ""
            date.text = ""
            self.set_status(status, "Event saved locally.")
            refresh()
            self.sync_now()

        c.add_widget(button("ADD EVENT", add_event, GREEN))
        c.add_widget(status)
        c.add_widget(label("SAVED EVENTS", 16, WHITE, 36, True))
        c.add_widget(listing)
        refresh()
        self.footer(c)
        return box

    def attendance(self):
        box, c = self.page("RECORD ATTENDANCE")
        person = field("Participant name")
        event = field("Event title")
        status = label("", 13, GREEN, 58)
        c.add_widget(person)
        c.add_widget(event)

        def record(*_):
            p_name, e_title = person.text.strip(), event.text.strip()
            owner = self.user["id"] if self.user else None
            if not p_name or not e_title:
                self.set_status(status, "Enter participant and event.", ORANGE)
                return
            with self.db() as d:
                p = d.execute("""
                    SELECT id,sync_id FROM participants
                    WHERE name=? COLLATE NOCASE AND owner_id IS ?
                    AND COALESCE(deleted,0)=0 ORDER BY id DESC LIMIT 1
                """, (p_name, owner)).fetchone()
                e = d.execute("""
                    SELECT id,sync_id FROM events
                    WHERE title=? COLLATE NOCASE AND owner_id IS ?
                    AND COALESCE(deleted,0)=0 LIMIT 1
                """, (e_title, owner)).fetchone()
                if not p:
                    self.set_status(status, "Participant not found. Register first.", ORANGE)
                    return
                if not e:
                    self.set_status(status, "Event not found. Add it first.", ORANGE)
                    return
                old = d.execute("""
                    SELECT id FROM attendance
                    WHERE participant_id=? AND event_id=? AND owner_id IS ?
                """, (p[0], e[0], owner)).fetchone()
                if old:
                    self.set_status(status, "Attendance already recorded.", ORANGE)
                    return
                d.execute("""
                    INSERT INTO attendance(
                        participant_id,event_id,owner_id,sync_id,
                        participant_sync_id,event_sync_id,updated_at
                    ) VALUES(?,?,?,?,?,?,?)
                """, (p[0], e[0], owner, str(uuid.uuid4()), p[1], e[1], utc_now()))
            self.set_status(status, "Attendance saved locally.")
            self.sync_now()
        c.add_widget(button("SAVE ATTENDANCE", record, GREEN))
        c.add_widget(status)
        self.footer(c)
        return box

    def records(self):
        box, c = self.page("ATTENDANCE RECORDS")
        owner = self.user["id"] if self.user else None
        with self.db() as d:
            rows = d.execute("""
                SELECT p.name,e.title,a.recorded
                FROM attendance a
                JOIN participants p ON p.id=a.participant_id
                JOIN events e ON e.id=a.event_id
                WHERE a.owner_id IS ? AND COALESCE(a.deleted,0)=0
                ORDER BY a.recorded DESC
            """, (owner,)).fetchall()
        if not rows:
            c.add_widget(label("No attendance records yet.", 14, MUTED, 55))
        for p, e, recorded in rows:
            c.add_widget(label(f"{p}\n{e}\nRecorded: {recorded}", 13, WHITE, 70))
        self.footer(c)
        return box

    def search(self):
        box, c = self.page("SEARCH PARTICIPANT")
        q = field("Type participant name")
        result = label("Search results appear here.", 13, MUTED, 100)
        c.add_widget(q)

        def find(*_):
            term = q.text.strip()
            if not term:
                result.text = "Enter a name to search."
                return
            owner = self.user["id"] if self.user else None
            with self.db() as d:
                rows = d.execute("""
                    SELECT id,name FROM participants
                    WHERE name LIKE ? AND owner_id IS ?
                    AND COALESCE(deleted,0)=0 ORDER BY name
                """, (f"%{term}%", owner)).fetchall()
            result.text = "\n".join(f"#{i} {n}" for i, n in rows) if rows else "No matching participant."
        c.add_widget(button("SEARCH", find))
        c.add_widget(result)
        self.footer(c)
        return box

    def account_page(self):
        box, c = self.page("ACCOUNT & CLOUD SYNC")
        self.account_email = label("", 14, WHITE, 42)
        self.account_sync = label("Cloud sync has not run yet.", 12, MUTED, 75)
        c.add_widget(self.account_email)
        c.add_widget(label(
            "Your records are stored locally first. Sync uploads and downloads "
            "only records belonging to the signed-in account.",
            12, MUTED, 75
        ))
        c.add_widget(button("SYNC NOW", self.sync_now, GREEN))
        c.add_widget(self.account_sync)
        c.add_widget(button("SIGN OUT", self.sign_out, ORANGE))
        c.add_widget(button("HOME", lambda *_: self.go("home"), PURPLE))
        self.refresh_account_status()
        return box

    def refresh_account_status(self):
        if hasattr(self, "account_email"):
            email = self.user.get("email", "Signed-in user") if self.user else "Not signed in"
            self.account_email.text = "Account: " + email
            self.account_sync.text = getattr(self, "sync_message", "Cloud sync ready when online.")


if __name__ == "__main__":
    EventApp().run()
