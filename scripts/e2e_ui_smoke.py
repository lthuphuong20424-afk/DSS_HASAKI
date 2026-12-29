"""Headless Chromium UI smoke test via raw CDP (no Playwright package required).

Runs backend on port 8000 against hasaki_dss_test and frontend `vite preview`
on port 5173 (built dist). Exercises real browser flows for CAT / MKT / ADMIN.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import httpx
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]


def _find_browser() -> Path:
    env_path = os.environ.get("CHROME_PATH")
    candidates = [env_path] if env_path else []
    candidates += [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
        shutil.which("msedge"),
    ]
    for c in candidates:
        if c and Path(c).exists():
            return Path(c)
    raise RuntimeError("Không tìm thấy Chrome/Edge/Chromium. Đặt biến môi trường CHROME_PATH.")


CHROME = _find_browser()
CDP_PORT = 9223
APP_URL = "http://localhost:5173"
API_URL = "http://localhost:8000"

LOG_LINES: list[str] = []
FAILURES: list[str] = []
CONSOLE_ERRORS: list[str] = []
PAGE_EXCEPTIONS: list[str] = []


def log(msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    LOG_LINES.append(line)
    print(line, flush=True)


def check(cond: bool, label: str) -> bool:
    if cond:
        log(f"PASS  {label}")
    else:
        log(f"FAIL  {label}")
        FAILURES.append(label)
    return cond


def test_db_url() -> str:
    env_path = ROOT / ".env"
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("DATABASE_URL="):
            val = line.split("=", 1)[1].strip().strip('"')
            url = val.replace("/hasaki_dss?", "/hasaki_dss_test?").replace("/hasaki_dss", "/hasaki_dss_test")
            if "hasaki_dss_test" not in url:
                raise RuntimeError("Could not switch DATABASE_URL to hasaki_dss_test")
            return url
    raise RuntimeError("DATABASE_URL not found in .env")


def _env_value(key: str, default: str) -> str:
    if os.environ.get(key):
        return os.environ[key]
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            t = line.strip()
            if t.startswith(f"{key}="):
                return t.split("=", 1)[1].strip().strip('"').strip("'") or default
    return default


SEED_CAT_PASSWORD = _env_value("SEED_CAT_PASSWORD", "Hasaki@123")
SEED_MKT_PASSWORD = _env_value("SEED_MKT_PASSWORD", "Hasaki@123")
SEED_ADMIN_PASSWORD = _env_value("SEED_ADMIN_PASSWORD", "Admin@123")


def wait_http(url: str, timeout: float = 60.0) -> None:
    deadline = time.time() + timeout
    last_err = None
    with httpx.Client(trust_env=False, timeout=3) as c:
        while time.time() < deadline:
            try:
                r = c.get(url)
                if r.status_code < 500:
                    return
            except Exception as exc:  # noqa: BLE001
                last_err = exc
            time.sleep(0.5)
    raise RuntimeError(f"Service not ready: {url} ({last_err})")


class CDP:
    def __init__(self, ws_url: str):
        self.ws = connect(ws_url, max_size=20_000_000, open_timeout=20, legacy=True)
        self.next_id = 0

    def send(self, method: str, params: dict | None = None):
        self.next_id += 1
        mid = self.next_id
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            raw = self.ws.recv(timeout=60)
            msg = json.loads(raw)
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method} error: {msg['error']}")
                return msg.get("result", {})
            self._maybe_event(msg)

    def _maybe_event(self, msg: dict) -> None:
        method = msg.get("method")
        if method == "Runtime.exceptionThrown":
            d = msg["params"].get("exceptionDetails", {})
            text = d.get("exception", {}).get("description") or d.get("text") or "unknown exception"
            PAGE_EXCEPTIONS.append(str(text)[:500])
        elif method == "Runtime.consoleAPICalled" and msg["params"].get("type") == "error":
            args = " ".join(str(a.get("value", a.get("description", ""))) for a in msg["params"].get("args", []))
            CONSOLE_ERRORS.append(args[:500])

    def pump(self, seconds: float) -> None:
        deadline = time.time() + seconds
        while time.time() < deadline:
            try:
                raw = self.ws.recv(timeout=0.2)
            except TimeoutError:
                continue
            except Exception:
                break
            self._maybe_event(json.loads(raw))

    def js(self, expression: str):
        res = self.send(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True, "awaitPromise": True, "userGesture": True},
        )
        if "exceptionDetails" in res:
            raise RuntimeError(f"JS exception: {res['exceptionDetails'].get('exception', {}).get('description')}")
        return res.get("result", {}).get("value")

    def wait_js(self, expression: str, timeout: float = 25.0, label: str = ""):
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                v = self.js(expression)
                if v:
                    return v
            except Exception:
                pass
            try:
                self.pump(0.25)
            except Exception:
                time.sleep(0.25)
        return False

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:
            pass


JS_HELPERS = r"""
window.__e2e = {
  text() { return document.body.innerText; },
  clickText(text, tag) {
    const els = Array.from(document.querySelectorAll(tag || 'button'));
    const el = els.find(e => (e.innerText || '').replace(/\s+/g, ' ').trim().includes(text));
    if (!el) return false;
    el.click();
    return true;
  },
  clickExact(text, tag) {
    const els = Array.from(document.querySelectorAll(tag || 'button'));
    const el = els.find(e => (e.innerText || '').replace(/\s+/g, ' ').trim() === text);
    if (!el) return false;
    el.click();
    return true;
  },
  setInputByPlaceholder(ph, val) {
    const el = Array.from(document.querySelectorAll('input')).find(i => (i.placeholder || '').includes(ph));
    if (!el) return false;
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
    setter.call(el, String(val));
    el.dispatchEvent(new Event('input', { bubbles: true }));
    return true;
  },
  setInputIndex(idx, val) {
    const el = document.querySelectorAll('input')[idx];
    if (!el) return false;
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
    setter.call(el, String(val));
    el.dispatchEvent(new Event('input', { bubbles: true }));
    return true;
  },
  setSelectIndex(idx, val) {
    const el = document.querySelectorAll('select')[idx];
    if (!el) return false;
    const setter = Object.getOwnPropertyDescriptor(window.HTMLSelectElement.prototype, 'value').set;
    setter.call(el, String(val));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    return true;
  },
  setCheckboxByLabel(text, checked) {
    const lab = Array.from(document.querySelectorAll('label')).find(l => (l.innerText || '').includes(text));
    if (!lab) return false;
    const cb = lab.querySelector('input[type=checkbox]');
    if (!cb) return false;
    if (cb.checked !== checked) cb.click();
    return true;
  },
  inputByLabel(text, val) {
    const lab = Array.from(document.querySelectorAll('label')).find(l => (l.innerText || '').includes(text));
    if (!lab) return false;
    const el = lab.querySelector('input');
    if (!el) return false;
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
    setter.call(el, String(val));
    el.dispatchEvent(new Event('input', { bubbles: true }));
    return true;
  },
  selectByLabel(text, val) {
    const lab = Array.from(document.querySelectorAll('label')).find(l => (l.innerText || '').includes(text));
    if (!lab) return false;
    const el = lab.querySelector('select');
    if (!el) return false;
    const setter = Object.getOwnPropertyDescriptor(window.HTMLSelectElement.prototype, 'value').set;
    setter.call(el, String(val));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    return true;
  },
  closeDrawer() {
    const overlay = document.querySelector('div.fixed.inset-0');
    if (!overlay) return false;
    const btn = overlay.querySelector('button');
    if (!btn) return false;
    btn.click();
    return true;
  }
};
true;
"""


def wait_text(cdp: CDP, needle: str, timeout: float = 25.0) -> bool:
    return bool(cdp.wait_js(f"document.body.innerText.includes({json.dumps(needle)})", timeout=timeout))


def wait_gone(cdp: CDP, needle: str, timeout: float = 20.0) -> bool:
    return bool(cdp.wait_js(f"!document.body.innerText.includes({json.dumps(needle)})", timeout=timeout))


def click_text(cdp: CDP, text: str, tag: str = "button") -> bool:
    return bool(cdp.js(f"window.__e2e.clickText({json.dumps(text)}, {json.dumps(tag)})"))


def login(cdp: CDP, username: str, password: str) -> bool:
    if not wait_text(cdp, "Đăng nhập hệ thống (S14)", 20):
        log(f"Login page not shown before {username}")
        return False
    cdp.js("window.__e2e.setInputIndex(0, " + json.dumps(username) + ")")
    cdp.js("window.__e2e.setInputIndex(1, " + json.dumps(password) + ")")
    click_text(cdp, "Đăng nhập hệ thống (S14)")
    ok = wait_text(cdp, "Tổng quan Danh mục & Khuyến mãi (S01)", 25)
    return ok


def logout(cdp: CDP) -> bool:
    click_text(cdp, "Đăng xuất")
    return wait_text(cdp, "Đăng nhập hệ thống (S14)", 20)


def _api_login(client: httpx.Client, username: str, password: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    if r.status_code != 200:
        raise RuntimeError(f"API login failed for {username}: {r.status_code} {r.text[:300]}")
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def ensure_decision_history() -> tuple[int, str]:
    """Ensure S06/S12 have real saved history even on a freshly seeded database."""
    with httpx.Client(base_url=API_URL, trust_env=False, timeout=30.0) as client:
        headers = _api_login(client, "cat_manager", SEED_CAT_PASSWORD)
        existing = client.get("/api/v1/decisions", headers=headers, params={"limit": 50})
        if existing.status_code == 200:
            for dec in existing.json():
                sid = dec.get("shortlist_id")
                if not sid:
                    continue
                detail = client.get(f"/api/v1/shortlists/{sid}", headers=headers)
                if detail.status_code == 200:
                    title = str(detail.json().get("title") or "").strip()
                    if title:
                        return int(sid), title

        title = "E2E Decision History"
        created = client.post(
            "/api/v1/shortlists",
            headers=headers,
            json={"title": title, "product_ids": ["223600010"]},
        )
        if created.status_code != 201:
            raise RuntimeError(
                f"Could not seed E2E shortlist: {created.status_code} {created.text[:300]}"
            )
        sl_id = int(created.json()["id"])
        decision = client.post(
            "/api/v1/decisions",
            headers=headers,
            json={
                "product_id": "223600010",
                "shortlist_id": sl_id,
                "objective": "PROMOTION_SELECTION",
                "option_group": "PRIORITY",
                "decision_status": "SELECTED",
                "selected_rule_id": "R_044",
                "rationale": "E2E clean-install seed decision",
            },
        )
        if decision.status_code != 201:
            raise RuntimeError(
                f"Could not seed E2E decision: {decision.status_code} {decision.text[:300]}"
            )
        if int(decision.json().get("shortlist_id") or 0) != sl_id:
            raise RuntimeError("Seeded E2E decision is not linked to its shortlist")
        return sl_id, title


def main() -> int:
    env = os.environ.copy()
    env["DATABASE_URL"] = test_db_url()
    env["ARTIFACTS_DIR"] = str(ROOT / "artifacts_v31")
    env["SEED_CAT_PASSWORD"] = SEED_CAT_PASSWORD
    env["SEED_MKT_PASSWORD"] = SEED_MKT_PASSWORD
    env["SEED_ADMIN_PASSWORD"] = SEED_ADMIN_PASSWORD
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    tmp = Path(tempfile.mkdtemp(prefix="hasaki_e2e_"))
    backend_log = open(tmp / "backend.log", "w", encoding="utf-8", errors="replace")
    frontend_log = open(tmp / "frontend.log", "w", encoding="utf-8", errors="replace")
    chrome_log = open(tmp / "chrome.log", "w", encoding="utf-8", errors="replace")
    procs: list[subprocess.Popen] = []
    profile = tmp / "chrome_profile"
    cdp: CDP | None = None
    try:
        # 1) Backend (TEST DB) on 8000
        py = str(ROOT / ".venv" / "Scripts" / "python.exe")
        procs.append(
            subprocess.Popen(
                [py, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
                cwd=str(ROOT / "backend"),
                env=env,
                stdout=backend_log,
                stderr=subprocess.STDOUT,
            )
        )
        wait_http(f"{API_URL}/health", 60)
        log("Backend ready on :8000 (hasaki_dss_test)")
        hist_shortlist_id, hist_title = ensure_decision_history()
        log(f"Decision history ready for S06/S12: Shortlist #{hist_shortlist_id}")

        # 2) Frontend preview on 5173
        npm_cmd = shutil.which("npm.cmd") or shutil.which("npm")
        procs.append(
            subprocess.Popen(
                [npm_cmd, "run", "preview", "--", "--port", "5173", "--strictPort", "--host", "127.0.0.1"],
                cwd=str(ROOT / "frontend"),
                env=env,
                stdout=frontend_log,
                stderr=subprocess.STDOUT,
                shell=False,
            )
        )
        wait_http(f"{APP_URL}/", 60)
        log("Frontend preview ready on :5173")

        # 3) Chrome headless + CDP
        procs.append(
            subprocess.Popen(
                [
                    str(CHROME),
                    "--headless=new",
                    "--disable-gpu",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--disable-extensions",
                    f"--remote-debugging-port={CDP_PORT}",
                    f"--user-data-dir={profile}",
                    "--window-size=1500,1100",
                    "about:blank",
                ],
                stdout=chrome_log,
                stderr=subprocess.STDOUT,
            )
        )
        ws_url = None
        deadline = time.time() + 30
        while time.time() < deadline and not ws_url:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=3) as resp:
                    targets = json.loads(resp.read().decode("utf-8"))
                for t in targets:
                    if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                        ws_url = t["webSocketDebuggerUrl"]
                        break
            except Exception:
                time.sleep(0.5)
        if not ws_url:
            raise RuntimeError("Chrome CDP did not become ready")

        cdp = CDP(ws_url)
        cdp.send("Page.enable")
        cdp.send("Runtime.enable")
        cdp.send("Log.enable")
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1500, "height": 1100, "deviceScaleFactor": 1, "mobile": False})
        cdp.send("Page.navigate", {"url": APP_URL})
        wait_text(cdp, "HASAKI DSS", 30)
        cdp.js(JS_HELPERS)
        check(wait_text(cdp, "Đăng nhập hệ thống (S14)"), "S14 login page renders")
        check("Số liệu dựa trên snapshot Hasaki.vn" in (cdp.js("document.body.innerText") or ""), "EX-01 disclaimer visible on S14")

        # ================= CATEGORY MANAGER =================
        log("--- CATEGORY_MANAGER flow ---")
        check(login(cdp, "cat_manager", SEED_CAT_PASSWORD), "CAT login -> S01 dashboard")
        cat_dash = cdp.wait_js("document.body.innerText.includes('6.953') && document.body.innerText.includes('36/55')", 30)
        check(bool(cat_dash), "S01 renders KPIs 6.953 & 36/55")
        cdp.pump(1.0)
        dash_text = cdp.js("document.body.innerText") or ""
        for needle in ["1.734", "1.076", "1.372", "5.494", "READY", "C156: n=13", "C103: n=29", "Số liệu dựa trên snapshot Hasaki.vn"]:
            check(needle in dash_text, f"S01 contains '{needle}'")
        check(bool(cdp.js("!!document.querySelector('canvas')")), "S01 ECharts canvas rendered")
        check("SKU tiềm năng (S05)" in dash_text, "CAT sidebar has S05")
        check("Phân tích KM & Luật (S07/S08)" not in dash_text, "CAT sidebar hides S07/S08")
        check("Quản trị hệ thống (S13)" not in dash_text, "CAT sidebar hides S13")

        # S02/S03
        check(click_text(cdp, "Tra cứu SKU (S02/S03)"), "CAT opens S02 catalog")
        check(wait_text(cdp, "Tra cứu toàn bộ 6.953 Sản phẩm (S02)", 20), "S02 heading renders")
        cdp.js("window.__e2e.setInputByPlaceholder('Tìm tên, Product_ID hoặc SKU', '223600010')")
        ok_row = cdp.wait_js("document.body.innerText.includes('223600010') && !document.body.innerText.includes('Đang tải')", 20)
        check(bool(ok_row), "S02 search finds SKU 223600010")
        cdp.pump(1.0)
        check(bool(cdp.js("window.__e2e.clickText('Hồ sơ')")), "S02 opens S03 drawer")
        ok_drawer = wait_text(cdp, "Hồ sơ SKU (S03)", 20)
        cdp.pump(1.5)
        drawer_text = cdp.js("document.body.innerText") or ""
        check(ok_drawer, "S03 drawer renders")
        check("Số liệu chưa đủ" in drawer_text or "NULL" in drawer_text or "—" in drawer_text, "S03 shows snapshot data")
        check("Ưu tiên xem xét" in drawer_text, "S03 shows 'Ưu tiên xem xét' (CP-23)")
        check("Số liệu dựa trên snapshot Hasaki.vn" in drawer_text, "S03 shows EX-01")
        cdp.js("window.__e2e.closeDrawer()")
        cdp.pump(0.5)

        # S04
        check(click_text(cdp, "Phân cụm T1/T2 (S04)"), "CAT opens S04 clusters")
        check(wait_text(cdp, "Phân tích Phân khúc Cụm T1 / T2 (S04)", 20), "S04 heading renders")
        cdp.pump(1.5)
        s04_text = cdp.js("document.body.innerText") or ""
        check("C156" in s04_text and "n=13" in s04_text, "S04 shows small-sample badge C156 n=13")

        # S05
        check(click_text(cdp, "SKU tiềm năng (S05)"), "CAT opens S05")
        check(wait_text(cdp, "Gợi ý SKU tiềm năng ưu tiên (S05)", 20), "S05 heading renders")
        ok_s05 = cdp.wait_js("document.querySelectorAll('table tbody tr').length > 3", 25)
        cdp.pump(0.8)
        check(bool(ok_s05), "S05 loads priority potential rows")
        check(click_text(cdp, "Xem gợi ý KM"), "S05 opens S07-style drawer")
        check(wait_text(cdp, "Gợi ý phương án khuyến mãi", 25), "S05 drawer title renders")
        cdp.pump(1.5)
        dtext = cdp.js("document.body.innerText") or ""
        check("Nguồn điểm:" in dtext, "S05 drawer shows Score_Source")
        check(("Ưu tiên xem xét" in dtext) or ("Bị chặn" in dtext), "S05 drawer shows CP-20 option groups")
        check("Số liệu dựa trên snapshot Hasaki.vn" in dtext, "S05 drawer shows EX-01")
        cdp.js("window.__e2e.closeDrawer()")
        cdp.pump(0.5)

        # S06/S11
        check(click_text(cdp, "Shortlist & Quyết định (S06/S11)"), "CAT opens S06/S11")
        check(wait_text(cdp, "Phối hợp Shortlist (S06) & Hồ sơ quyết định (S11)", 20), "S06 heading renders")
        ok_sl = cdp.wait_js(
            "document.body.innerText.includes(" + json.dumps(hist_title) + ")", 20
        )
        cdp.pump(0.8)
        sl_text = cdp.js("document.body.innerText") or ""
        check(bool(ok_sl), "S06 lists saved shortlist history")
        check("Số liệu dựa trên snapshot Hasaki.vn" in sl_text, "S06 shows EX-01")

        # S09 (CAT can execute; S10 tab unavailable)
        check(click_text(cdp, "SP mới & What-if (S09/S10)"), "CAT opens Flow B")
        check(wait_text(cdp, "Thông tin sản phẩm mới (S09)", 20), "S09 form renders")
        flow_text = cdp.js("document.body.innerText") or ""
        check("S10 chỉ dành cho Marketing Manager" in flow_text, "CAT sees S10 restricted notice")
        cdp.js("window.__e2e.inputByLabel('Tên sản phẩm', 'E2E New Sunscreen')")
        cdp.js("window.__e2e.inputByLabel('Giá bán (đ)', '199000')")
        cdp.js("window.__e2e.inputByLabel('Giá gốc (đ', '250000')")
        check(click_text(cdp, "Chấm điểm tiềm năng"), "CAT submits S09")
        _t0 = time.time()
        ok_s09 = wait_text(cdp, "Cụm con:", 60)
        log(f"S09 result appeared after {time.time() - _t0:.1f}s")
        cdp.pump(1.2)
        s09_text = cdp.js("document.body.innerText") or ""
        check(ok_s09, "S09 result renders")
        check("KẾT QUẢ SUY LUẬN" in s09_text, "S09 result heading present")
        check("LIVE_INFERENCE" in s09_text, "S09 result Score_Source=LIVE_INFERENCE")
        check("NULL (sản phẩm mới)" in s09_text, "S09 Is_Best_Seller_Q80=NULL")
        check("Số liệu dựa trên snapshot Hasaki.vn" in s09_text, "S09 shows EX-01")

        # S12
        check(click_text(cdp, "Lịch sử & Báo cáo (S12)"), "CAT opens S12 reports")
        check(wait_text(cdp, "Hồ sơ quyết định đã lưu", 25), "S12 heading/table renders")
        cdp.pump(1.0)
        s12_text = cdp.js("document.body.innerText") or ""
        check("Xuất báo cáo CSV" in s12_text, "CAT sees CSV export button")
        check(f"Shortlist #{hist_shortlist_id}" in s12_text, "S12 shows saved decision history")
        check("Số liệu dựa trên snapshot Hasaki.vn" in s12_text, "S12 shows EX-01")

        check(logout(cdp), "CAT logout -> S14")

        # ================= MARKETING MANAGER =================
        log("--- MARKETING_MANAGER flow ---")
        check(login(cdp, "mkt_manager", SEED_MKT_PASSWORD), "MKT login -> S01")
        cdp.pump(1.0)
        mkt_text = cdp.js("document.body.innerText") or ""
        check("Phân tích KM & Luật (S07/S08)" in mkt_text, "MKT sidebar has S07/S08")
        check("SKU tiềm năng (S05)" not in mkt_text, "MKT sidebar hides S05")
        check("Quản trị hệ thống (S13)" not in mkt_text, "MKT sidebar hides S13")

        check(click_text(cdp, "Phân tích KM & Luật (S07/S08)"), "MKT opens S07")
        check(wait_text(cdp, "Phân tích khuyến mãi (S07)", 25), "S07 heading renders")
        cdp.pump(1.0)
        s07_text = cdp.js("document.body.innerText") or ""
        check("Số liệu dựa trên snapshot Hasaki.vn" in s07_text, "S07 shows EX-01")
        cdp.js("window.__e2e.setInputByPlaceholder('Ví dụ: 223600010', '223600010')")
        check(click_text(cdp, "Đối chiếu luật (COLLECT)"), "MKT runs S07 COLLECT")
        ok_s07 = wait_text(cdp, "Phương án khuyến mãi theo 4 nhóm (CP-20)", 30)
        cdp.pump(1.2)
        s07_res = cdp.js("document.body.innerText") or ""
        check(ok_s07, "S07 result renders 4 option groups")
        check(("Ưu tiên xem xét" in s07_res) or ("Bị chặn" in s07_res), "S07 result shows CP-20 group labels")
        # S08 tab
        check(click_text(cdp, "Thư viện 55 luật"), "MKT opens S08 tab")
        ok_rules = cdp.wait_js("document.body.innerText.includes('R_044') || document.body.innerText.includes('R_001')", 25)
        cdp.pump(0.8)
        s08_text = cdp.js("document.body.innerText") or ""
        check(bool(ok_rules), "S08 lists rules")
        check(("Ổn định" in s08_text) or ("STABLE" in s08_text) or ("Đảo chiều" in s08_text), "S08 shows TEST stability labels")

        # Flow B: MKT default S10, S09 view-only
        check(click_text(cdp, "SP mới & What-if (S09/S10)"), "MKT opens Flow B")
        check(wait_text(cdp, "Mô phỏng What-if (S10)", 25), "MKT defaults to S10")
        cdp.js("window.__e2e.inputByLabel('SKU hoặc Product_ID', '223600010')")
        check(click_text(cdp, "So sánh Baseline vs Kịch bản mới"), "MKT submits What-if")
        ok_s10 = wait_text(cdp, "KẾT QUẢ MÔ PHỎNG WHAT-IF (S10)", 35)
        cdp.pump(1.2)
        s10_text = cdp.js("document.body.innerText") or ""
        check(ok_s10, "S10 result renders")
        check("LIVE_INFERENCE" in s10_text and "SCENARIO" in s10_text, "S10 shows baseline LIVE_INFERENCE vs SCENARIO")
        check("Thay đổi luật Apriori (Rule Change)" in s10_text, "S10 shows Rule Change section")
        check("Số liệu dựa trên snapshot Hasaki.vn" in s10_text, "S10 shows EX-01")
        check(click_text(cdp, "Sản phẩm mới (S09)"), "MKT switches to S09 tab")
        ok_ro = wait_text(cdp, "Chế độ chỉ xem (MKT)", 15)
        ro_text = cdp.js("document.body.innerText") or ""
        check(ok_ro, "MKT sees S09 view-only notice")
        check("Chỉ xem — không được chạy S09" in ro_text, "MKT S09 submit disabled")

        check(logout(cdp), "MKT logout -> S14")

        # ================= ADMINISTRATOR =================
        log("--- ADMINISTRATOR flow ---")
        check(login(cdp, "admin", SEED_ADMIN_PASSWORD), "ADMIN login -> S01")
        cdp.pump(1.0)
        adm_text = cdp.js("document.body.innerText") or ""
        check("Quản trị hệ thống (S13)" in adm_text, "ADMIN sidebar has S13")
        check("SKU tiềm năng (S05)" not in adm_text, "ADMIN sidebar hides S05")
        check("Shortlist & Quyết định (S06/S11)" not in adm_text, "ADMIN sidebar hides S06/S11")
        check("SP mới & What-if (S09/S10)" not in adm_text, "ADMIN sidebar hides Flow B")

        # S12 read-only for admin
        check(click_text(cdp, "Lịch sử & Báo cáo (S12)"), "ADMIN opens S12")
        check(wait_text(cdp, "Hồ sơ quyết định đã lưu", 25), "S12 renders for ADMIN")
        cdp.pump(0.8)
        adm_s12 = cdp.js("document.body.innerText") or ""
        check("Chế độ chỉ đọc" in adm_s12, "ADMIN sees S12 read-only note")
        check("Xuất báo cáo CSV" not in adm_s12, "ADMIN has no CSV export button")

        # S13
        check(click_text(cdp, "Quản trị hệ thống (S13)"), "ADMIN opens S13")
        check(wait_text(cdp, "Quản trị Hệ thống (S13)", 25), "S13 heading renders")
        ok_s13 = cdp.wait_js("document.body.innerText.includes('RUN_20261224_233851_HN_SITE_DEFAULT') && document.body.innerText.includes('V3.1.0')", 25)
        cdp.pump(1.0)
        s13_text = cdp.js("document.body.innerText") or ""
        check(bool(ok_s13), "S13 shows active run & model V3.1.0")
        check("READY" in s13_text, "S13 shows model READY")
        check("Dữ liệu & Model" in s13_text and "Người dùng" in s13_text and "Audit Log" in s13_text, "S13 has 3 tabs")
        check(click_text(cdp, "Người dùng"), "ADMIN opens Users tab")
        ok_users = cdp.wait_js("document.body.innerText.includes('cat_manager') && document.body.innerText.includes('mkt_manager')", 20)
        check(bool(ok_users), "S13 users tab lists accounts")
        check(click_text(cdp, "Audit Log"), "ADMIN opens Audit Log tab")
        ok_audit = cdp.wait_js("document.body.innerText.includes('Lọc Audit Log')", 15)
        cdp.pump(1.0)
        audit_text = cdp.js("document.body.innerText") or ""
        check(bool(ok_audit), "S13 audit tab renders filters")
        check("Hành động" in audit_text, "S13 audit table renders")
        check("Số liệu dựa trên snapshot Hasaki.vn" in audit_text, "S13 shows EX-01")
        check(logout(cdp), "ADMIN logout -> S14")

        # Runtime errors
        cdp.pump(1.0)
        real_console_errors = [
            e for e in CONSOLE_ERRORS
            if "favicon" not in e.lower() and "Download the React DevTools" not in e
        ]
        check(len(PAGE_EXCEPTIONS) == 0, f"No uncaught page exceptions (got {len(PAGE_EXCEPTIONS)})")
        check(len(real_console_errors) == 0, f"No console errors (got {len(real_console_errors)})")
        if PAGE_EXCEPTIONS:
            log("PAGE_EXCEPTIONS: " + json.dumps(PAGE_EXCEPTIONS, ensure_ascii=False))
        if real_console_errors:
            log("CONSOLE_ERRORS: " + json.dumps(real_console_errors[:10], ensure_ascii=False))

    except Exception as exc:  # noqa: BLE001
        log(f"FATAL: {exc}")
        FAILURES.append(f"FATAL: {exc}")
    finally:
        if cdp is not None:
            try:
                cdp.close()
            except Exception:
                pass
        for p in reversed(procs):
            try:
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, timeout=15)
            except Exception:
                pass
        backend_log.close()
        frontend_log.close()
        chrome_log.close()
        shutil.rmtree(tmp, ignore_errors=True)

    total = len([l for l in LOG_LINES if "PASS  " in l]) + len(FAILURES)
    log("")
    log(f"SUMMARY: {total - len(FAILURES)}/{total} checks passed, {len(FAILURES)} failed")
    for f in FAILURES:
        log(f"  FAILED: {f}")

    out_path = ROOT / "backend" / "e2e_ui_smoke_result.txt"
    out_path.write_text("\n".join(LOG_LINES) + "\n", encoding="utf-8")
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    sys.exit(main())
