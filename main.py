"""
Facebook Chrome Multi-Instance Automation
"""

import json
import os
import time
import threading
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.common.keys import Keys
from selenium.common.exceptions import TimeoutException, NoSuchElementException


MAX_INSTANCES     = 10
DEFAULT_KEEP_OPEN = 30

PAGES = {
    "1": ("Facebook Login",    "https://www.facebook.com/login"),
    "2": ("Facebook Homepage", "https://www.facebook.com/"),
}

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR   = os.path.join(SCRIPT_DIR, "data")
ACCOUNTS_FILE = os.path.join(SCRIPT_DIR, "accounts.json")

# ── Login selectors ─────────────────────────────────────────────────────────────────
EMAIL_SELECTORS = [
    (By.ID,          "email"),
    (By.NAME,        "email"),
    (By.CSS_SELECTOR, "input[type='text'][name='email']"),
    (By.CSS_SELECTOR, "input[autocomplete='username']"),
]
PASS_SELECTORS = [
    (By.ID,          "pass"),
    (By.NAME,        "pass"),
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


# ── ChromeDriver ──────────────────────────────────────────────────────────────
_driver_path = None
_driver_lock = threading.Lock()

def get_driver_path() -> str:
    global _driver_path
    with _driver_lock:
        if _driver_path is None:
            _driver_path = ChromeDriverManager().install()
    return _driver_path


# ── Profile helpers ───────────────────────────────────────────────────────────
def create_profile_dir(profile_name: str) -> str:
    profile_dir = os.path.join(DATA_DIR, profile_name)
    os.makedirs(profile_dir, exist_ok=True)
    return profile_dir

def list_saved_profiles() -> list:
    if not os.path.isdir(DATA_DIR):
        return []
    return sorted(
        d for d in os.listdir(DATA_DIR)
        if os.path.isdir(os.path.join(DATA_DIR, d))
    )

def profile_size_kb(profile_name: str) -> float:
    p = os.path.join(DATA_DIR, profile_name)
    total = 0
    for root, _, files in os.walk(p):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except Exception:
                pass
    return total / 1024


# ── Chrome options ────────────────────────────────────────────────────────────
def build_options(profile_name: str, headless: bool = False) -> Options:
    user_data_dir = create_profile_dir(profile_name)
    options = Options()
    options.add_argument(f"--user-data-dir={user_data_dir}")
    options.add_argument(f"--profile-directory={profile_name}")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--disable-extensions")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--window-size=1280,900")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument(
        "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    )
    if headless:
        options.add_argument("--headless=new")
        options.add_argument("--disable-software-rasterizer")
        options.add_argument("--disable-setuid-sandbox")
        options.add_argument("--remote-debugging-port=0")
    return options


# ── Single instance ───────────────────────────────────────────────────────────
def run_instance(index: int, profile_name: str, url: str, page_label: str,
                 headless: bool, keep_open: int, results: dict,
                 credentials: dict = None):
    tag    = f"[Instance-{index} | {profile_name}]"
    driver = None
    try:
        print(f"{tag} Starting...")
        profile_path = create_profile_dir(profile_name)
        print(f"{tag} Profile → {profile_path}")

        options = build_options(profile_name, headless)
        service = Service(get_driver_path())
        driver  = webdriver.Chrome(service=service, options=options)
        driver.execute_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )

        if not headless:
            cols = 3
            col  = (index - 1) % cols
            row  = (index - 1) // cols
            driver.set_window_position(col * 420, row * 480)
            driver.set_window_size(1100, 800)

        print(f"{tag} Opening {page_label}...")
        driver.get(url)
        WebDriverWait(driver, 15).until(EC.url_contains("facebook.com"))

        current_url = driver.current_url
        title       = driver.title
        print(f"{tag} ✓ Loaded → {current_url}  (title: {title})")

        # ── Auto-login if credentials provided and on login page ──────────────
        if credentials and "facebook.com/login" in driver.current_url:
            _label   = tag
            _account = credentials
            _wait15  = WebDriverWait(driver, 15)

            def _do_login(drv, wait_obj) -> str:
                _email    = _account["email"]
                _password = _account["password"]
                print(f"{_label} [accounts.json] email    = {_email}")
                print(f"{_label} [accounts.json] password = {'*' * len(_password)}")

                # ── Step 1: Fill email ─────────────────────────────────────────
                print(f"{_label} Locating email field ...")
                try:
                    email_el = wait_obj.until(
                        lambda d: _find_visible(d, EMAIL_SELECTORS)
                    )
                except TimeoutException:
                    raise NoSuchElementException("Email field not found")

                print(f"{_label} Filling email ...")
                drv.execute_script(
                    "arguments[0].click(); arguments[0].select();", email_el
                )
                time.sleep(0.2)
                email_el.send_keys(Keys.CONTROL + "a")
                email_el.send_keys(Keys.DELETE)
                time.sleep(0.2)
                for char in _email:          # type character by character
                    email_el.send_keys(char)
                    time.sleep(0.03)
                time.sleep(0.3)

                # Verify — fall back to JS inject if browser mangled the value
                written = drv.execute_script("return arguments[0].value;", email_el)
                if written != _email:
                    print(f"{_label} [WARN] Email mismatch, using JS inject ...")
                    _set_field_value(drv, email_el, _email)
                    time.sleep(0.3)
                written = drv.execute_script("return arguments[0].value;", email_el)
                print(f"{_label} Email field value: {written}")

                # ── Step 2: Fill password ─────────────────────────────────────
                print(f"{_label} Locating password field ...")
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
                print(f"{_label} Filling password ...")
                for char in _password:
                    pass_el.send_keys(char)
                    time.sleep(0.03)
                time.sleep(0.4)

                written_pass = drv.execute_script("return arguments[0].value;", pass_el)
                if written_pass != _password:
                    print(f"{_label} [WARN] Password mismatch, using JS inject ...")
                    _set_field_value(drv, pass_el, _password)
                    time.sleep(0.3)
                print(f"{_label} Password filled: {'*' * len(_password)}")

                # ── Step 3: Screenshot before submit (debug) ───────────────────
                try:
                    shot = os.path.abspath(f"debug_before_submit_{index}.png")
                    drv.save_screenshot(shot)
                    print(f"{_label} Screenshot saved: {shot}")
                except Exception:
                    pass

                # ── Step 4: Click Log In button ───────────────────────────────
                print(f"{_label} Locating Log In button ...")
                submit_el = _find_visible(drv, SUBMIT_SELECTORS)
                if submit_el:
                    drv.execute_script(
                        "arguments[0].scrollIntoView(true);", submit_el
                    )
                    time.sleep(0.2)
                    drv.execute_script("arguments[0].click();", submit_el)
                    print(f"{_label} Log In button clicked.")
                else:
                    print(f"{_label} [WARN] Log In button not found, pressing Enter ...")
                    pass_el.send_keys(Keys.RETURN)

                print(f"{_label} Waiting for redirect ...")

                # ── Step 5: Wait for login form to disappear ─────────────────
                try:
                    wait_obj.until(lambda d: not _email_field_visible(d))
                except TimeoutException:
                    pass
                time.sleep(3)

                # ── Step 6: Check result URL ────────────────────────────────
                final_url = drv.current_url
                print(f"{_label} Final URL: {final_url}")

                if "checkpoint" in final_url or "two_step" in final_url:
                    return "checkpoint"
                if "login" in final_url or "signup" in final_url:
                    try:
                        err = os.path.abspath(f"debug_login_failed_{index}.png")
                        drv.save_screenshot(err)
                        print(f"{_label} Error screenshot: {err}")
                    except Exception:
                        pass
                    return "failed"
                return "ok"

            try:
                login_result = _do_login(driver, _wait15)
                if login_result == "ok":
                    print(f"{tag} ✓ Logged in → {driver.current_url}")
                elif login_result == "checkpoint":
                    print(f"{tag} ⚠ Checkpoint / 2FA required → {driver.current_url}")
                else:
                    print(f"{tag} ✗ Login failed — still on login page")
            except Exception as login_err:
                print(f"{tag} ✗ Login error: {login_err}")

        results[index] = {"status": "success", "url": driver.current_url, "profile_path": profile_path}
        time.sleep(keep_open)

    except Exception as e:
        print(f"{tag} ✗ Error: {e}")
        results[index] = {"status": "error", "error": str(e)}
    finally:
        if driver:
            try:
                driver.quit()
                print(f"{tag} Browser closed.")
            except Exception:
                pass


# ── Input helpers ─────────────────────────────────────────────────────────────
def ask_int(prompt: str, min_val: int, max_val: int, default: int) -> int:
    while True:
        raw = input(prompt).strip()
        if raw == "":
            return default
        if raw.isdigit():
            val = int(raw)
            if min_val <= val <= max_val:
                return val
            print(f"  ⚠  Enter a number between {min_val} and {max_val}.")
        else:
            print("  ⚠  Invalid input. Please enter a whole number.")

def ask_choice(prompt: str, choices: dict, default: str) -> str:
    while True:
        raw = input(prompt).strip()
        if raw == "":
            return default
        if raw in choices:
            return raw
        print(f"  ⚠  Please enter one of: {', '.join(choices.keys())}.")

def ask_yes_no(prompt: str, default: bool = False) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    raw  = input(f"{prompt} {hint}: ").strip().lower()
    if raw == "":
        return default
    return raw in ("y", "yes")


# ── Profile selection step ────────────────────────────────────────────────────
def select_profile_and_count() -> tuple:
    """
    Returns (base_profile_name, count)
    Step 1 : choose New or Existing
    Step 2a: if New  → type a name + how many windows
    Step 2b: if Existing → pick from list (one profile = one window each)
    """
    saved = list_saved_profiles()

    print("\n" + "=" * 55)
    print("  STEP 1 — Profile")
    print("=" * 55)
    print("  1. Create new profile")
    print("  2. Use existing profile(s)" + (" (none saved yet)" if not saved else f" ({len(saved)} available)"))

    mode = ask_choice("\nEnter choice (1 or 2, default 1): ", {"1", "2"}, default="1")  # type: ignore

    if mode == "1":
        # ── NEW profile ───────────────────────────────────────────────────────
        while True:
            name = input("\nNew profile name (letters, numbers, _ only): ").strip()
            if not name:
                print("  ⚠  Name cannot be empty.")
                continue
            if not all(c.isalnum() or c == "_" for c in name):
                print("  ⚠  Use only letters, numbers, and underscores.")
                continue
            if name in saved:
                print(f"  ⚠  Profile '{name}' already exists. Use option 2 to load it, or choose a different name.")
                continue
            break

        count = ask_int(
            f"\nHow many Chrome windows for '{name}'? (1–{MAX_INSTANCES}, default 1): ",
            min_val=1, max_val=MAX_INSTANCES, default=1,
        )
        # Multiple windows → auto-suffix _1, _2 …
        return name, count

    else:
        # ── EXISTING profile(s) ───────────────────────────────────────────────
        if not saved:
            print("  ⚠  No saved profiles found. Switching to new profile creation.")
            return select_profile_and_count()

        print(f"\n  Existing profiles:")
        for idx, p in enumerate(saved, 1):
            kb = profile_size_kb(p)
            print(f"    {idx:>2}. {p}  ({kb:.1f} KB)")

        # --- choose ONE profile to open (multi-window) OR pick multiple ---
        print("\n  a) Open ONE profile in multiple windows")
        print("  b) Open MULTIPLE profiles (one window each)")
        sub = ask_choice("\nEnter choice (a or b, default a): ", {"a", "b"}, default="a")  # type: ignore

        if sub == "a":
            # Single profile, N windows
            idx = ask_int(
                f"\nSelect profile number (1–{len(saved)}): ",
                min_val=1, max_val=len(saved), default=1,
            )
            chosen = saved[idx - 1]
            count  = ask_int(
                f"\nHow many Chrome windows for '{chosen}'? (1–{MAX_INSTANCES}, default 1): ",
                min_val=1, max_val=MAX_INSTANCES, default=1,
            )
            return chosen, count

        else:
            # Multiple profiles → each gets one window
            print(f"\n  Enter profile numbers separated by commas (e.g. 1,3)")
            print(f"  Or press Enter to open ALL {len(saved)} profiles.")
            while True:
                raw = input("  Your selection: ").strip()
                if raw == "":
                    selected = saved[:]
                    break
                parts = [p.strip() for p in raw.split(",")]
                if all(p.isdigit() and 1 <= int(p) <= len(saved) for p in parts):
                    selected = [saved[int(p) - 1] for p in parts]
                    break
                print(f"  ⚠  Invalid input. Enter numbers between 1 and {len(saved)}, comma-separated.")

            # Return a special sentinel: list of profile names
            return selected, None   # None = "multi-profile mode"


# ── Launch all ────────────────────────────────────────────────────────────────
def run_all_instances(profile_list: list, url: str, page_label: str,
                      headless: bool, keep_open: int):
    mode = "headless" if headless else "windowed"
    print("\n" + "=" * 55)
    print(f"  Launching {len(profile_list)} Chrome instance(s) [{mode}]")
    print(f"  Page: {page_label}")
    print(f"  Data: {DATA_DIR}")
    print("=" * 55)

    print("[→] Preparing ChromeDriver...")
    get_driver_path()
    print("[✓] ChromeDriver ready.\n")

    accounts = load_accounts()
    if accounts:
        print(f"[✓] Loaded {len(accounts)} account(s) from accounts.json")
    else:
        print("[!] No accounts.json found — browsers will open without auto-login")

    results = {}
    threads = []
    for i, profile_name in enumerate(profile_list, 1):
        creds = accounts[i - 1] if i - 1 < len(accounts) else None
        t = threading.Thread(
            target=run_instance,
            args=(i, profile_name, url, page_label, headless, keep_open, results),
            kwargs={"credentials": creds},
            daemon=True,
        )
        threads.append(t)

    for t in threads:
        t.start()
        time.sleep(0.5)

    for t in threads:
        t.join()

    print("\n" + "=" * 55)
    print("  Summary")
    print("=" * 55)
    ok   = sum(1 for r in results.values() if r["status"] == "success")
    fail = len(profile_list) - ok
    print(f"  ✓ Success : {ok}   ✗ Failed : {fail}")
    for i, r in sorted(results.items()):
        icon   = "✓" if r["status"] == "success" else "✗"
        detail = r.get("url", r.get("error", ""))
        print(f"    {icon} Instance-{i}: {detail}")
    print(f"\n  Profiles saved in: {DATA_DIR}")
    print("=" * 55)


# ── Interactive prompt ────────────────────────────────────────────────────────
def interactive_prompt():
    print("=" * 55)
    print("  Facebook Chrome Multi-Instance Launcher")
    print("=" * 55)
    print(f"  Data folder: {DATA_DIR}")

    # ── STEP 1: Profile ───────────────────────────────────────────────────────
    result, count = select_profile_and_count()

    # Build final profile list
    if count is None:
        # multi-profile mode (list of names returned)
        profile_list = result
        count        = len(profile_list)
    elif isinstance(result, list):
        profile_list = result
    else:
        # single base name + count → suffix _1 _2 …
        base = result
        if count == 1:
            profile_list = [base]
        else:
            profile_list = [f"{base}_{i}" for i in range(1, count + 1)]

    # ── STEP 2: Page ──────────────────────────────────────────────────────────
    print("\n" + "=" * 55)
    print("  STEP 2 — Page to open")
    print("=" * 55)
    for key, (label, url) in PAGES.items():
        print(f"  {key}. {label:20s}  ({url})")

    page_key = ask_choice("\nEnter choice (1 or 2, default 1): ", PAGES, default="1")
    page_label, target_url = PAGES[page_key]

    # ── STEP 3: Keep-open & headless ─────────────────────────────────────────
    print("\n" + "=" * 55)
    print("  STEP 3 — Options")
    print("=" * 55)
    keep_open = ask_int(
        f"Seconds to keep each browser open (1–3600, default {DEFAULT_KEEP_OPEN}): ",
        min_val=1, max_val=3600, default=DEFAULT_KEEP_OPEN,
    )
    headless = ask_yes_no("Run headless (no visible windows)?", default=False)

    # ── Confirm ───────────────────────────────────────────────────────────────
    print("\n" + "-" * 55)
    print(f"  Page        : {page_label}  ({target_url})")
    print(f"  Windows     : {count}")
    print(f"  Profiles    :")
    for p in profile_list:
        print(f"               • {p}")
    print(f"  Keep open   : {keep_open}s")
    print(f"  Headless    : {'Yes (background)' if headless else 'No (visible)'}")
    print("-" * 55)

    go = ask_yes_no("\nLaunch now?", default=True)
    if not go:
        print("Cancelled.")
        return

    run_all_instances(
        profile_list=profile_list,
        url=target_url,
        page_label=page_label,
        headless=headless,
        keep_open=keep_open,
    )


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    try:
        interactive_prompt()
    except KeyboardInterrupt:
        print("\n[!] Interrupted.")