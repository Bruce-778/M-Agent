from __future__ import annotations

import html as _html
from datetime import datetime
from io import BytesIO
from typing import Dict, List

import streamlit as st
import streamlit.components.v1 as st_components
from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas

from agents import LLMOrchestrator, build_multimodal_context
from auth import init_users_table, login, register
from storage import (
    create_room,
    get_room,
    init_db,
    list_room_events,
    list_rooms,
    save_room_draft,
)

AG = {
    "director":   ("导演",   "🎬", "#8ab4f8"),
    "multimodal": ("多模态", "👁",  "#f28b82"),
    "style":      ("文风",   "✒️", "#fdd663"),
    "plot":       ("情节",   "📖", "#81c995"),
    "editor":     ("校对",   "🔍", "#d7aefb"),
}

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# CSS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@300;400;500;600;700&family=Inter:wght@300;400;500;600;700&display=swap');

:root {
    --bg0: #1e1e2e;
    --bg1: #2a2a3c;
    --bg2: #333348;
    --bg3: #3d3d55;
    --border: #454564;
    --border2: #5e5e80;
    --text: #e8e8ee;
    --text2: #c6c6d4;
    --text3: #a0a0b8;
    --text4: #7e7e98;
    --blue: #89b4fa;
    --blue-bg: rgba(137,180,250,0.14);
    --purple: #cba6f7;
    --green: #a6e3a1;
    --red: #f38ba8;
    --yellow: #f9e2af;
    --peach: #fab387;
    --R: 16px;
    --font: 'Inter','Noto Sans SC',-apple-system,sans-serif;
}

/* Font on body — let inheritance work */
body { font-family: var(--font); }
input, textarea, select { font-family: var(--font) !important; }
/* Preserve Material Symbols font on icon elements inside buttons */
.material-symbols-rounded,
.material-symbols-outlined,
[data-testid="stIcon"] span {
    font-family: "Material Symbols Rounded" !important;
    font-style: normal;
    -webkit-font-smoothing: antialiased;
}

.stApp { background: var(--bg0) !important; }
.block-container { padding: 1.2rem 2rem 2rem !important; max-width: 1000px; }
header[data-testid="stHeader"] { background: var(--bg0) !important; }
footer { display: none !important; }

/* RIGHT sidebar */
[data-testid="stAppViewContainer"] > div:first-child { flex-direction: row-reverse; }
section[data-testid="stSidebar"] {
    background: var(--bg1) !important;
    border-left: 1px solid var(--border) !important;
    border-right: none !important;
}
section[data-testid="stSidebar"] > div:first-child { padding: 1rem .8rem; }

/* Inputs */
.stTextInput > div > div > input,
.stTextArea > div > div > textarea {
    background: var(--bg2) !important;
    border: 1px solid var(--border) !important;
    border-radius: 12px !important;
    color: var(--text) !important;
    font-size: .88rem !important;
}
.stTextInput > div > div > input:focus,
.stTextArea > div > div > textarea:focus {
    border-color: var(--blue) !important;
    box-shadow: 0 0 0 2px rgba(137,180,250,.18) !important;
}
.stTextInput > div > div > input::placeholder,
.stTextArea > div > div > textarea::placeholder {
    color: transparent !important;
}

/* Select / Multi */
[data-baseweb="select"] > div, [data-baseweb="select"] > div > div {
    background: var(--bg2) !important;
    border-color: var(--border) !important;
    border-radius: 12px !important;
    color: var(--text) !important;
}
[data-baseweb="popover"] > div {
    background: var(--bg2) !important;
    border: 1px solid var(--border) !important;
    border-radius: 12px !important;
    box-shadow: 0 8px 24px rgba(0,0,0,.4) !important;
}
[data-baseweb="menu"] { background: var(--bg2) !important; }
[data-baseweb="menu"] li { background: var(--bg2) !important; color: var(--text2) !important; }
[data-baseweb="menu"] li:hover { background: var(--bg3) !important; }
[data-baseweb="tag"] { background: var(--blue-bg) !important; color: var(--blue) !important; border-radius: 8px !important; }
[data-baseweb="tag"] span { color: var(--blue) !important; }

/* Slider */
[data-baseweb="slider"] div[role="slider"] { background: var(--blue) !important; }

/* Labels */
.stTextInput label, .stTextArea label, .stSelectbox label,
.stMultiSelect label, .stSlider label, .stRadio label,
.stFileUploader label {
    font-size: .8rem !important;
    font-weight: 500 !important;
    color: var(--text3) !important;
}

/* Buttons */
.stButton > button[kind="primary"],
.stFormSubmitButton > button[kind="primary"] {
    background: var(--blue) !important;
    color: var(--bg0) !important;
    border: none !important;
    border-radius: 24px !important;
    font-weight: 600 !important;
    font-size: .88rem !important;
    padding: .55rem 1.5rem !important;
    transition: all .15s;
}
.stButton > button[kind="primary"]:hover,
.stFormSubmitButton > button[kind="primary"]:hover {
    background: #a6c8fc !important;
    transform: translateY(-1px);
    box-shadow: 0 4px 12px rgba(137,180,250,.3);
}
.stButton > button:not([kind="primary"]), .stDownloadButton > button {
    background: transparent !important;
    color: var(--blue) !important;
    border: 1px solid var(--border) !important;
    border-radius: 24px !important;
    font-weight: 500 !important;
    font-size: .84rem !important;
}
.stButton > button:not([kind="primary"]):hover, .stDownloadButton > button:hover {
    background: var(--blue-bg) !important;
    border-color: var(--blue) !important;
}

/* Tabs */
.stTabs [data-baseweb="tab-list"] { gap: 0; background: transparent; border-bottom: 1px solid var(--border); }
.stTabs [data-baseweb="tab"] {
    padding: 10px 20px;
    font-weight: 500;
    font-size: .88rem;
    color: var(--text4);
    border-bottom: 3px solid transparent;
    margin-bottom: -1px;
    border-radius: 0 !important;
    background: transparent !important;
}
.stTabs [aria-selected="true"] { color: var(--blue) !important; border-bottom-color: var(--blue) !important; font-weight: 600; }
.stTabs [data-baseweb="tab"]:hover { color: var(--text2); }

/* Expander */
[data-testid="stExpander"] {
    border: 1px solid var(--border) !important;
    border-radius: var(--R) !important;
    background: var(--bg1) !important;
}
[data-testid="stExpander"] details { border: none !important; }
[data-testid="stExpander"] summary {
    padding: 10px 14px !important;
    font-weight: 500 !important;
    font-size: .84rem !important;
    color: var(--text3) !important;
}

/* Radio */
.stRadio > div { gap: .5rem; }

/* File upload area styling */
[data-testid="stFileUploader"] section {
    border: 2px dashed var(--border) !important;
    border-radius: var(--R) !important;
    background: var(--bg1) !important;
}
[data-testid="stFileUploader"] section:hover { border-color: var(--blue) !important; }

/* Ensure components iframe never blocks interaction */
[data-testid="stHtml"] iframe,
iframe[title*="streamlit_components"] {
    pointer-events: none !important;
    position: absolute !important;
    width: 0 !important;
    height: 0 !important;
    overflow: hidden !important;
}

/* ═══ Custom HTML Components ═══ */

.auth-box { text-align: center; padding: 12vh 0 1.5rem; }
.auth-box .icon {
    display: inline-flex; width: 56px; height: 56px; border-radius: 50%;
    background: linear-gradient(135deg, var(--blue), var(--purple));
    align-items: center; justify-content: center;
    font-size: 1.5rem; margin-bottom: 14px;
    box-shadow: 0 4px 24px rgba(137,180,250,.35);
}
.auth-box h1 { font-size: 1.6rem; font-weight: 700; color: var(--text); margin: 0 0 4px; }
.auth-box p { color: var(--text4); font-size: .9rem; margin: 0; }

.auth-form {
    background: var(--bg1); border: 1px solid var(--border); border-radius: 20px;
    padding: 28px 32px 24px; box-shadow: 0 8px 32px rgba(0,0,0,.25);
}

.hd { display: flex; align-items: center; gap: 12px; padding: 2px 0 0; }
.hd .ic {
    width: 38px; height: 38px; border-radius: 50%;
    background: linear-gradient(135deg, var(--blue), var(--purple));
    display: flex; align-items: center; justify-content: center;
    font-weight: 800; font-size: .95rem; color: var(--bg0); flex-shrink: 0;
}
.hd h1 { font-size: 1.25rem; font-weight: 700; color: var(--text); margin: 0; }
.hd p { font-size: .8rem; color: var(--text4); margin: 2px 0 0; }

.sts { display: grid; grid-template-columns: repeat(5,1fr); gap: 8px; margin: 14px 0 18px; }
.st {
    background: var(--bg1); border: 1px solid var(--border); border-radius: 14px;
    padding: 12px 14px; transition: all .15s;
}
.st:hover { border-color: var(--border2); background: var(--bg2); }
.st .v { font-size: 1.1rem; font-weight: 700; color: var(--text); }
.st .k { font-size: .68rem; color: var(--text4); margin-top: 2px; text-transform: uppercase; letter-spacing: .04em; }

.ub {
    display: flex; align-items: center; gap: 8px; padding: 8px 10px;
    border-radius: 12px; background: var(--blue-bg); margin-bottom: 10px;
}
.ub .a {
    width: 30px; height: 30px; border-radius: 50%;
    background: linear-gradient(135deg, var(--blue), var(--purple));
    display: flex; align-items: center; justify-content: center;
    font-weight: 700; font-size: .8rem; color: var(--bg0); flex-shrink: 0;
}
.ub .n { font-weight: 600; font-size: .84rem; color: var(--text); }
.ub .i { font-size: .68rem; color: var(--text4); }

.sl { font-size: .62rem; font-weight: 700; text-transform: uppercase; letter-spacing: .1em; color: var(--text4); margin: 14px 0 4px; padding-left: 2px; }

.pipe { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin: 6px 0 12px; }
.pip { padding: 4px 12px; border-radius: 20px; font-size: .75rem; font-weight: 500; background: var(--bg2); color: var(--text3); white-space: nowrap; }
.pip-a { color: var(--text4); font-size: .6rem; }

.tip {
    display: flex; align-items: center; gap: 8px; padding: 10px 14px; border-radius: 12px;
    background: var(--blue-bg); color: var(--blue); font-size: .82rem; font-weight: 500;
    margin-bottom: 14px; border: 1px solid rgba(137,180,250,.18);
}

.ag {
    background: var(--bg1); border: 1px solid var(--border); border-radius: var(--R);
    padding: 14px 18px; margin-bottom: 10px; transition: all .15s;
}
.ag:hover { border-color: var(--border2); }
.ag-h { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
.ag-d { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
.ag-n { font-weight: 600; font-size: .84rem; color: var(--text); }
.ag-b { color: var(--text3); font-size: .83rem; line-height: 1.75; white-space: pre-wrap; word-break: break-word; }

.ch { background: var(--bg1); border: 1px solid var(--border); border-radius: var(--R); padding: 12px 16px; margin-bottom: 8px; }
.ch-t { font-size: .68rem; color: var(--text4); }
.ch-g { font-weight: 600; font-size: .84rem; color: var(--blue); margin: 3px 0 5px; }
.ch-b { color: var(--text3); font-size: .82rem; line-height: 1.6; white-space: pre-wrap; word-break: break-word; }

.wc { font-size: .74rem; color: var(--text4); padding: 4px 0 6px; }
.wc b { color: var(--text3); font-weight: 600; }
</style>
"""


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# State
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def _init():
    for k, v in {
        "chat_history": [], "versions": [], "image_captions": {},
        "latest_agent_outputs": [], "nickname": "guest", "room_id": "",
        "draft_text": "", "room_version": 0,
        "logged_in": False, "username": "", "display_name": "",
    }.items():
        if k not in st.session_state:
            st.session_state[k] = v


def _ver(text, note):
    st.session_state.versions.append(
        {"time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "note": note, "text": text}
    )


def _sync():
    rid = st.session_state.room_id.strip()
    if not rid:
        return False
    r = get_room(rid)
    if not r:
        return False
    st.session_state.draft_text = r.draft_text
    st.session_state.room_version = r.version
    return True


def _save(evt="manual_edit"):
    rid = st.session_state.room_id.strip()
    if not rid:
        st.error("请先加入房间")
        return False
    ok, latest = save_room_draft(
        room_id=rid, editor=st.session_state.nickname,
        draft_text=st.session_state.draft_text,
        expected_version=st.session_state.room_version, event_type=evt,
    )
    if ok and latest:
        st.session_state.room_version = latest.version
        return True
    if latest:
        st.warning(f"版本冲突 (v{latest.version}), 请先同步")
    else:
        st.error("保存失败")
    return False


def _docx(t):
    d = Document()
    for ln in t.splitlines():
        d.add_paragraph(ln)
    b = BytesIO(); d.save(b); return b.getvalue()


def _pdf(t):
    b = BytesIO(); c = canvas.Canvas(b, pagesize=A4); _, h = A4
    fn = "Helvetica"
    try:
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light")); fn = "STSong-Light"
    except Exception:
        pass
    c.setFont(fn, 11); y = h - 50
    for raw in t.splitlines():
        if y < 50:
            c.showPage(); c.setFont(fn, 11); y = h - 50
        c.drawString(50, y, (raw or " ")[:120]); y -= 18
    c.save(); return b.getvalue()


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Auth
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def pg_auth():
    st.markdown(
        '<div class="auth-box"><div class="icon">✦</div>'
        "<h1>M-Agent</h1><p>多模态智能体协同创作平台</p></div>",
        unsafe_allow_html=True,
    )
    _, c, _ = st.columns([1.2, 1.5, 1.2])
    with c:
        st.markdown('<div class="auth-form">', unsafe_allow_html=True)
        t1, t2 = st.tabs(["登录", "注册"])
        with t1:
            with st.form("login"):
                u = st.text_input("用户名", key="lu")
                p = st.text_input("密码", type="password", key="lp")
                go = st.form_submit_button("登 录", use_container_width=True, type="primary")
            if go:
                if not u.strip() or not p:
                    st.error("请填写用户名和密码")
                else:
                    ok, user = login(u.strip(), p)
                    if ok and user:
                        st.session_state.update(
                            logged_in=True, username=user.username,
                            display_name=user.display_name, nickname=user.display_name,
                        )
                        st.rerun()
                    else:
                        st.error("用户名或密码错误")
        with t2:
            with st.form("reg"):
                ru = st.text_input("用户名", key="ru")
                rn = st.text_input("昵称", key="rn")
                rp = st.text_input("密码", type="password", key="rp")
                rp2 = st.text_input("确认密码", type="password", key="rp2")
                go = st.form_submit_button("注 册", use_container_width=True, type="primary")
            if go:
                if not ru.strip() or not rp:
                    st.error("请填写用户名和密码")
                elif rp != rp2:
                    st.error("两次密码不一致")
                else:
                    ok, msg = register(ru.strip(), rn.strip(), rp)
                    st.success("注册成功, 请登录") if ok else st.error(msg)
        st.markdown("</div>", unsafe_allow_html=True)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Sidebar
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def pg_sidebar(orch):
    with st.sidebar:
        nm = st.session_state.display_name or st.session_state.username
        st.markdown(
            f'<div class="ub"><div class="a">{(nm[0] if nm else "?").upper()}</div>'
            f'<div><div class="n">{nm}</div><div class="i">@{st.session_state.username}</div></div></div>',
            unsafe_allow_html=True,
        )
        if st.button("退出登录", use_container_width=True):
            for k in list(st.session_state.keys()):
                del st.session_state[k]
            st.rerun()

        st.markdown('<div class="sl">模型</div>', unsafe_allow_html=True)
        st.text_input("模型", value="gemini-2.5-flash", disabled=True, label_visibility="collapsed")
        temp = st.slider("创造性", 0.1, 1.2, 0.7, 0.1)
        seq = st.multiselect(
            "智能体", list(AG.keys()),
            default=["director", "multimodal", "plot", "style", "editor"],
            format_func=lambda x: AG[x][0],
        )

        st.markdown('<div class="sl">房间</div>', unsafe_allow_html=True)
        st.session_state.nickname = (
            st.text_input("昵称", value=st.session_state.nickname).strip()
            or st.session_state.display_name or "guest"
        )
        rooms = list_rooms(50)
        sel = st.selectbox("选择", [""] + [r.room_id for r in rooms], index=0, label_visibility="collapsed")
        c1, c2 = st.columns(2)
        if c1.button("加入", use_container_width=True):
            if sel:
                st.session_state.room_id = sel
                _sync() and st.toast(f"已加入 {sel}")
            else:
                st.warning("请选择房间")
        if c2.button("同步", use_container_width=True):
            st.toast("已同步") if _sync() else st.warning("无房间")

        with st.expander("新建房间"):
            nid = st.text_input("房间ID", value="room-01")
            ntl = st.text_input("标题", value="协作项目")
            if st.button("创建", use_container_width=True):
                rid = nid.strip()
                if not rid:
                    st.error("ID不能为空")
                elif get_room(rid):
                    st.error("已存在")
                else:
                    rm = create_room(rid, ntl.strip() or "未命名", st.session_state.nickname)
                    st.session_state.update(room_id=rm.room_id, draft_text=rm.draft_text, room_version=rm.version)
                    st.toast(f"已创建 {rid}")

        if st.session_state.room_id:
            rm = get_room(st.session_state.room_id)
            if rm:
                st.caption(f"{rm.room_id} · v{rm.version} · {rm.last_editor or '-'}")

        st.markdown('<div class="sl">图片</div>', unsafe_allow_html=True)
        files = st.file_uploader("上传", type=["png","jpg","jpeg","webp"], accept_multiple_files=True, label_visibility="collapsed")
        if files and st.button("解析图片", use_container_width=True):
            for f in files:
                with st.spinner(f.name):
                    st.session_state.image_captions[f.name] = orch.describe_image(
                        image_bytes=f.read(), filename=f.name, mime_type=f.type or "image/jpeg"
                    )
            st.toast(f"已解析 {len(files)} 张")
        for n in st.session_state.image_captions:
            st.caption(f"· {n}")

    return temp, seq


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Helpers
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def _ag_html(name, content):
    label, icon, color = AG.get(name, (name, "🤖", "#888"))
    return (
        f'<div class="ag"><div class="ag-h">'
        f'<div class="ag-d" style="background:{color}"></div>'
        f'<div class="ag-n">{icon} {label}</div></div>'
        f'<div class="ag-b">{_html.escape(content)}</div></div>'
    )


def _pipe(seq):
    parts = []
    for i, a in enumerate(seq):
        parts.append(f'<span class="pip">{AG[a][1]} {AG[a][0]}</span>')
        if i < len(seq) - 1:
            parts.append('<span class="pip-a">→</span>')
    return '<div class="pipe">' + "".join(parts) + "</div>"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Pages
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def pg_chat(orch, seq):
    st.markdown(
        '<div class="tip">💡 右侧面板加入房间 → 上传图片 → 输入目标 → 启动协作 → 文稿页细修</div>',
        unsafe_allow_html=True,
    )
    goal = st.text_area("创作目标", height=90)
    ctx = build_multimodal_context(st.session_state.image_captions)
    if ctx:
        with st.expander("多模态上下文"):
            ctx = st.text_area("内容", value=ctx, height=100, label_visibility="collapsed")
    mode = st.radio("写入方式", ["追加", "覆盖"], horizontal=True)
    st.markdown(_pipe(seq), unsafe_allow_html=True)

    if st.button("启动智能体协作", type="primary", use_container_width=True):
        if not st.session_state.room_id:
            st.error("请先在右侧面板加入或创建房间")
        elif not goal.strip():
            st.error("请输入创作目标")
        elif not seq:
            st.error("请选择智能体")
        else:
            _run(orch, seq, goal.strip(), ctx or "", mode)
            return

    if st.session_state.latest_agent_outputs:
        for o in st.session_state.latest_agent_outputs:
            st.markdown(_ag_html(o.name, o.content), unsafe_allow_html=True)
    else:
        st.caption("输入目标后点击上方按钮开始协作")

    if st.session_state.chat_history:
        st.markdown("---")
        st.caption("历史记录")
        for e in reversed(st.session_state.chat_history[-6:]):
            st.markdown(
                f'<div class="ch"><div class="ch-t">{e["time"]}</div>'
                f'<div class="ch-g">{_html.escape(e["goal"])}</div>'
                f'<div class="ch-b">{_html.escape(e["result"][:400])}</div></div>',
                unsafe_allow_html=True,
            )


def _run(orch, seq, goal, ctx, mode):
    from agents import AgentOutput
    from prompts import AGENT_ROLES, SYSTEM_PROMPT

    prog = st.empty()
    boxes = {a: st.empty() for a in seq}
    outs = []
    for a in seq:
        prog.info(f"{AG[a][1]} **{AG[a][0]}** 协作中...")
        shared = (
            f"用户目标:\n{goal}\n\n当前文稿:\n{st.session_state.draft_text or '(空)'}\n\n"
            f"多模态上下文:\n{ctx or '(无)'}\n\n请基于你的角色产出可执行结果。"
        )
        prior = "\n\n".join(f"{o.name}: {o.content}" for o in outs) or "(无)"
        content = orch._call_llm(f"{SYSTEM_PROMPT}\n\n{AGENT_ROLES[a]}", f"{shared}\n\n前序结果:\n{prior}")
        outs.append(AgentOutput(name=a, content=content))
        boxes[a].markdown(_ag_html(a, content), unsafe_allow_html=True)

    prog.info("合成最终结果...")
    final = orch.synthesize_final(goal, st.session_state.draft_text, outs)
    prog.empty()
    if orch.last_error:
        st.warning("模型连接问题, 已使用离线结果")
    st.session_state.latest_agent_outputs = outs
    st.session_state.chat_history.append({"time": datetime.now().strftime("%H:%M:%S"), "goal": goal, "result": final})
    prev = st.session_state.draft_text.strip()
    st.session_state.draft_text = final if mode == "覆盖" else (f"{prev}\n\n{final}" if prev else final)
    _ver(st.session_state.draft_text, "智能体协作")
    if _save("agent_generate"):
        st.toast("已写入房间")


def pg_doc():
    t = st.session_state.draft_text
    lines = t.count("\n") + 1 if t.strip() else 0
    st.markdown(f'<div class="wc"><b>{len(t)}</b> 字符 · <b>{lines}</b> 行</div>', unsafe_allow_html=True)
    st.session_state.draft_text = st.text_area("文稿", value=t, height=460, label_visibility="collapsed")
    c1, c2, c3 = st.columns(3)
    if c1.button("保存到房间", type="primary", use_container_width=True):
        if _save("manual_edit"):
            _ver(st.session_state.draft_text, "手动保存")
            st.toast("已保存")
    if c2.button("同步最新", use_container_width=True):
        st.toast("已同步") if _sync() else st.warning("失败")
    if c3.button("清空", use_container_width=True):
        st.session_state.draft_text = ""
    if st.session_state.draft_text.strip():
        with st.expander("预览"):
            st.markdown(st.session_state.draft_text)


def pg_export():
    t = st.session_state.draft_text or ""
    if not t.strip():
        st.caption("文稿为空, 请先生成内容")
        return
    now = datetime.now().strftime("%Y%m%d-%H%M%S")
    c1, c2, c3 = st.columns(3)
    c1.download_button("Markdown", t.encode(), f"draft-{now}.md", "text/markdown", use_container_width=True)
    c2.download_button("Word文档", _docx(t), f"draft-{now}.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", use_container_width=True)
    c3.download_button("PDF文档", _pdf(t), f"draft-{now}.pdf", "application/pdf", use_container_width=True)


def pg_ver():
    vs = st.session_state.versions
    if not vs:
        st.caption("暂无版本")
    for i in range(len(vs) - 1, -1, -1):
        v = vs[i]
        with st.expander(f"v{i+1} · {v['time']} · {v['note']}"):
            st.text_area(f"v{i+1}", v["text"], 180, key=f"v_{i}")
    if st.session_state.room_id:
        st.markdown("---")
        for e in list_room_events(st.session_state.room_id, 20):
            st.caption(f"{e.created_at} · {e.actor} · {e.event_type}")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Main
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

_JS_I18N = """
<script>
(function(){
    var doc = window.parent.document;
    var map = {
        'Drag and drop file here': '拖拽文件到此处',
        'Drag and drop files here': '拖拽文件到此处',
        'Browse files': '浏览文件',
        'Limit 200MB per file': '每个文件最大 200MB',
        'Show password text': '显示密码',
        'Hide password text': '隐藏密码',
    };
    function patchTextNodes(root){
        var tw = doc.createTreeWalker(root, NodeFilter.SHOW_TEXT, null, false);
        while(tw.nextNode()){
            var n = tw.currentNode, v = n.textContent, c = false;
            for(var k in map){
                if(v.indexOf(k)!==-1){ v=v.replace(k,map[k]); c=true; }
            }
            if(c) n.textContent=v;
        }
    }
    function patchLeafEls(){
        doc.querySelectorAll('span, div, p, small, label, button').forEach(function(el){
            if(el.children.length===0){
                var t=el.textContent.trim();
                if(map[t]) el.textContent=map[t];
            }
        });
    }
    function patch(){
        try{ patchTextNodes(doc.body); patchLeafEls(); }catch(e){}
    }
    try{
        new MutationObserver(function(){ setTimeout(patch,60); })
            .observe(doc.body,{childList:true,subtree:true});
    }catch(e){}
    setInterval(patch,500);
    setTimeout(patch,100);
    setTimeout(patch,300);
})();
</script>
"""


def main():
    st.set_page_config(page_title="M-Agent", page_icon="✦", layout="wide")
    init_db(); init_users_table(); _init()
    st.markdown(_CSS, unsafe_allow_html=True)

    if not st.session_state.logged_in:
        pg_auth()
        return

    orch = LLMOrchestrator(model="gemini-2.5-flash", temperature=0.7)
    temp, seq = pg_sidebar(orch)
    orch.temperature = temp

    rid = st.session_state.room_id or "—"
    st.markdown(
        f'<div class="hd"><div class="ic">M</div>'
        f"<div><h1>M-Agent</h1><p>图像理解 · 智能体协作 · 多人共创 · 一键导出</p></div></div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<div class="sts">'
        f'<div class="st"><div class="v">{rid}</div><div class="k">房间</div></div>'
        f'<div class="st"><div class="v">{len(st.session_state.image_captions)}</div><div class="k">图片</div></div>'
        f'<div class="st"><div class="v">{len(st.session_state.chat_history)}</div><div class="k">轮次</div></div>'
        f'<div class="st"><div class="v">{len(st.session_state.versions)}</div><div class="k">快照</div></div>'
        f'<div class="st"><div class="v">{len(st.session_state.draft_text)}</div><div class="k">字数</div></div>'
        f"</div>",
        unsafe_allow_html=True,
    )

    t1, t2, t3, t4 = st.tabs(["协同对话", "共享文稿", "导出", "版本"])
    with t1: pg_chat(orch, seq)
    with t2: pg_doc()
    with t3: pg_export()
    with t4: pg_ver()

    if not orch.available:
        st.caption("离线模式 — 设置 .env 中 OPENAI_API_KEY 启用推理")

    st_components.html(_JS_I18N, height=0, scrolling=False)


if __name__ == "__main__":
    main()
