"""
Facebook Chrome Launcher — Desktop UI (Tkinter)
Dark modern interface for managing Chrome profiles and launching Facebook.
"""

import json
import os
import time
import threading
import tkinter as tk
from tkinter import ttk, messagebox, font
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.common.keys import Keys
from selenium.common.exceptions import TimeoutException, NoSuchElementException

# ── Constants ─────────────────────────────────────────────────────────────────
MAX_INSTANCES  = 10
SCRIPT_DIR     = os.path.dirname(os.path.abspath(__file__))
DATA_DIR       = os.path.join(SCRIPT_DIR, "data")
ACCOUNTS_FILE  = os.path.join(SCRIPT_DIR, "accounts.json")

# ── Login selectors ─────────────────────────────────────────────────────────────────
EMAIL_SELECTORS = [
    (By.ID,           "email"),
    (By.NAME,         "email"),
    (By.CSS_SELECTOR, "input[type='text'][name='email']"),
    (By.CSS_SELECTOR, "input[autocomplete='username']"),
]
PASS_SELECTORS = [
    (By.ID,           "pass"),
    (By.NAME,         "pass"),
    (By.CSS_SELECTOR, "input[type='password']"),
    (By.CSS_SELECTOR, "input[autocomplete='current-password']"),
]
SUBMIT_SELECTORS = [
    (By.NAME,         "login"),
    (By.CSS_SELECTOR, "button[type='submit']"),
    (By.CSS_SELECTOR, "[data-testid='royal_login_button']"),
    (By.XPATH,        "//button[.//span[contains(text(),'Log')]]"),
]

def _find_visible(drv, selectors):
    """Return first visible+enabled element matching any selector, else None."""
    for by, val in selectors:
        try:
            el = drv.find_element(by, val)
            if el.is_displayed() and el.is_enabled():
                return el
        except Exception:
            pass
    return None

def _set_field_value(drv, el, value: str):
    """Force-set input value via React's native setter and fire DOM events."""
    drv.execute_script("""
        var el  = arguments[0];
        var val = arguments[1];
        var setter = Object.getOwnPropertyDescriptor(
            window.HTMLInputElement.prototype, 'value').set;
        setter.call(el, val);
        el.dispatchEvent(new Event('input',  {bubbles: true}));
        el.dispatchEvent(new Event('change', {bubbles: true}));
    """, el, value)

def _email_field_visible(drv):
    """Return True if the email login field is still visible on the page."""
    return _find_visible(drv, EMAIL_SELECTORS) is not None


PAGES = {
    "Facebook Login":    "https://www.facebook.com/login",
    "Facebook Homepage": "https://www.facebook.com/",
}

# ── Colours ───────────────────────────────────────────────────────────────────
BG       = "#0f1117"
PANEL    = "#1a1d27"
CARD     = "#22263a"
ACCENT   = "#4f6ef7"
ACCENT2  = "#7c5cbf"
SUCCESS  = "#2ecc71"
ERROR    = "#e74c3c"
WARN     = "#f39c12"
FG       = "#e8eaf0"
FG2      = "#8b90a8"
BORDER   = "#2e3248"
BTN_FG   = "#ffffff"
INPUT_BG = "#1e2136"

# ── Accounts ─────────────────────────────────────────────────────────────────
def load_accounts() -> list:
    """Load credentials list from accounts.json. Returns [] if file missing."""
    if not os.path.isfile(ACCOUNTS_FILE):
        return []
    try:
        with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


# ── ChromeDriver (shared) ─────────────────────────────────────────────────────
_driver_path = None
_driver_lock = threading.Lock()

def get_driver_path():
    global _driver_path
    with _driver_lock:
        if _driver_path is None:
            _driver_path = ChromeDriverManager().install()
    return _driver_path

# ── Profile helpers ───────────────────────────────────────────────────────────
def create_profile_dir(name):
    p = os.path.join(DATA_DIR, name)
    os.makedirs(p, exist_ok=True)
    return p

def list_profiles():
    if not os.path.isdir(DATA_DIR):
        return []
    return sorted(d for d in os.listdir(DATA_DIR) if os.path.isdir(os.path.join(DATA_DIR, d)))

def profile_size_kb(name):
    total = 0
    for root, _, files in os.walk(os.path.join(DATA_DIR, name)):
        for f in files:
            try: total += os.path.getsize(os.path.join(root, f))
            except: pass
    return total / 1024

# ── Chrome ────────────────────────────────────────────────────────────────────
def build_options(profile_name, headless=False):
    user_data_dir = create_profile_dir(profile_name)
    o = Options()
    o.add_argument(f"--user-data-dir={user_data_dir}")
    o.add_argument(f"--profile-directory={profile_name}")
    o.add_argument("--no-sandbox")
    o.add_argument("--disable-dev-shm-usage")
    o.add_argument("--disable-gpu")
    o.add_argument("--disable-extensions")
    o.add_argument("--disable-blink-features=AutomationControlled")
    o.add_argument("--window-size=1280,900")
    o.add_experimental_option("excludeSwitches", ["enable-automation"])
    o.add_experimental_option("useAutomationExtension", False)
    o.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
    if headless:
        o.add_argument("--headless=new")
        o.add_argument("--disable-software-rasterizer")
        o.add_argument("--remote-debugging-port=0")
    return o

def run_instance(index, profile_name, url, headless, keep_open, log_fn, results,
                 credentials=None):
    tag = f"[#{index} {profile_name}]"
    driver = None
    try:
        log_fn(f"{tag} Starting...", "info")
        create_profile_dir(profile_name)
        opts    = build_options(profile_name, headless)
        service = Service(get_driver_path())
        driver  = webdriver.Chrome(service=service, options=opts)
        driver.execute_script("Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")
        if not headless:
            cols = 3
            col  = (index - 1) % cols
            row  = (index - 1) // cols
            driver.set_window_position(col * 420, row * 480)
            driver.set_window_size(1100, 800)
        driver.get(url)
        WebDriverWait(driver, 15).until(EC.url_contains("facebook.com"))
        cur = driver.current_url
        log_fn(f"{tag} ✓ Loaded → {cur}", "success")

        # ── Auto-login if credentials provided and on login page ──────────────
        if credentials and "facebook.com/login" in driver.current_url:
            _label   = tag
            _account = credentials
            _wait15  = WebDriverWait(driver, 15)

            def _do_login(drv, wait_obj) -> str:
                _email    = _account["email"]
                _password = _account["password"]
                log_fn(f"{_label} [accounts.json] email    = {_email}", "info")
                log_fn(f"{_label} [accounts.json] password = {'*' * len(_password)}", "dim")

                # ── Step 1: Fill email ─────────────────────────────────────────
                log_fn(f"{_label} Locating email field ...", "dim")
                try:
                    email_el = wait_obj.until(
                        lambda d: _find_visible(d, EMAIL_SELECTORS)
                    )
                except TimeoutException:
                    raise NoSuchElementException("Email field not found")

                log_fn(f"{_label} Filling email ...", "dim")
                drv.execute_script(
                    "arguments[0].click(); arguments[0].select();", email_el
                )
                time.sleep(0.2)
                email_el.send_keys(Keys.CONTROL + "a")
                email_el.send_keys(Keys.DELETE)
                time.sleep(0.2)
                for char in _email:
                    email_el.send_keys(char)
                    time.sleep(0.03)
                time.sleep(0.3)

                written = drv.execute_script("return arguments[0].value;", email_el)
                if written != _email:
                    log_fn(f"{_label} [WARN] Email mismatch, using JS inject ...", "warn")
                    _set_field_value(drv, email_el, _email)
                    time.sleep(0.3)
                written = drv.execute_script("return arguments[0].value;", email_el)
                log_fn(f"{_label} Email field value: {written}", "dim")

                # ── Step 2: Fill password ─────────────────────────────────────
                log_fn(f"{_label} Locating password field ...", "dim")
                try:
                    pass_el = wait_obj.until(
                        lambda d: _find_visible(d, PASS_SELECTORS)
                    )
                except TimeoutException:
                    raise NoSuchElementException("Password field not found")

                drv.execute_script(
                    "arguments[0].click(); arguments[0].select();", pass_el
                )
                time.sleep(0.2)
                pass_el.send_keys(Keys.CONTROL + "a")
                pass_el.send_keys(Keys.DELETE)
                time.sleep(0.2)
                log_fn(f"{_label} Filling password ...", "dim")
                for char in _password:
                    pass_el.send_keys(char)
                    time.sleep(0.03)
                time.sleep(0.4)

                written_pass = drv.execute_script("return arguments[0].value;", pass_el)
                if written_pass != _password:
                    log_fn(f"{_label} [WARN] Password mismatch, using JS inject ...", "warn")
                    _set_field_value(drv, pass_el, _password)
                    time.sleep(0.3)
                log_fn(f"{_label} Password filled: {'*' * len(_password)}", "dim")

                # ── Step 3: Screenshot before submit (debug) ───────────────────
                try:
                    shot = os.path.abspath(f"debug_before_submit_{index}.png")
                    drv.save_screenshot(shot)
                    log_fn(f"{_label} Screenshot saved: {shot}", "dim")
                except Exception:
                    pass

                # ── Step 4: Click Log In button ───────────────────────────────
                log_fn(f"{_label} Locating Log In button ...", "dim")
                submit_el = _find_visible(drv, SUBMIT_SELECTORS)
                if submit_el:
                    drv.execute_script(
                        "arguments[0].scrollIntoView(true);", submit_el
                    )
                    time.sleep(0.2)
                    drv.execute_script("arguments[0].click();", submit_el)
                    log_fn(f"{_label} Log In button clicked.", "dim")
                else:
                    log_fn(f"{_label} [WARN] Log In button not found, pressing Enter ...", "warn")
                    pass_el.send_keys(Keys.RETURN)

                log_fn(f"{_label} Waiting for redirect ...", "dim")

                # ── Step 5: Wait for login form to disappear ─────────────────
                try:
                    wait_obj.until(lambda d: not _email_field_visible(d))
                except TimeoutException:
                    pass
                time.sleep(3)

                # ── Step 6: Check result URL ────────────────────────────────
                final_url = drv.current_url
                log_fn(f"{_label} Final URL: {final_url}", "dim")

                if "checkpoint" in final_url or "two_step" in final_url:
                    return "checkpoint"
                if "login" in final_url or "signup" in final_url:
                    try:
                        err = os.path.abspath(f"debug_login_failed_{index}.png")
                        drv.save_screenshot(err)
                        log_fn(f"{_label} Error screenshot: {err}", "warn")
                    except Exception:
                        pass
                    return "failed"
                return "ok"

            try:
                login_result = _do_login(driver, _wait15)
                if login_result == "ok":
                    log_fn(f"{tag} ✓ Logged in → {driver.current_url}", "success")
                elif login_result == "checkpoint":
                    log_fn(f"{tag} ⚠ Checkpoint / 2FA required → {driver.current_url}", "warn")
                else:
                    log_fn(f"{tag} ✗ Login failed — still on login page", "error")
            except Exception as login_err:
                log_fn(f"{tag} ✗ Login error: {login_err}", "error")

        results[index] = {"status": "success", "url": driver.current_url}
        time.sleep(keep_open)
    except Exception as e:
        log_fn(f"{tag} ✗ {e}", "error")
        results[index] = {"status": "error", "error": str(e)}
    finally:
        if driver:
            try: driver.quit()
            except: pass
            log_fn(f"{tag} Browser closed.", "dim")


# ═══════════════════════════════════════════════════════════════════════════════
#  UI
# ═══════════════════════════════════════════════════════════════════════════════
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Facebook Chrome Launcher")
        self.geometry("960x700")
        self.minsize(860, 620)
        self.configure(bg=BG)
        self.resizable(True, True)

        # State
        self.selected_profiles = []   # final list to launch
        self.profile_mode      = tk.StringVar(value="new")   # "new" | "existing"
        self.page_var          = tk.StringVar(value="Facebook Login")
        self.count_var         = tk.IntVar(value=1)
        self.keepopen_var      = tk.IntVar(value=30)
        self.headless_var      = tk.BooleanVar(value=False)
        self.new_profile_var   = tk.StringVar()
        self.running           = False

        self._build_ui()
        self._refresh_profiles()

    # ── Layout ────────────────────────────────────────────────────────────────
    def _build_ui(self):
        # ── Header ────────────────────────────────────────────────────────────
        hdr = tk.Frame(self, bg=PANEL, pady=14)
        hdr.pack(fill="x")
        tk.Label(hdr, text="⬡  Facebook Chrome Launcher", font=("Consolas", 15, "bold"),
                 bg=PANEL, fg=ACCENT).pack(side="left", padx=22)
        tk.Label(hdr, text=f"data → {DATA_DIR}", font=("Consolas", 8),
                 bg=PANEL, fg=FG2).pack(side="right", padx=22)

        # ── Body ──────────────────────────────────────────────────────────────
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=18, pady=14)
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        # Left panel
        left = tk.Frame(body, bg=PANEL, bd=0, highlightthickness=1,
                        highlightbackground=BORDER)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        self._build_left(left)

        # Right panel
        right = tk.Frame(body, bg=BG)
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)
        self._build_config(right)
        self._build_log(right)

    # ── Left: Profile panel ───────────────────────────────────────────────────
    def _build_left(self, parent):
        tk.Label(parent, text="PROFILES", font=("Consolas", 9, "bold"),
                 bg=PANEL, fg=ACCENT).pack(anchor="w", padx=16, pady=(16, 4))

        # Mode toggle
        mode_frame = tk.Frame(parent, bg=PANEL)
        mode_frame.pack(fill="x", padx=16, pady=(0, 10))

        self._tab_new = self._tab_btn(mode_frame, "＋ New", "new")
        self._tab_existing = self._tab_btn(mode_frame, "☰ Existing", "existing")
        self._tab_new.pack(side="left", expand=True, fill="x", padx=(0, 4))
        self._tab_existing.pack(side="left", expand=True, fill="x")

        # New profile frame
        self.frame_new = tk.Frame(parent, bg=PANEL)
        tk.Label(self.frame_new, text="Profile name:", font=("Consolas", 9),
                 bg=PANEL, fg=FG2).pack(anchor="w", padx=4, pady=(0, 3))
        self.entry_name = tk.Entry(self.frame_new, textvariable=self.new_profile_var,
                                   bg=INPUT_BG, fg=FG, insertbackground=FG,
                                   relief="flat", font=("Consolas", 10), bd=6)
        self.entry_name.pack(fill="x", padx=4)

        tk.Label(self.frame_new, text="Windows (1–10):", font=("Consolas", 9),
                 bg=PANEL, fg=FG2).pack(anchor="w", padx=4, pady=(10, 3))
        spin_frame = tk.Frame(self.frame_new, bg=PANEL)
        spin_frame.pack(fill="x", padx=4)
        tk.Button(spin_frame, text="−", command=self._dec_count,
                  bg=CARD, fg=FG, relief="flat", font=("Consolas", 12),
                  width=3, cursor="hand2").pack(side="left")
        self.lbl_count = tk.Label(spin_frame, textvariable=self.count_var,
                                   bg=INPUT_BG, fg=FG, font=("Consolas", 12),
                                   width=5, relief="flat")
        self.lbl_count.pack(side="left", padx=4)
        tk.Button(spin_frame, text="＋", command=self._inc_count,
                  bg=CARD, fg=FG, relief="flat", font=("Consolas", 12),
                  width=3, cursor="hand2").pack(side="left")

        # Existing profile frame
        self.frame_existing = tk.Frame(parent, bg=PANEL)
        tk.Label(self.frame_existing, text="Select profiles:", font=("Consolas", 9),
                 bg=PANEL, fg=FG2).pack(anchor="w", padx=4, pady=(0, 4))

        list_outer = tk.Frame(self.frame_existing, bg=BORDER, bd=1)
        list_outer.pack(fill="both", expand=True, padx=4)
        scrollbar = tk.Scrollbar(list_outer, bg=PANEL, troughcolor=CARD,
                                  relief="flat", width=8)
        self.profile_listbox = tk.Listbox(
            list_outer, bg=INPUT_BG, fg=FG, selectbackground=ACCENT,
            selectforeground="#fff", font=("Consolas", 10), bd=0,
            relief="flat", highlightthickness=0, activestyle="none",
            selectmode="extended", exportselection=False,
            yscrollcommand=scrollbar.set
        )
        scrollbar.config(command=self.profile_listbox.yview)
        self.profile_listbox.pack(side="left", fill="both", expand=True, padx=6, pady=6)
        scrollbar.pack(side="right", fill="y", pady=6)

        tk.Label(self.frame_existing, text="(Ctrl+Click for multiple)",
                 font=("Consolas", 8), bg=PANEL, fg=FG2).pack(anchor="w", padx=4, pady=(4, 0))

        btn_row = tk.Frame(self.frame_existing, bg=PANEL)
        btn_row.pack(fill="x", padx=4, pady=(6, 0))
        tk.Button(btn_row, text="⟳ Refresh", command=self._refresh_profiles,
                  bg=CARD, fg=FG2, relief="flat", font=("Consolas", 9),
                  cursor="hand2", pady=4).pack(side="left", expand=True, fill="x", padx=(0, 4))
        tk.Button(btn_row, text="🗑 Delete", command=self._delete_profile,
                  bg=CARD, fg=ERROR, relief="flat", font=("Consolas", 9),
                  cursor="hand2", pady=4).pack(side="left", expand=True, fill="x")

        # Show correct frame
        self.frame_new.pack(fill="both", expand=True, padx=12, pady=4)
        self._set_mode("new")

    def _tab_btn(self, parent, text, mode):
        btn = tk.Button(parent, text=text, relief="flat", font=("Consolas", 9),
                        cursor="hand2", pady=6,
                        command=lambda m=mode: self._set_mode(m))
        return btn

    def _set_mode(self, mode):
        self.profile_mode.set(mode)
        if mode == "new":
            self._tab_new.configure(bg=ACCENT, fg=BTN_FG)
            self._tab_existing.configure(bg=CARD, fg=FG2)
            self.frame_existing.pack_forget()
            self.frame_new.pack(fill="both", expand=True, padx=12, pady=4)
        else:
            self._tab_existing.configure(bg=ACCENT, fg=BTN_FG)
            self._tab_new.configure(bg=CARD, fg=FG2)
            self.frame_new.pack_forget()
            self.frame_existing.pack(fill="both", expand=True, padx=12, pady=4)
            self._refresh_profiles()

    def _refresh_profiles(self):
        self.profile_listbox.delete(0, "end")
        for p in list_profiles():
            kb = profile_size_kb(p)
            self.profile_listbox.insert("end", f"  {p}  ({kb:.0f} KB)")

    def _delete_profile(self):
        sel = self.profile_listbox.curselection()
        if not sel:
            messagebox.showwarning("No selection", "Please select a profile to delete.")
            return
        profiles = list_profiles()
        names = [profiles[i] for i in sel]
        if not messagebox.askyesno("Delete", f"Delete profile(s): {', '.join(names)}?"):
            return
        import shutil
        for name in names:
            shutil.rmtree(os.path.join(DATA_DIR, name), ignore_errors=True)
        self._refresh_profiles()
        self._log(f"Deleted: {', '.join(names)}", "warn")

    def _inc_count(self):
        v = self.count_var.get()
        if v < MAX_INSTANCES:
            self.count_var.set(v + 1)

    def _dec_count(self):
        v = self.count_var.get()
        if v > 1:
            self.count_var.set(v - 1)

    # ── Right top: Config ─────────────────────────────────────────────────────
    def _build_config(self, parent):
        cfg = tk.Frame(parent, bg=CARD, bd=0, highlightthickness=1,
                       highlightbackground=BORDER)
        cfg.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        cfg.columnconfigure((0, 1, 2, 3), weight=1)

        # Page
        tk.Label(cfg, text="PAGE", font=("Consolas", 8, "bold"),
                 bg=CARD, fg=ACCENT).grid(row=0, column=0, columnspan=2,
                                           sticky="w", padx=16, pady=(14, 4))
        self.page_btns = {}
        for col, page in enumerate(PAGES):
            btn = tk.Button(cfg, text=page, relief="flat", font=("Consolas", 9),
                            cursor="hand2", pady=7, padx=10,
                            command=lambda p=page: self._set_page(p))
            btn.grid(row=1, column=col, padx=(16 if col == 0 else 4, 16 if col == 1 else 4),
                     pady=(0, 12), sticky="ew")
            self.page_btns[page] = btn
        self._set_page("Facebook Login")

        # Keep open
        tk.Label(cfg, text="KEEP OPEN (sec)", font=("Consolas", 8, "bold"),
                 bg=CARD, fg=ACCENT).grid(row=0, column=2, sticky="w", padx=16, pady=(14, 4))
        keep_frame = tk.Frame(cfg, bg=CARD)
        keep_frame.grid(row=1, column=2, padx=16, pady=(0, 12), sticky="w")
        tk.Button(keep_frame, text="−", command=self._dec_keep,
                  bg=PANEL, fg=FG, relief="flat", font=("Consolas", 11),
                  width=2, cursor="hand2").pack(side="left")
        self.keep_entry = tk.Entry(keep_frame, textvariable=self.keepopen_var,
                                    bg=INPUT_BG, fg=FG, insertbackground=FG,
                                    font=("Consolas", 11), width=6, relief="flat",
                                    justify="center", bd=4)
        self.keep_entry.pack(side="left", padx=4)
        tk.Button(keep_frame, text="＋", command=self._inc_keep,
                  bg=PANEL, fg=FG, relief="flat", font=("Consolas", 11),
                  width=2, cursor="hand2").pack(side="left")

        # Headless
        tk.Label(cfg, text="HEADLESS", font=("Consolas", 8, "bold"),
                 bg=CARD, fg=ACCENT).grid(row=0, column=3, sticky="w", padx=16, pady=(14, 4))
        self.headless_toggle = tk.Button(cfg, text="OFF", relief="flat",
                                          font=("Consolas", 10, "bold"),
                                          bg=CARD, fg=FG2, cursor="hand2",
                                          width=8, pady=7,
                                          command=self._toggle_headless)
        self.headless_toggle.grid(row=1, column=3, padx=16, pady=(0, 12), sticky="w")

    def _set_page(self, page):
        self.page_var.set(page)
        for p, btn in self.page_btns.items():
            if p == page:
                btn.configure(bg=ACCENT, fg=BTN_FG)
            else:
                btn.configure(bg=PANEL, fg=FG2)

    def _inc_keep(self):
        v = self.keepopen_var.get()
        self.keepopen_var.set(min(v + 10, 3600))

    def _dec_keep(self):
        v = self.keepopen_var.get()
        self.keepopen_var.set(max(v - 10, 5))

    def _toggle_headless(self):
        val = not self.headless_var.get()
        self.headless_var.set(val)
        if val:
            self.headless_toggle.configure(text="ON", bg=ACCENT2, fg=BTN_FG)
        else:
            self.headless_toggle.configure(text="OFF", bg=CARD, fg=FG2)

    # ── Right bottom: Log + Launch ────────────────────────────────────────────
    def _build_log(self, parent):
        log_frame = tk.Frame(parent, bg=PANEL, bd=0, highlightthickness=1,
                             highlightbackground=BORDER)
        log_frame.grid(row=1, column=0, sticky="nsew")
        log_frame.rowconfigure(0, weight=1)
        log_frame.columnconfigure(0, weight=1)

        hdr = tk.Frame(log_frame, bg=PANEL)
        hdr.pack(fill="x", padx=12, pady=(10, 4))
        tk.Label(hdr, text="ACTIVITY LOG", font=("Consolas", 8, "bold"),
                 bg=PANEL, fg=ACCENT).pack(side="left")
        tk.Button(hdr, text="Clear", command=self._clear_log,
                  bg=CARD, fg=FG2, relief="flat", font=("Consolas", 8),
                  cursor="hand2", pady=2, padx=8).pack(side="right")

        self.log_text = tk.Text(log_frame, bg=BG, fg=FG, font=("Consolas", 9),
                                 relief="flat", bd=0, wrap="word",
                                 state="disabled", highlightthickness=0)
        self.log_text.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        self.log_text.tag_configure("success", foreground=SUCCESS)
        self.log_text.tag_configure("error",   foreground=ERROR)
        self.log_text.tag_configure("warn",    foreground=WARN)
        self.log_text.tag_configure("info",    foreground=FG)
        self.log_text.tag_configure("dim",     foreground=FG2)
        self.log_text.tag_configure("accent",  foreground=ACCENT)

        # Launch button
        self.launch_btn = tk.Button(
            log_frame, text="🚀  LAUNCH", command=self._on_launch,
            bg=ACCENT, fg=BTN_FG, relief="flat", font=("Consolas", 12, "bold"),
            cursor="hand2", pady=13, activebackground=ACCENT2, activeforeground=BTN_FG
        )
        self.launch_btn.pack(fill="x", padx=12, pady=(0, 12))

    # ── Log helpers ───────────────────────────────────────────────────────────
    def _log(self, msg, tag="info"):
        def _do():
            self.log_text.configure(state="normal")
            self.log_text.insert("end", msg + "\n", tag)
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
        self.after(0, _do)

    def _clear_log(self):
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    # ── Validation & Launch ───────────────────────────────────────────────────
    def _build_profile_list(self):
        """Returns list of profile names to launch, or None on error."""
        mode = self.profile_mode.get()
        if mode == "new":
            name = self.new_profile_var.get().strip()
            if not name:
                messagebox.showerror("Error", "Please enter a profile name.")
                return None
            if not all(c.isalnum() or c == "_" for c in name):
                messagebox.showerror("Error", "Profile name: letters, numbers, _ only.")
                return None
            count = self.count_var.get()
            if count == 1:
                return [name]
            return [f"{name}_{i}" for i in range(1, count + 1)]
        else:
            sel = self.profile_listbox.curselection()
            if not sel:
                messagebox.showerror("Error", "Please select at least one profile.")
                return None
            profiles = list_profiles()
            return [profiles[i] for i in sel]

    def _on_launch(self):
        if self.running:
            messagebox.showinfo("Running", "Already running. Please wait.")
            return

        profile_list = self._build_profile_list()
        if not profile_list:
            return

        page  = self.page_var.get()
        url   = PAGES[page]
        keep  = self.keepopen_var.get()
        hl    = self.headless_var.get()

        if keep < 1 or keep > 3600:
            messagebox.showerror("Error", "Keep open must be between 1 and 3600 seconds.")
            return

        self.running = True
        self.launch_btn.configure(text="⏳  Running...", bg="#333755", state="disabled")
        self._clear_log()
        self._log(f"Launching {len(profile_list)} instance(s) → {page}", "accent")
        self._log(f"Mode: {'headless' if hl else 'windowed'}  |  Keep open: {keep}s", "dim")
        self._log("─" * 50, "dim")

        threading.Thread(target=self._run_all,
                         args=(profile_list, url, page, keep, hl),
                         daemon=True).start()

    def _run_all(self, profile_list, url, page, keep, headless):
        try:
            self._log("Preparing ChromeDriver...", "dim")
            get_driver_path()
            self._log("ChromeDriver ready.", "dim")
            self._log("─" * 50, "dim")

            results  = {}
            threads  = []
            accounts = load_accounts()
            for i, name in enumerate(profile_list, 1):
                creds = accounts[i - 1] if i - 1 < len(accounts) else None
                t = threading.Thread(
                    target=run_instance,
                    args=(i, name, url, headless, keep, self._log, results),
                    kwargs={"credentials": creds},
                    daemon=True
                )
                threads.append(t)

            for t in threads:
                t.start()
                time.sleep(0.5)

            for t in threads:
                t.join()

            ok   = sum(1 for r in results.values() if r["status"] == "success")
            fail = len(profile_list) - ok
            self._log("─" * 50, "dim")
            self._log(f"Done — ✓ {ok} success  ✗ {fail} failed", "success" if fail == 0 else "warn")

        except Exception as e:
            self._log(f"Fatal error: {e}", "error")

        finally:
            self.running = False
            self.after(0, lambda: self.launch_btn.configure(
                text="🚀  LAUNCH", bg=ACCENT, state="normal"))


# ── Main ──────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    os.makedirs(DATA_DIR, exist_ok=True)
    app = App()
    app.mainloop()