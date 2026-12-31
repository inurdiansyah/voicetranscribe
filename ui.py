"""Tampilan (CSS + potongan HTML) — mengikuti desain login Kuli Desain: gelap, aksen indigo, kartu membulat."""
import html

import streamlit as st

LOGO = ('<svg width="{s}" height="{s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" '
        'stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="2" width="6" height="12" rx="3"/>'
        '<path d="M5 11a7 7 0 0 0 14 0M12 18v4"/></svg>')

G_ICON = ("data:image/svg+xml;utf8,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 48 48'%3E"
          "%3Cpath fill='%23EA4335' d='M24 9.5c3.5 0 6.6 1.2 9.1 3.6l6.8-6.8C35.8 2.4 30.3 0 24 0 14.6 0 6.5 5.4 2.6 13.2l7.9 6.1C12.4 13.6 17.7 9.5 24 9.5z'/%3E"
          "%3Cpath fill='%234285F4' d='M46.5 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.7c-.6 3-2.3 5.5-4.8 7.2l7.6 5.9c4.4-4.1 7-10.1 7-17.6z'/%3E"
          "%3Cpath fill='%23FBBC05' d='M10.5 28.7a14.5 14.5 0 0 1 0-9.4l-7.9-6.1a24 24 0 0 0 0 21.6l7.9-6.1z'/%3E"
          "%3Cpath fill='%2334A853' d='M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.6-5.9c-2.1 1.4-4.9 2.3-8.3 2.3-6.3 0-11.6-4.1-13.5-9.8l-7.9 6.1C6.5 42.6 14.6 48 24 48z'/%3E%3C/svg%3E")

CSS = """
<style>
:root{--bg:#0e1015;--panel:#151821;--card:#1a1e29;--subtle:#232837;--fg:#f2f3f7;--muted:#9aa1b2;
 --border:rgba(255,255,255,.10);--border2:rgba(255,255,255,.18);--primary:#6366f1;--primary-soft:rgba(99,102,241,.16);
 --ok:#34d399;--warn:#fbbf24;--danger:#f87171}
html,body,[data-testid="stApp"]{font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
#MainMenu,footer,[data-testid="stToolbar"],[data-testid="stDecoration"]{display:none!important}
header[data-testid="stHeader"]{background:transparent;height:0}
[data-testid="stMainBlockContainer"],.block-container{padding-top:1.6rem;max-width:1100px}
h1,h2,h3{letter-spacing:-.01em}

/* tombol */
div[data-testid="stButton"] button,div[data-testid="stDownloadButton"] button,div[data-testid="stFormSubmitButton"] button{
 border-radius:10px;min-height:42px;border:1px solid var(--border2);background:var(--subtle);color:var(--fg);font-weight:600;transition:.15s}
div[data-testid="stButton"] button:hover,div[data-testid="stDownloadButton"] button:hover{border-color:var(--primary);color:#fff}
button[kind="primary"],button[data-testid="stBaseButton-primary"]{background:linear-gradient(135deg,#6366f1,#8b5cf6)!important;border:0!important;color:#fff!important;
 box-shadow:0 6px 18px rgba(99,102,241,.35)}
button[data-testid="stBaseButton-primary"]:hover{filter:brightness(1.08)}

/* input */
div[data-baseweb="input"],div[data-baseweb="select"]>div,div[data-baseweb="textarea"],[data-testid="stTextArea"] textarea{
 background:var(--card)!important;border-radius:10px!important;border-color:var(--border2)!important}
[data-testid="stTextArea"] textarea{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:13.5px;line-height:1.65}

/* dropzone */
[data-testid="stFileUploader"] section{background:var(--card);border:2px dashed rgba(99,102,241,.55);border-radius:16px;padding:34px 24px}
[data-testid="stFileUploader"] section:hover{background:var(--primary-soft);border-color:var(--primary)}
[data-testid="stFileUploaderDropzoneInstructions"] span{font-size:16px;font-weight:600}

/* sidebar */
[data-testid="stSidebar"]{background:var(--panel);border-right:1px solid var(--border)}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{padding-top:1rem}
[data-testid="stSidebar"] button,[data-testid="stSidebar"] button>div{justify-content:flex-start!important;text-align:left}
[data-testid="stSidebar"] [class*="st-key-del_"] button,[data-testid="stSidebar"] [class*="st-key-del_"] button>div{justify-content:center!important}
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"],[data-testid="stSidebar"] [data-testid="stBaseButton-primary"]>div{justify-content:center!important}
[data-testid="stSidebar"] [class*="st-key-hist_"] button{background:transparent;border-color:transparent;font-weight:500;color:var(--muted)}
[data-testid="stSidebar"] [class*="st-key-hist_"] button:hover{background:var(--subtle);color:#fff;border-color:var(--border)}
[data-testid="stSidebar"] [class*="st-key-del_"] button{background:transparent;border-color:transparent;min-width:0;padding:0 6px;opacity:.6}
.vt-sb-title{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin:14px 2px 6px}
.vt-me{display:flex;align-items:center;gap:10px;padding:10px;border:1px solid var(--border);border-radius:12px;background:var(--card);margin:6px 0 10px}
.vt-me .nm{font-weight:600;font-size:13px;line-height:1.2;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.vt-me .em{font-size:11.5px;color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}

[data-testid="stSidebarHeader"]{height:2.2rem;padding:0}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{padding-top:0}
[data-testid="stSidebar"] button div[data-testid="stMarkdownContainer"],[data-testid="stSidebar"] button p{width:100%;text-align:left}
[data-testid="stSidebar"] [class*="st-key-hist_sel_"] button{background:var(--primary-soft);border-color:rgba(99,102,241,.5);color:#fff}
.vt-mbrand{display:none}
/* komponen */
.vt-brand{display:flex;align-items:center;gap:10px;font-weight:700;font-size:16px}
.vt-logo{width:34px;height:34px;border-radius:10px;background:linear-gradient(135deg,#6366f1,#8b5cf6);display:grid;place-items:center;color:#fff;
 box-shadow:0 6px 18px rgba(99,102,241,.4);flex:none}
.vt-av{width:34px;height:34px;border-radius:50%;background:#0f9d58;color:#fff;display:grid;place-items:center;font-weight:700;font-size:13px;flex:none;
 background-size:cover;background-position:center}
.vt-role{font-size:10.5px;padding:2px 8px;border-radius:999px;background:var(--primary-soft);color:#a5b4fc;font-weight:700;margin-left:6px;vertical-align:middle}
.vt-topbar{display:flex;align-items:center;justify-content:flex-end;padding-bottom:14px;margin-bottom:22px;border-bottom:1px solid var(--border)}
.vt-hero h1{font-size:28px;margin:0 0 6px}
.vt-hero p{color:var(--muted);margin:0 0 20px;font-size:15px}
.vt-pills{display:flex;flex-wrap:wrap;gap:8px;margin:6px 0 16px}
.vt-pill{font-size:12px;padding:4px 10px;border-radius:999px;background:var(--subtle);border:1px solid var(--border);color:var(--muted)}
.vt-pill b{color:var(--fg);font-weight:600}
.vt-status{font-size:12px;font-weight:700;padding:3px 10px;border-radius:999px}
.vt-status.done{background:rgba(16,185,129,.14);color:var(--ok)}
.vt-status.work{background:var(--primary-soft);color:#a5b4fc}
.vt-status.idle{background:rgba(245,158,11,.12);color:var(--warn)}
.vt-steps{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-top:22px}
.vt-step{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:14px}
.vt-step .n{width:26px;height:26px;border-radius:8px;background:var(--primary-soft);color:#a5b4fc;display:grid;place-items:center;font-weight:700;font-size:12.5px;margin-bottom:8px}
.vt-step b{display:block;font-size:13.5px}.vt-step span{color:var(--muted);font-size:12.5px}
.vt-card{background:var(--card);border:1px solid var(--border);border-radius:16px;padding:18px 20px}
.vt-empty{text-align:center;color:var(--muted);padding:26px}
@media(max-width:760px){.vt-steps{grid-template-columns:1fr}}

/* ── halaman login ── */
.vt-login-note{color:var(--muted);font-size:12.5px;text-align:center;margin-top:14px}
.vt-login-note code{background:var(--subtle);border:1px solid var(--border);padding:1px 7px;border-radius:6px;color:var(--fg);font-size:12px}
.st-key-aside{background:radial-gradient(900px 500px at 0% 0%,rgba(99,102,241,.32),transparent 60%),radial-gradient(700px 420px at 100% 100%,rgba(16,185,129,.14),transparent 60%),var(--panel);
 border:1px solid var(--border);border-radius:20px;padding:40px 42px;min-height:600px}
.st-key-aside h1{font-size:30px;line-height:1.2;margin:34px 0 12px}
.st-key-aside .lead{color:var(--muted);margin:0 0 24px;font-size:15px;max-width:440px}
.st-key-aside .row{display:flex;gap:12px;align-items:flex-start;background:rgba(255,255,255,.04);border:1px solid var(--border);border-radius:12px;padding:12px 14px;margin-bottom:12px;max-width:440px}
.st-key-aside .n{flex:none;width:26px;height:26px;border-radius:8px;background:var(--primary-soft);color:#a5b4fc;display:grid;place-items:center;font-weight:700;font-size:12.5px}
.st-key-aside .row b{display:block;font-size:13.5px}.st-key-aside .row span{color:var(--muted);font-size:12.5px}
.st-key-aside .foot{color:var(--muted);font-size:12px;margin-top:26px}
.st-key-logincard{padding:90px 30px 0;max-width:420px;margin:0 auto}
.st-key-logincard h2{font-size:24px;margin:0 0 6px}
.st-key-logincard .sub{color:var(--muted);margin:0 0 24px}
.st-key-google_login button{background:#fff!important;color:#1f1f1f!important;border:1px solid #dadce0!important;min-height:50px;font-size:15px;box-shadow:none!important}
.st-key-google_login button:hover{background:#f7f8f8!important;box-shadow:0 2px 10px rgba(0,0,0,.25)!important}
.st-key-google_login button p,.st-key-google_login button div[data-testid="stMarkdownContainer"]{display:flex;align-items:center;gap:12px;justify-content:center;font-weight:600}
.st-key-google_login button p:before{content:"";width:20px;height:20px;background:url("__G__") center/contain no-repeat}
@media(max-width:760px){.st-key-aside{display:none}.st-key-logincard{padding-top:30px}.vt-mbrand{display:flex;flex-direction:column;align-items:center;gap:12px;margin-bottom:30px}.vt-mbrand .vt-logo{width:52px;height:52px;border-radius:15px}.st-key-logincard h2,.st-key-logincard .sub{text-align:center}}
</style>
""".replace("__G__", G_ICON)


def inject():
    st.markdown(CSS, unsafe_allow_html=True)


def initials(name):
    parts = (name or "?").replace("@", " ").split()
    return "".join(p[0] for p in parts[:2]).upper() or "?"


def avatar(name, picture=None):
    style = f"background-image:url('{html.escape(picture, quote=True)}')" if picture else ""
    return f'<div class="vt-av" style="{style}">{"" if picture else html.escape(initials(name))}</div>'


def brand(size=18):
    return f'<div class="vt-brand"><div class="vt-logo">{LOGO.format(s=size)}</div>Transcriber</div>'


def topbar(name, email, role_label, picture=None, show_user=True):
    right = ""
    left = "" if show_user else brand()      # setelah login brand sudah ada di sidebar
    if show_user:
        right = (f'<div class="vt-brand" style="font-weight:600;font-size:13px;gap:10px">{avatar(name, picture)}'
                 f'<div style="line-height:1.2">{html.escape(name)}<span class="vt-role">{role_label}</span>'
                 f'<div style="color:#9aa1b2;font-weight:400;font-size:11.5px">{html.escape(email)}</div></div></div>')
    st.markdown(f'<div class="vt-topbar">{left}{right}</div>', unsafe_allow_html=True)


def pills(items):
    st.markdown('<div class="vt-pills">' + "".join(f'<span class="vt-pill">{k} <b>{html.escape(str(v))}</b></span>'
                                                  for k, v in items) + "</div>", unsafe_allow_html=True)


def status_pill(status):
    cls, label = {"done": ("done", "Selesai"), "queued": ("work", "Antre"), "processing": ("work", "Diproses"),
                  "uploaded": ("idle", "Siap ditranskripsi")}.get(status, ("idle", status))
    return f'<span class="vt-status {cls}">{label}</span>'
