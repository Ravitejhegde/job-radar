"""Playwright glue: open the form, read every field, fill what your profile answers, highlight
the rest, and wait while you check and press Submit yourself. Nothing here clicks Submit.
"""

from __future__ import annotations

import contextlib
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path

from playwright.sync_api import Browser, Frame, Page, Playwright
from playwright.sync_api import Error as PlaywrightError

from assist.ats import apply_button_re
from assist.fields import Field, Plan, plan_field
from assist.profile import Profile

# Reads every input, textarea, select and combobox in one frame (open shadow roots too),
# tags each with data-jr="<index>" and returns what a person would read as its label.
EXTRACT_JS = r"""
(start) => {
  const txt = (el) => ((el && (el.innerText || el.textContent)) || '').replace(/\s+/g, ' ').trim();
  const roots = [];
  (function walk(root) {
    roots.push(root);
    root.querySelectorAll('*').forEach((el) => { if (el.shadowRoot) walk(el.shadowRoot); });
  })(document);
  const shown = (el) => {
    const r = el.getBoundingClientRect();
    const st = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none';
  };
  const byId = (root, id) => (root.getElementById ? root.getElementById(id) : null)
    || document.getElementById(id);
  const REQ = /\s*(\*|\u2731|\u2217|\(required\)|required)\s*$/i;
  const clean = (s) => s.replace(REQ, '').replace(/\s+/g, ' ').trim();
  function containerLabel(el, root) {
    let node = el.parentElement;
    for (let i = 0; i < 6 && node; i++, node = node.parentElement) {
      const cands = node.querySelectorAll(
        'legend, label, [class*="label" i], [class*="question" i], [class*="title" i], h3, h4');
      for (const c of cands) {
        if (c.contains(el) || c.querySelector('input, select, textarea')) continue;
        const t = txt(c);
        if (t && t.length < 300) return t;
      }
    }
    return '';
  }
  function labelOf(el, root) {
    if (el.id) {
      try {
        const l = root.querySelector(`label[for="${CSS.escape(el.id)}"]`);
        if (l && txt(l)) return txt(l);
      } catch (e) {}
    }
    const lb = el.getAttribute('aria-labelledby');
    if (lb) {
      const t = lb.split(/\s+/).map((id) => txt(byId(root, id))).join(' ').trim();
      if (t) return t;
    }
    if (el.getAttribute('aria-label')) return el.getAttribute('aria-label').trim();
    const wrap = el.closest('label');
    if (wrap && txt(wrap) && el.type !== 'radio' && el.type !== 'checkbox') return txt(wrap);
    if (wrap && txt(wrap) && el.type === 'checkbox') return txt(wrap);
    return containerLabel(el, root) || (el.getAttribute('placeholder') || el.name || '').trim();
  }
  function optionLabel(el, root) {
    if (el.id) {
      try {
        const l = root.querySelector(`label[for="${CSS.escape(el.id)}"]`);
        if (l && txt(l)) return txt(l);
      } catch (e) {}
    }
    const wrap = el.closest('label');
    if (wrap && txt(wrap)) return txt(wrap);
    if (el.nextSibling && txt(el.nextSibling)) return txt(el.nextSibling);
    return el.value || '';
  }
  function groupQuestion(radios, root) {
    const fs = radios[0].closest('fieldset');
    if (fs) {
      const lg = fs.querySelector('legend');
      if (lg && txt(lg)) return txt(lg);
    }
    const lb = radios[0].closest('[role=radiogroup]');
    if (lb && lb.getAttribute('aria-labelledby')) {
      const t = txt(byId(root, lb.getAttribute('aria-labelledby')));
      if (t) return t;
    }
    let anchor = radios[0].closest('label') || radios[0];
    return containerLabel(anchor.parentElement || anchor, root);
  }
  for (const root of roots) {
    root.querySelectorAll('[data-jr]').forEach((el) => {
      delete el.dataset.jr;
      delete el.dataset.jrOpt;
    });
  }
  const out = [];
  let idx = start;
  const seenGroups = new Set();
  for (const root of roots) {
    for (const el of root.querySelectorAll('input, textarea, select')) {
      const type = (el.type || el.tagName).toLowerCase();
      if (['hidden', 'submit', 'button', 'image', 'reset', 'search'].includes(type)) continue;
      if (type !== 'file' && type !== 'radio' && type !== 'checkbox' && !shown(el)) continue;
      const required = el.required || el.getAttribute('aria-required') === 'true';
      if (type === 'radio') {
        const name = el.name || el.id;
        if (seenGroups.has(name)) continue;
        seenGroups.add(name);
        const radios = Array.from(root.querySelectorAll(`input[type=radio]`))
          .filter((r) => (r.name || r.id) === name);
        const opts = radios.map((r) => optionLabel(r, root));
        radios.forEach((r, i) => { r.dataset.jr = String(idx); r.dataset.jrOpt = opts[i]; });
        const label = groupQuestion(radios, root);
        out.push({ index: idx, tag: 'radio', type: 'radio', label: clean(label), name,
                   required: radios.some((r) => r.required) || REQ.test(label),
                   options: opts, value: radios.some((r) => r.checked) ? 'checked' : '' });
        idx++;
        continue;
      }
      el.dataset.jr = String(idx);
      const label = labelOf(el, root);
      const combo = el.getAttribute('role') === 'combobox' && el.tagName === 'INPUT';
      let value = el.value || '';
      let options = null;
      if (el.tagName === 'SELECT') {
        options = Array.from(el.options).map((o) => txt(o) || o.value);
        const sel = el.options[el.selectedIndex];
        value = sel && el.value && el.selectedIndex > 0 ? txt(sel) : '';
      }
      if (type === 'checkbox') value = el.checked ? 'checked' : '';
      if (type === 'file') value = el.files && el.files.length ? el.files[0].name : '';
      out.push({ index: idx, tag: combo ? 'combobox' : el.tagName.toLowerCase(),
                 type: combo ? 'combobox' : type, label: clean(label), name: el.name || '',
                 required: required || REQ.test(label), options, value });
      idx++;
    }
  }
  return out;
}
"""

MARK_JS = r"""
([index, kind, note]) => {
  const colors = { done: '#2e7d32', you: '#ef6c00' };
  const visible = (n) => n && n.getBoundingClientRect().width > 0;
  document.querySelectorAll(`[data-jr="${index}"]`).forEach((el) => {
    let target = el.type === 'radio' ? (el.closest('label') || el) : el;
    while (target && !visible(target) && target.parentElement) target = target.parentElement;
    target.style.outline = `3px solid ${colors[kind]}`;
    target.style.outlineOffset = '2px';
    if (kind === 'you') target.style.background = '#fff3e0';
    target.title = note;
  });
}
"""

PANEL_JS = r"""
([filled, todo]) => {
  const old = document.getElementById('jr-panel');
  if (old) old.remove();
  const box = document.createElement('div');
  box.id = 'jr-panel';
  box.style.cssText = 'position:fixed;top:12px;right:12px;z-index:2147483647;width:300px;' +
    'max-height:60vh;overflow:auto;background:#fff;border:2px solid #ef6c00;border-radius:8px;' +
    'font:13px/1.4 Arial,sans-serif;color:#222;padding:10px 12px;box-shadow:0 4px 16px #0003';
  const ent = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' };
  const esc = (s) => s.replace(/[&<>"]/g, (c) => ent[c]);
  box.innerHTML = `<b>Job Radar filled ${filled} fields.</b><br>` +
    (todo.length ? `${todo.length} need you (orange):` : 'Nothing left for you to fill.') +
    '<ul style="padding-left:18px;margin:6px 0">' +
    todo.map(([i, label, why]) =>
      `<li><a href="#" data-go="${i}">${esc(label || 'unlabelled')}</a>` +
      ` <span style="color:#777">(${esc(why)})</span></li>`).join('') +
    '</ul><div style="color:#555">Check every field, then press <b>Submit</b> yourself. ' +
    'Job Radar never submits.</div><a href="#" id="jr-hide" style="font-size:12px">hide</a>';
  box.addEventListener('click', (e) => {
    const go = e.target.getAttribute && e.target.getAttribute('data-go');
    if (go !== null) {
      e.preventDefault();
      let el = document.querySelector(`[data-jr="${go}"]`);
      while (el && !el.getBoundingClientRect().width && el.parentElement) el = el.parentElement;
      if (el) { el.scrollIntoView({ block: 'center' }); el.focus && el.focus(); }
    }
    if (e.target.id === 'jr-hide') { e.preventDefault(); box.remove(); }
  });
  document.body.appendChild(box);
}
"""

# Runs in every page and frame: tells Python when you click a submit-like button.
WATCH_SUBMIT_JS = r"""
(() => {
  const ping = () => { try { window.__jrSubmitted && window.__jrSubmitted(); } catch (e) {} };
  window.addEventListener('submit', ping, true);
  document.addEventListener('click', (e) => {
    const sel = 'button, input[type=submit], [role=button]';
    const b = e.target && e.target.closest && e.target.closest(sel);
    if (!b) return;
    const t = (b.innerText || b.value || b.getAttribute('aria-label') || '').trim();
    const words = /^(submit|send|apply|finish|complete)\b|submit application|send application/i;
    if (words.test(t)) ping();
  }, true);
})();
"""

CONFIRM_RE = re.compile(
    r"thank(s| you) for (applying|your application|your interest)|application (has been |was )?"
    r"(received|submitted|sent)|we(?:'ve| have) received your application|"
    r"successfully (applied|submitted)|you have (successfully )?applied",
    re.I,
)


@dataclass
class FillReport:
    url: str
    plans: list[Plan] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def filled(self) -> list[Plan]:
        return [p for p in self.plans if p.action not in {"review", "skip"}]

    @property
    def for_you(self) -> list[Plan]:
        return [p for p in self.plans if p.action == "review"]


def launch(pw: Playwright, headless: bool = False, channel: str | None = None) -> Browser:
    """Your installed Chrome, else Edge (always on Windows), else Playwright's Chromium."""
    tried: list[str] = []
    for ch in [channel] if channel else ["chrome", "msedge", None]:
        try:
            if ch:
                return pw.chromium.launch(headless=headless, channel=ch)
            return pw.chromium.launch(headless=headless)
        except PlaywrightError as exc:
            tried.append(f"{ch or 'chromium'}: {str(exc).splitlines()[0]}")
    raise RuntimeError(
        "No browser could start. Install Google Chrome, or run: uv run playwright install "
        "chromium\n" + "\n".join(tried)
    )


def read_fields(page: Page) -> list[Field]:
    fields: list[Field] = []
    for fi, frame in enumerate(page.frames):
        try:
            raw = frame.evaluate(EXTRACT_JS, len(fields))
        except PlaywrightError:
            continue  # cross-origin frame we cannot read, or it navigated away
        for r in raw:
            fields.append(Field(**r, frame=fi))
    return fields


def _real_fields(fields: list[Field]) -> list[Field]:
    return [f for f in fields if f.type not in {"checkbox"} and f.label]


def open_form(page: Page, url: str, timeout_ms: int = 30000) -> list[Field]:
    """Go to the form. If the page has no form yet, click its Apply button once."""
    page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
    with contextlib.suppress(PlaywrightError):
        page.wait_for_load_state("networkidle", timeout=8000)
    fields = read_fields(page)
    if len(_real_fields(fields)) >= 3:
        return fields
    button = page.get_by_role("button", name=apply_button_re()).or_(
        page.get_by_role("link", name=apply_button_re())
    )
    if button.count():
        button.first.click()
        with contextlib.suppress(PlaywrightError):
            page.wait_for_load_state("networkidle", timeout=10000)
        page.wait_for_timeout(800)
        fields = read_fields(page)
    return fields


def _frame(page: Page, f: Field) -> Frame:
    frames = page.frames
    return frames[f.frame] if f.frame < len(frames) else page.main_frame


def apply_plan(page: Page, p: Plan) -> str | None:
    """Carry out one planned action. Returns an error message or None."""
    f = p.field
    frame = _frame(page, f)
    loc = frame.locator(f'[data-jr="{f.index}"]')
    try:
        if p.action == "fill":
            loc.first.fill(p.value, timeout=5000)
        elif p.action == "select":
            loc.first.select_option(label=p.value, timeout=5000)
        elif p.action == "upload":
            loc.first.set_input_files(str(Path(p.value).expanduser()), timeout=5000)
        elif p.action == "check":
            ok = frame.evaluate(
                """([i, opt]) => {
                     const r = Array.from(document.querySelectorAll(`[data-jr="${i}"]`))
                       .find((x) => x.dataset.jrOpt === opt);
                     if (!r) return false;
                     r.click();
                     return r.checked;
                   }""",
                [f.index, p.value],
            )
            if not ok:
                return f"could not tick '{p.value}'"
        elif p.action == "combo":
            box = loc.first
            box.click(timeout=5000)
            box.fill(p.value, timeout=5000)
            page.wait_for_timeout(900)  # let the suggestion list load
            box.press("Enter")
        else:
            return None
    except PlaywrightError as exc:
        return str(exc).splitlines()[0]
    return None


def fill_form(
    page: Page,
    profile: Profile,
    resume_path: str | None,
    context: dict[str, str] | None = None,
    url: str = "",
) -> FillReport:
    fields = read_fields(page)
    report = FillReport(url=url or page.url)
    for f in fields:
        plan = plan_field(f, profile, resume_path, context)
        if plan.action not in {"review", "skip"}:
            err = apply_plan(page, plan)
            if err:
                plan = Plan(f, "review", why=f"could not fill automatically ({err})")
                report.errors.append(f"{f.label or f.name}: {err}")
        report.plans.append(plan)
    for plan in report.plans:
        if plan.action == "skip":
            continue
        kind = "you" if plan.action == "review" else "done"
        note = plan.why if kind == "you" else f"Filled by Job Radar ({plan.why})"
        with contextlib.suppress(PlaywrightError):
            _frame(page, plan.field).evaluate(MARK_JS, [plan.field.index, kind, note])
    todo = [[p.field.index, p.field.label or p.field.name, p.why] for p in report.for_you]
    with contextlib.suppress(PlaywrightError):
        page.evaluate(PANEL_JS, [len(report.filled), todo])
    return report


class SubmitWatch:
    """Notices when you press a submit-like button and when a thank-you page appears."""

    def __init__(self) -> None:
        self.clicked = threading.Event()
        self.posted = threading.Event()

    def attach(self, page: Page) -> None:
        ctx = page.context
        with contextlib.suppress(PlaywrightError):  # already exposed in this context
            ctx.expose_binding("__jrSubmitted", lambda _src: self.clicked.set())
        ctx.add_init_script(WATCH_SUBMIT_JS)
        for frame in page.frames:
            with contextlib.suppress(PlaywrightError):
                frame.evaluate(WATCH_SUBMIT_JS)
        page.on(
            "request",
            lambda req: (
                self.posted.set() if req.method == "POST" and self.clicked.is_set() else None
            ),
        )

    def confirmed(self, page: Page) -> bool:
        if not self.clicked.is_set():
            return False
        for frame in page.frames:
            try:
                text = frame.evaluate(
                    "document.body ? document.body.innerText.slice(0, 20000) : ''"
                )
            except PlaywrightError:
                continue
            if CONFIRM_RE.search(text or ""):
                return True
        return False


def wait_for_outcome(page: Page, watch: SubmitWatch, timeout_s: float = 1800) -> str:
    """'confirmed' (thank-you page after your submit), 'closed' or 'timeout'."""
    waited = 0.0
    while waited < timeout_s:
        if page.is_closed():
            return "closed"
        try:
            if watch.confirmed(page):
                return "confirmed"
            page.wait_for_timeout(1000)
        except PlaywrightError:
            return "closed"
        waited += 1
    return "timeout"
