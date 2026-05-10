from __future__ import annotations

import html as _html
import re
from datetime import datetime
from io import BytesIO
from time import perf_counter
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
    cleanup_legacy_rooms,
    create_room,
    find_rooms_with_legacy_content,
    get_room,
    init_db,
    list_room_events,
    list_rooms,
    reset_room_state,
    save_room_draft,
)

AG = {
    "director":   ("任务规划", "🎯", "#2574a9"),
    "multimodal": ("看图提素材", "👁", "#db6f21"),
    "style":      ("润色语言", "✒️", "#5967d9"),
    "plot":       ("扩写内容", "📖", "#1f8f72"),
    "editor":     ("检查修改", "🔍", "#9e4ec4"),
}

GOAL_TEMPLATES = {
    "产品发布文案": (
        "围绕一款新产品写一篇发布文案，包含：\n"
        "1) 痛点与场景\n2) 核心卖点\n3) 功能亮点拆解\n4) 明确行动号召"
    ),
    "品牌故事短文": (
        "写一篇有情绪张力的品牌故事，要求：\n"
        "1) 有人物或用户视角\n2) 有冲突与转折\n3) 结尾回到品牌价值"
    ),
    "短视频脚本": (
        "输出一个 60-90 秒短视频脚本，含：\n"
        "1) 开场钩子（3秒）\n2) 镜头分段\n3) 旁白文案\n4) 结尾 CTA"
    ),
    "图像灵感扩写": (
        "请基于图像信息写一段可直接使用的创作文本，要求：\n"
        "1) 氛围强\n2) 细节具体\n3) 语言有节奏\n4) 可直接放入正文"
    ),
}

ROOM_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{3,32}$")
FALLBACK_ARTIFACT_MARKERS = (
    "【离线演示模式】未检测到 OPENAI_API_KEY",
    "可设置环境变量后切换到真实多智能体推理",
    "【在线模型调用失败，已切换到安全兜底结果】",
)

STUDENT_FLOW_STEPS = (
    ("1", "进入协作房间", "加入老师或同学创建的房间，也可以自己创建项目房间。"),
    ("2", "补充素材", "上传图片并解析，或直接输入文字需求，让素材成为创作线索。"),
    ("3", "选择角色协作", "任务规划、看图提素材、扩写内容、润色语言、检查修改等角色会分工生成内容。"),
    ("4", "编辑并导出", "在共享文稿里润色、保存版本，最后导出 Markdown、Word 或 PDF。"),
)

MODEL_OPTIONS = (
    "gemini-2.5-flash",
    "gemini-2.5-pro",
    "gemini-3-pro-preview",
    "gemini-3.1-pro-preview",
)

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# CSS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

_CSS = """
<style>
:root {
    --bg0: #f6f7fb;
    --bg-grad: radial-gradient(1200px 640px at 86% -18%, rgba(92, 131, 195, .15), transparent 58%),
               radial-gradient(820px 520px at -10% 110%, rgba(207, 219, 237, .7), transparent 64%),
               linear-gradient(180deg, #f7f8fc 0%, #f2f4f9 100%);
    --bg1: #ffffff;
    --bg2: #f4f6fb;
    --bg3: #edf1f8;
    --border: #d9e0ec;
    --border2: #c5d0e2;
    --text: #1f2e47;
    --text2: #344863;
    --text3: #4d647f;
    --text4: #6f839f;
    --blue: #3b67a8;
    --blue2: #2f568f;
    --blue-bg: rgba(59, 103, 168, 0.09);
    --orange: #d88a4b;
    --green: #2e8b63;
    --red: #d35d5d;
    --R: 18px;
    --Rsm: 12px;
    --font: "SF Pro Display","PingFang SC","Hiragino Sans GB","Microsoft YaHei","Segoe UI",sans-serif;
    --mono: "SF Mono","JetBrains Mono","Cascadia Code",ui-monospace,monospace;
    --shadow-sm: 0 2px 10px rgba(20, 35, 67, .06);
    --shadow-md: 0 8px 24px rgba(20, 35, 67, .09);
    --shadow-lg: 0 14px 36px rgba(20, 35, 67, .12);
    --ease: cubic-bezier(.2,.7,.2,1);
}

* { -webkit-font-smoothing: antialiased; -moz-osx-font-smoothing: grayscale; }
body { font-family: var(--font); color: var(--text); }
input, textarea, select, button { font-family: var(--font) !important; }

/* Ambient page background */
.stApp {
    background: var(--bg0) !important;
    background-image: var(--bg-grad) !important;
    background-attachment: fixed !important;
}
.stApp::before {
    content: ""; position: fixed; inset: 0; pointer-events: none;
    background:
        radial-gradient(720px 360px at 16% 4%, rgba(59, 103, 168, .05), transparent 70%),
        radial-gradient(540px 340px at 86% 94%, rgba(95, 137, 195, .05), transparent 72%);
    z-index: 0;
}
.block-container {
    padding: 1.1rem 1.8rem 2rem !important;
    max-width: 1120px;
    position: relative;
    z-index: 1;
}
header[data-testid="stHeader"] {
    background: transparent !important;
    height: 0 !important;
}
header[data-testid="stHeader"] * { display: none !important; }
[data-testid="stToolbar"],
[data-testid="stDecoration"],
[data-testid="stStatusWidget"],
[data-testid="stDeployButton"],
#MainMenu {
    display: none !important;
    visibility: hidden !important;
}
footer { display: none !important; }

/* Sidebar */
[data-testid="stAppViewContainer"] > div:first-child { flex-direction: row !important; }
section[data-testid="stSidebar"] {
    background: rgba(248, 250, 255, 0.92) !important;
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    border-left: 1px solid var(--border) !important;
    border-right: none !important;
    box-shadow: -2px 0 18px rgba(20, 35, 67, .08);
}
section[data-testid="stSidebar"] > div:first-child { padding: 1rem .85rem; }

/* Shared controls */
.main-scope .stTextInput > div > div > input,
.main-scope .stTextArea > div > div > textarea,
.auth-scope .stTextInput > div > div > input,
.auth-scope .stTextArea > div > div > textarea,
.stTextInput > div > div > input,
.stTextArea > div > div > textarea {
    background: var(--bg1) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--Rsm) !important;
    color: var(--text) !important;
    font-size: 1rem !important;
    line-height: 1.4;
    transition: all .2s var(--ease) !important;
}
.main-scope .stTextInput > div > div > input:hover,
.main-scope .stTextArea > div > div > textarea:hover,
.auth-scope .stTextInput > div > div > input:hover,
.auth-scope .stTextArea > div > div > textarea:hover,
.stTextInput > div > div > input:hover,
.stTextArea > div > div > textarea:hover {
    border-color: var(--border2) !important;
    background: #fcfdff !important;
}
.main-scope .stTextInput > div > div > input:focus,
.main-scope .stTextArea > div > div > textarea:focus,
.auth-scope .stTextInput > div > div > input:focus,
.auth-scope .stTextArea > div > div > textarea:focus,
.stTextInput > div > div > input:focus,
.stTextArea > div > div > textarea:focus {
    border-color: var(--blue) !important;
    box-shadow: 0 0 0 3px rgba(59, 103, 168, .14) !important;
    background: #ffffff !important;
}
.main-scope .stTextInput > div > div > input::placeholder,
.main-scope .stTextArea > div > div > textarea::placeholder,
.auth-scope .stTextInput > div > div > input::placeholder,
.auth-scope .stTextArea > div > div > textarea::placeholder,
.stTextInput > div > div > input::placeholder,
.stTextArea > div > div > textarea::placeholder,
section[data-testid="stSidebar"] .stTextInput > div > div > input::placeholder,
section[data-testid="stSidebar"] .stTextArea > div > div > textarea::placeholder {
    color: var(--text4) !important;
    opacity: 1 !important;
}

section[data-testid="stSidebar"] .stTextInput > div > div > input,
section[data-testid="stSidebar"] .stTextArea > div > div > textarea {
    background: #ffffff !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--Rsm) !important;
    color: var(--text) !important;
    box-shadow: none !important;
}
section[data-testid="stSidebar"] .stTextInput > div > div > input:disabled,
section[data-testid="stSidebar"] .stTextArea > div > div > textarea:disabled {
    color: var(--text2) !important;
    -webkit-text-fill-color: var(--text2) !important;
    opacity: 1 !important;
    background: #f7f9fe !important;
    border-color: #ccd8ea !important;
}

/* Select / Multi */
.main-scope [data-baseweb="select"] > div,
.main-scope [data-baseweb="select"] > div > div,
section[data-testid="stSidebar"] [data-baseweb="select"] > div,
section[data-testid="stSidebar"] [data-baseweb="select"] > div > div {
    background: #ffffff !important;
    border-color: var(--border) !important;
    border-radius: var(--Rsm) !important;
    color: var(--text) !important;
    transition: all .2s var(--ease);
}
[data-baseweb="select"] > div:hover { border-color: var(--border2) !important; }
[data-baseweb="popover"] > div {
    background: rgba(255,255,255,.98) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--Rsm) !important;
    box-shadow: var(--shadow-md) !important;
}
[data-baseweb="menu"] { background: transparent !important; }
[data-baseweb="menu"] li { background: transparent !important; color: var(--text2) !important; transition: background .15s; }
[data-baseweb="menu"] li:hover { background: var(--blue-bg) !important; color: var(--text) !important; }
[data-baseweb="tag"] { background: #eef3fc !important; color: var(--blue) !important; border-radius: 8px !important; border: 1px solid #d5e0f0 !important; }
[data-baseweb="tag"] span { color: var(--blue) !important; }

/* Slider */
[data-baseweb="slider"] div[role="slider"] {
    background: var(--blue) !important;
    box-shadow: 0 0 0 4px rgba(59, 103, 168, .14) !important;
}

/* Labels */
.stTextInput label, .stTextArea label, .stSelectbox label,
.stMultiSelect label, .stSlider label, .stRadio label,
.stFileUploader label {
    font-size: .86rem !important;
    font-weight: 500 !important;
    color: var(--text3) !important;
    letter-spacing: 0;
}

.main-scope [data-testid="stMarkdownContainer"] p,
.main-scope [data-testid="stMarkdownContainer"] li,
.main-scope [data-testid="stMarkdownContainer"] span,
.main-scope [data-testid="stMarkdownContainer"] label,
.main-scope [data-testid="stMarkdownContainer"] div,
.auth-scope [data-testid="stMarkdownContainer"] p,
.auth-scope [data-testid="stMarkdownContainer"] li,
.auth-scope [data-testid="stMarkdownContainer"] span,
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] li,
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] span {
    color: var(--text2) !important;
}
.main-scope h1, .main-scope h2, .main-scope h3,
.auth-scope h1, .auth-scope h2, .auth-scope h3,
section[data-testid="stSidebar"] h1,
section[data-testid="stSidebar"] h2,
section[data-testid="stSidebar"] h3 {
    color: var(--text) !important;
}
.main-scope code,
.auth-scope code,
section[data-testid="stSidebar"] code {
    background: #eef3fb !important;
    color: #24456f !important;
    border-radius: 8px;
    padding: .14rem .38rem;
}

/* Buttons */
.stButton > button[kind="primary"],
.stFormSubmitButton > button[kind="primary"] {
    background: linear-gradient(135deg, #5b84c5 0%, #4a73b3 100%) !important;
    color: #ffffff !important;
    border: none !important;
    border-radius: 999px !important;
    font-weight: 600 !important;
    font-size: .94rem !important;
    padding: .62rem 1.5rem !important;
    transition: all .25s var(--ease) !important;
    box-shadow: 0 4px 12px rgba(59, 103, 168, .22) !important;
    letter-spacing: 0;
}
.stButton > button[kind="primary"]:hover,
.stFormSubmitButton > button[kind="primary"]:hover {
    transform: translateY(-1px);
    box-shadow: 0 8px 18px rgba(59, 103, 168, .26) !important;
    filter: brightness(1.02);
}
.stButton > button[kind="primary"]:active,
.stFormSubmitButton > button[kind="primary"]:active { transform: translateY(0); }

.stButton > button:not([kind="primary"]), .stDownloadButton > button {
    background: #ffffff !important;
    color: var(--text2) !important;
    border: 1px solid var(--border) !important;
    border-radius: 999px !important;
    font-weight: 500 !important;
    font-size: .9rem !important;
    padding: .5rem 1.2rem !important;
    transition: all .2s var(--ease) !important;
}
.stButton > button:not([kind="primary"]):hover, .stDownloadButton > button:hover {
    background: var(--blue-bg) !important;
    border-color: #b9c9e0 !important;
    color: var(--blue2) !important;
    transform: translateY(-1px);
}

/* Tabs */
.main-scope .stTabs [data-baseweb="tab-list"] {
    gap: 4px;
    background: rgba(255,255,255,0.8);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 4px;
    width: fit-content;
    margin-bottom: 16px;
}
.main-scope .stTabs [data-baseweb="tab"] {
    padding: 9px 18px;
    font-weight: 500;
    font-size: .92rem;
    color: var(--text2);
    opacity: 1 !important;
    border: none !important;
    border-radius: 999px !important;
    background: transparent !important;
    transition: all .2s var(--ease);
}
.main-scope .stTabs [aria-selected="true"] {
    color: var(--blue2) !important;
    background: #edf3fc !important;
    box-shadow: inset 0 0 0 1px #cad7ea;
    font-weight: 600;
}
.main-scope .stTabs [data-baseweb="tab"]:hover:not([aria-selected="true"]) { color: var(--text2); background: rgba(246,249,254,.95) !important; }

.stTabs [data-baseweb="tab-list"] {
    gap: 4px;
    background: rgba(255,255,255,0.84);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 4px;
    width: fit-content;
    margin-bottom: 16px;
}
.stTabs [data-baseweb="tab"] {
    padding: 9px 18px;
    font-weight: 560;
    font-size: .92rem;
    color: var(--text2);
    opacity: 1 !important;
    border: none !important;
    border-radius: 999px !important;
    background: transparent !important;
    transition: all .2s var(--ease);
}
.stTabs [aria-selected="true"] {
    color: var(--blue2) !important;
    background: #edf3fc !important;
    box-shadow: inset 0 0 0 1px #cad7ea;
    font-weight: 700;
}
.stTabs [data-baseweb="tab"]:hover:not([aria-selected="true"]) {
    color: var(--text2);
    background: rgba(246,249,254,.95) !important;
}

.auth-scope .stTabs [data-baseweb="tab-list"] {
    width: 100%;
    background: #f2f5fb;
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 4px;
    gap: 4px;
}
.auth-scope .stTabs [data-baseweb="tab"] {
    min-height: 36px;
    border-radius: 999px !important;
    color: var(--text2);
    opacity: 1 !important;
    font-size: .98rem;
}
.auth-scope .stTabs [aria-selected="true"] {
    background: #ffffff !important;
    color: var(--blue2) !important;
    box-shadow: inset 0 0 0 1px #cdd9ec;
}
.auth-scope [data-baseweb="tab-panel"] { padding-top: 1rem; }

/* Expander */
[data-testid="stExpander"] {
    border: 1px solid var(--border) !important;
    border-radius: var(--R) !important;
    background: rgba(255,255,255,.9) !important;
    overflow: hidden;
}
[data-testid="stExpander"] details { border: none !important; }
[data-testid="stExpander"] summary {
    padding: 12px 16px !important;
    font-weight: 500 !important;
    font-size: .92rem !important;
    color: var(--text2) !important;
    transition: background .15s;
}
[data-testid="stExpander"] summary:hover { background: rgba(255,255,255,0.03) !important; }

/* Radio */
.stRadio > div { gap: .5rem; }
.stRadio label > div:first-child { background: var(--bg2) !important; }
.stCheckbox label p, .stCheckbox label span, .stCheckbox p {
    color: var(--text2) !important;
    font-size: .92rem !important;
    opacity: 1 !important;
}

/* File upload */
[data-testid="stFileUploader"] section,
[data-testid="stFileUploaderDropzone"] {
    border: 1.5px dashed var(--border2) !important;
    border-radius: var(--R) !important;
    background: #fbfcff !important;
    transition: all .2s var(--ease);
}
[data-testid="stFileUploader"] section:hover,
[data-testid="stFileUploaderDropzone"]:hover {
    border-color: var(--blue) !important;
    background: #f3f7ff !important;
}
[data-testid="stFileUploaderDropzoneInstructions"] span,
[data-testid="stFileUploaderDropzoneInstructions"] p,
[data-testid="stFileUploaderDropzoneInstructions"] small,
[data-testid="stFileUploaderDropzoneInstructions"] div {
    color: var(--text2) !important;
    font-size: .92rem !important;
    font-weight: 500 !important;
}
[data-testid="stFileUploader"] button,
[data-testid="stFileUploaderDropzone"] button {
    background: #ffffff !important;
    color: var(--text2) !important;
    border: 1px solid var(--border2) !important;
    border-radius: 10px !important;
    font-weight: 600 !important;
}
[data-testid="stFileUploader"] button:hover,
[data-testid="stFileUploaderDropzone"] button:hover {
    border-color: #a9bcda !important;
    color: var(--blue2) !important;
    background: #f8fbff !important;
}

/* Toast */
[data-testid="stToast"] {
    background: rgba(255,255,255,.95) !important;
    backdrop-filter: blur(12px);
    border: 1px solid var(--border2) !important;
    box-shadow: var(--shadow-lg) !important;
    border-radius: var(--Rsm) !important;
}

/* Scrollbar */
::-webkit-scrollbar { width: 10px; height: 10px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: rgba(48, 72, 113, .2); border-radius: 10px; border: 2px solid transparent; background-clip: padding-box; }
::-webkit-scrollbar-thumb:hover { background: rgba(48, 72, 113, .32); background-clip: padding-box; }

/* Ensure components iframe never blocks interaction */
[data-testid="stHtml"] iframe,
iframe[title*="streamlit_components"] {
    pointer-events: none !important;
    position: absolute !important;
    width: 0 !important;
    height: 0 !important;
    overflow: hidden !important;
}

/* Caption */
[data-testid="stCaptionContainer"], .stCaption { color: var(--text3) !important; font-size: .86rem !important; }

/* Info / warn / error boxes */
[data-testid="stAlert"] {
    border-radius: var(--Rsm) !important;
    border: 1px solid var(--border2) !important;
    background: rgba(255,255,255,.85) !important;
}
[data-testid="InputInstructions"] {
    display: none !important;
    visibility: hidden !important;
}

/* Animations */
@keyframes fadeIn { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: translateY(0); } }

/* Custom blocks */

.auth-box { text-align: center; padding: 11vh 0 1.5rem; animation: fadeIn .5s var(--ease); }
.auth-box .icon {
    display: inline-flex; width: 56px; height: 56px; border-radius: 16px;
    background: linear-gradient(135deg, #5f8fcd, #d99a61);
    align-items: center; justify-content: center;
    font-size: 1.4rem; margin-bottom: 14px; color: #ffffff;
    box-shadow: 0 8px 24px rgba(83, 116, 170, .18);
}
.auth-box h1 {
    font-size: 1.95rem; font-weight: 760; margin: 0 0 8px;
    color: #2f466c;
    letter-spacing: -.01em;
}
.auth-box p { color: var(--text2); font-size: 1rem; margin: 0; font-weight: 420; }

.auth-form {
    background: rgba(255,255,255,.94);
    border: 1px solid var(--border);
    border-radius: 20px;
    padding: 26px 26px 22px;
    box-shadow: var(--shadow-lg);
    animation: fadeIn .5s var(--ease) .1s backwards;
}

.auth-hero {
    background: linear-gradient(160deg, rgba(255,255,255,.95), rgba(244,248,255,.9));
    border: 1px solid var(--border);
    border-radius: 24px;
    padding: 28px 24px;
    box-shadow: var(--shadow-md);
}
.auth-hero h2 {
    margin: 0 0 10px;
    font-size: 1.35rem;
    font-weight: 760;
    color: var(--text);
    letter-spacing: -.01em;
}
.auth-hero p {
    margin: 0;
    color: var(--text2);
    line-height: 1.8;
    font-size: .98rem;
}
.hero-tags {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin: 16px 0 0;
}
.hero-tags span {
    background: #ffffff;
    color: var(--blue2);
    border: 1px solid #d8e2f1;
    border-radius: 999px;
    padding: 6px 12px;
    font-size: .84rem;
    font-weight: 600;
}
.hero-note {
    margin-top: 14px;
    padding: 10px 12px;
    border-radius: 12px;
    background: #f2f7ff;
    color: var(--text2);
    border: 1px solid #d8e4f5;
    font-size: .9rem;
}

.hd {
    display: flex; align-items: center; gap: 14px; padding: 6px 0 0;
    animation: fadeIn .4s var(--ease);
}
.hd .ic {
    width: 42px; height: 42px; border-radius: 12px;
    background: linear-gradient(135deg, #5f8fcd, #d99a61);
    display: flex; align-items: center; justify-content: center;
    font-weight: 700; font-size: 1rem; color: #ffffff; flex-shrink: 0;
    box-shadow: 0 6px 18px rgba(84, 120, 177, .2);
}
.hd h1 {
    font-size: 1.56rem; font-weight: 760; margin: 0;
    color: #2f466c;
    letter-spacing: -.01em;
}
.hd p { font-size: .93rem; color: var(--text3); margin: 4px 0 0; font-weight: 430; }

.sts {
    display: grid; grid-template-columns: repeat(5,1fr); gap: 10px;
    margin: 20px 0 22px;
    animation: fadeIn .4s var(--ease) .05s backwards;
}
.st {
    position: relative; overflow: hidden;
    background: var(--bg1); backdrop-filter: blur(12px);
    border: 1px solid var(--border); border-radius: var(--R);
    padding: 14px 16px; transition: all .25s var(--ease);
}
.st::before {
    content: ""; position: absolute; top: 0; left: 0; right: 0; height: 2px;
    background: linear-gradient(90deg, #7a9ac6, #c2d0e6);
    opacity: 0; transition: opacity .25s var(--ease);
}
.st:hover {
    border-color: var(--border2); transform: translateY(-2px);
    box-shadow: var(--shadow-md);
}
.st:hover::before { opacity: 1; }
.st .v {
    font-size: 1.2rem; font-weight: 700; color: var(--text);
    font-family: var(--font); letter-spacing: -.01em;
}
.st .k {
    font-size: .86rem; color: var(--text2); margin-top: 4px;
    font-weight: 550;
}

.ub {
    display: flex; align-items: center; gap: 10px; padding: 10px 12px;
    border-radius: var(--Rsm);
    background: #f3f7ff;
    border: 1px solid #d5e1f3;
    margin-bottom: 12px;
}
.ub .a {
    width: 34px; height: 34px; border-radius: 10px;
    background: linear-gradient(135deg, #5f8fcd, #7d9fce);
    display: flex; align-items: center; justify-content: center;
    font-weight: 800; font-size: .85rem; color: #ffffff; flex-shrink: 0;
    box-shadow: 0 3px 10px rgba(90, 129, 183, .2);
}
.ub .n { font-weight: 600; font-size: .86rem; color: var(--text); }
.ub .i { font-size: .8rem; color: var(--text3); margin-top: 1px; }

.sl {
    font-size: .86rem; font-weight: 650;
    color: var(--text3); margin: 18px 0 8px;
    padding-left: 2px; display: flex; align-items: center; gap: 6px;
}
.sl::before {
    content: ""; width: 3px; height: 10px; border-radius: 2px;
    background: linear-gradient(180deg, #86a4cf, #4e73af);
}

.pipe {
    display: flex; align-items: center; gap: 6px; flex-wrap: wrap;
    margin: 10px 0 14px; padding: 10px 12px;
    background: rgba(255,255,255,.62); border: 1px solid var(--border);
    border-radius: var(--Rsm);
}
.pip {
    padding: 6px 12px; border-radius: 999px; font-size: .84rem; font-weight: 520;
    background: #ffffff; color: var(--text2);
    border: 1px solid var(--border); white-space: nowrap;
    transition: all .2s var(--ease);
}
.pip:hover { background: var(--blue-bg); color: var(--blue); border-color: rgba(137,180,250,.3); }
.pip-a { color: var(--text3); font-size: .8rem; }

.tip {
    display: flex; align-items: center; gap: 10px; padding: 12px 16px;
    border-radius: var(--Rsm);
    background: #f4f8ff;
    color: var(--blue2); font-size: .95rem; font-weight: 620;
    margin-bottom: 16px;
    border: 1px solid #d5e1f2;
}

.ag {
    position: relative; overflow: hidden;
    background: var(--bg1);
    border: 1px solid var(--border); border-radius: var(--R);
    padding: 16px 20px 16px 22px; margin-bottom: 12px;
    transition: all .25s var(--ease);
    animation: fadeIn .35s var(--ease);
}
.ag::before {
    content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 3px;
    background: var(--ag-color, var(--blue));
}
.ag:hover {
    border-color: var(--border2); transform: translateX(2px);
    box-shadow: var(--shadow-sm);
}
.ag-h { display: flex; align-items: center; gap: 10px; margin-bottom: 10px; }
.ag-d {
    width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0;
    box-shadow: 0 0 0 3px rgba(85, 107, 140, .06), 0 0 8px currentColor;
}
.ag-n { font-weight: 700; font-size: .88rem; color: var(--text); letter-spacing: -.005em; }
.ag-b {
    color: var(--text2); font-size: .94rem; line-height: 1.78;
    white-space: pre-wrap; word-break: break-word;
}

.ch {
    background: var(--bg1);
    border: 1px solid var(--border); border-radius: var(--Rsm);
    padding: 12px 16px; margin-bottom: 10px; transition: all .2s var(--ease);
}
.ch:hover { border-color: var(--border2); background: var(--bg2); }
.ch-t {
    font-size: .8rem; color: var(--text3); font-family: var(--mono);
    letter-spacing: .02em;
}
.ch-g {
    font-weight: 650; font-size: .96rem; color: var(--blue2);
    margin: 4px 0 6px;
}
.ch-b {
    color: var(--text2); font-size: .92rem; line-height: 1.72;
    white-space: pre-wrap; word-break: break-word;
}

.wc {
    font-size: .88rem; color: var(--text3); padding: 8px 2px 12px;
    font-family: var(--mono); letter-spacing: .01em;
}
.wc b { color: var(--text2); font-weight: 600; }

.main-scope [data-testid="stChatMessage"] {
    border: 1px solid var(--border);
    border-radius: 14px;
    background: rgba(255,255,255,.82);
    padding: .35rem .7rem;
}
.main-scope [data-testid="stChatMessage"]:has([aria-label="assistant message"]) {
    border-left: 3px solid rgba(78, 116, 174, .44);
}
.main-scope [data-testid="stChatMessage"]:has([aria-label="user message"]) {
    border-left: 3px solid rgba(216, 138, 75, .52);
}
.main-scope [data-testid="stChatMessageContent"] p {
    color: var(--text2);
    line-height: 1.75;
}
.main-scope [data-testid="stChatMessageContent"],
.main-scope [data-testid="stChatMessageContent"] * {
    color: var(--text2) !important;
}
.main-scope [data-testid="stChatMessage"]:has([aria-label="user message"]) [data-testid="stChatMessageContent"],
.main-scope [data-testid="stChatMessage"]:has([aria-label="user message"]) [data-testid="stChatMessageContent"] * {
    color: var(--text) !important;
}
.main-scope [data-testid="stChatInput"] {
    background: #ffffff;
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 6px 8px;
    box-shadow: var(--shadow-sm);
    margin-top: 8px;
}
.main-scope [data-testid="stChatInput"] > div {
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
}
.main-scope [data-testid="stChatInput"] textarea {
    background: transparent !important;
    color: var(--text) !important;
    border: none !important;
    box-shadow: none !important;
    min-height: 28px !important;
}
.main-scope [data-testid="stChatInput"] textarea::placeholder {
    color: var(--text3) !important;
    opacity: 1 !important;
}
.main-scope [data-testid="stChatInput"] button {
    width: 34px !important;
    height: 34px !important;
    border-radius: 10px !important;
    border: 1px solid var(--border2) !important;
    background: #f4f7fd !important;
    color: var(--text3) !important;
    box-shadow: none !important;
}
.main-scope [data-testid="stChatInput"] button:hover {
    background: #eaf0fa !important;
    color: var(--blue2) !important;
    border-color: #adc0dd !important;
}
.main-scope [data-testid="stChatInput"] button:focus {
    box-shadow: 0 0 0 3px rgba(59, 103, 168, .12) !important;
}
.main-scope [data-testid="stChatInput"] button svg {
    fill: currentColor !important;
}
.main-scope [data-testid="stChatInput"] p {
    color: var(--text3) !important;
}

[data-testid="stChatInput"] {
    background: #ffffff !important;
    border: 1px solid var(--border2) !important;
    border-radius: 14px !important;
    box-shadow: var(--shadow-sm) !important;
}
[data-testid="stChatInput"] > div {
    background: #ffffff !important;
    border: none !important;
    box-shadow: none !important;
}
[data-testid="stChatInput"] [data-baseweb="textarea"],
[data-testid="stChatInput"] textarea {
    background: #ffffff !important;
    color: var(--text) !important;
    -webkit-text-fill-color: var(--text) !important;
}
[data-testid="stChatInput"] textarea::placeholder {
    color: var(--text3) !important;
    opacity: 1 !important;
}
[data-testid="stChatInput"] button {
    background: #edf3fd !important;
    color: var(--blue2) !important;
    border: 1px solid #c7d6ec !important;
}

.chk {
    display: flex; align-items: center; gap: 8px; margin-bottom: 8px;
    color: var(--text2); font-size: .92rem;
}
.chk-ok { color: var(--green); font-weight: 700; }
.chk-no { color: var(--red); font-weight: 700; }

.report {
    background: rgba(255,255,255,.86);
    border: 1px solid var(--border);
    border-radius: var(--Rsm);
    padding: 12px 14px;
    box-shadow: var(--shadow-sm);
    margin-bottom: 14px;
}
.report .r-title {
    font-size: .88rem;
    color: var(--text3);
    letter-spacing: 0;
    margin-bottom: 6px;
    font-weight: 650;
}
.report .r-item {
    font-size: .92rem;
    color: var(--text2);
    margin-top: 2px;
}
.report.is-online {
    background: linear-gradient(180deg, rgba(244, 251, 247, .98), rgba(255, 255, 255, .96));
    border-color: #cfe6d9;
}
.report.is-configured {
    background: linear-gradient(180deg, rgba(245, 248, 255, .98), rgba(255, 255, 255, .96));
    border-color: #d7e2f3;
}
.report.is-error {
    background: linear-gradient(180deg, rgba(255, 246, 244, .98), rgba(255, 255, 255, .96));
    border-color: #efc9bf;
}
.report.is-offline {
    background: linear-gradient(180deg, rgba(248, 249, 252, .98), rgba(255, 255, 255, .96));
    border-color: #d9e0ec;
}

.diag {
    margin: 0 0 18px;
    padding: 14px 16px;
    border-radius: 16px;
    border: 1px solid var(--border);
    background: rgba(255,255,255,.94);
    box-shadow: var(--shadow-sm);
}
.diag .d-title {
    font-size: .9rem;
    font-weight: 720;
    color: var(--text);
    margin-bottom: 6px;
}
.diag .d-body {
    color: var(--text2);
    line-height: 1.72;
    font-size: .95rem;
}
.diag .d-meta {
    margin-top: 8px;
    color: var(--text3);
    font-size: .84rem;
    font-family: var(--mono);
}
.diag.is-error {
    background: linear-gradient(180deg, rgba(255, 247, 244, .98), rgba(255,255,255,.97));
    border-color: #efcabf;
}
.diag.is-configured {
    background: linear-gradient(180deg, rgba(244, 248, 255, .98), rgba(255,255,255,.97));
    border-color: #d7e2f3;
}
.diag.is-offline {
    background: linear-gradient(180deg, rgba(248, 249, 252, .98), rgba(255,255,255,.97));
    border-color: #d9e0ec;
}

.quick-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
    margin: 0 0 18px;
}
.quick-card {
    padding: 14px 15px;
    border-radius: 16px;
    border: 1px solid var(--border);
    background: rgba(255,255,255,.86);
    box-shadow: var(--shadow-sm);
}
.quick-card .q-k {
    color: var(--text3);
    font-size: .82rem;
    margin-bottom: 5px;
}
.quick-card .q-v {
    color: var(--text);
    font-size: .98rem;
    font-weight: 680;
    line-height: 1.5;
}

.workspace-shell {
    background: rgba(255,255,255,.92);
    border: 1px solid var(--border);
    border-radius: 20px;
    padding: 14px 14px 8px;
    box-shadow: var(--shadow-md);
}

@media (max-width: 920px) {
    .block-container { padding: 1rem .95rem 1.8rem !important; }
    .sts { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
    .hd h1 { font-size: 1.24rem; }
    .hd p { font-size: .9rem; }
    .auth-form { padding: 22px 18px 18px; }
    .auth-hero { padding: 18px 16px; margin-bottom: 10px; }
    .main-scope [data-testid="stChatInput"] { padding: 4px 6px; }
    .quick-grid { grid-template-columns: 1fr; }
}

/* Student-first redesign */
.auth-shell {
    max-width: 1080px;
    margin: 0 auto;
    padding: 2.5vh 0 0;
}
.auth-unified {
    padding: 30px;
    border: 1px solid #ced9ea;
    border-radius: 34px;
    background:
        radial-gradient(520px 280px at 16% 8%, rgba(78, 116, 174, .12), transparent 70%),
        linear-gradient(135deg, rgba(255,255,255,.98), rgba(244,248,255,.9));
    box-shadow: 0 28px 80px rgba(31, 46, 71, .13);
}
[data-testid="stVerticalBlockBorderWrapper"] {
    padding: 30px !important;
    border-radius: 34px !important;
    border-color: #ced9ea !important;
    background:
        radial-gradient(520px 280px at 16% 8%, rgba(78, 116, 174, .12), transparent 70%),
        linear-gradient(135deg, rgba(255,255,255,.98), rgba(244,248,255,.9)) !important;
    box-shadow: 0 28px 80px rgba(31, 46, 71, .13) !important;
}
.auth-shell [data-testid="stVerticalBlockBorderWrapper"] {
    min-height: 820px;
    display: flex;
    align-items: center;
}
.auth-shell [data-testid="column"]:nth-of-type(2) {
    padding-top: 210px;
}
.auth-shell [data-testid="column"]:nth-of-type(2) [data-testid="stVerticalBlock"] {
    position: relative;
    max-width: 390px;
    margin: 0 auto;
}
.auth-shell [data-testid="column"]:nth-of-type(2) [data-testid="stVerticalBlock"]::before {
    content: "";
    position: absolute;
    inset: -24px -22px auto auto;
    width: 150px;
    height: 150px;
    border-radius: 999px;
    background: radial-gradient(circle, rgba(91,132,197,.22), transparent 68%);
    pointer-events: none;
}
.auth-kicker {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 7px 12px;
    border-radius: 999px;
    background: #eef5ff;
    border: 1px solid #d5e4f7;
    color: var(--blue2);
    font-size: .86rem;
    font-weight: 700;
    margin-bottom: 18px;
}
.auth-headline {
    font-size: clamp(2.35rem, 4.6vw, 4.05rem);
    line-height: 1.02;
    letter-spacing: -.05em;
    color: #17253d;
    margin: 0 0 18px;
    font-weight: 860;
}
.auth-subtitle {
    color: var(--text2);
    font-size: 1.02rem;
    line-height: 1.95;
    max-width: 620px;
    margin: 0 0 22px;
}
.auth-feature-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
    margin: 20px 0 18px;
}
.auth-feature-card,
.flow-card,
.intro-card,
.workspace-guide,
.student-panel {
    background: rgba(255,255,255,.9);
    border: 1px solid var(--border);
    border-radius: 18px;
    box-shadow: var(--shadow-sm);
}
.auth-feature-card {
    padding: 16px;
    background:
        linear-gradient(180deg, rgba(255,255,255,.98), rgba(248,251,255,.94));
    box-shadow: 0 12px 28px rgba(38, 61, 98, .08);
    transition: all .22s var(--ease);
}
.auth-feature-card:hover {
    transform: translateY(-2px);
    border-color: #bed0e8;
    box-shadow: 0 18px 34px rgba(38, 61, 98, .11);
}
.auth-feature-card b {
    display: block;
    color: var(--text);
    font-size: .95rem;
    margin-bottom: 4px;
}
.auth-feature-card span {
    display: block;
    color: var(--text3);
    font-size: .86rem;
    line-height: 1.6;
}
.flow-card {
    padding: 20px;
    margin-top: 18px;
    background: rgba(255,255,255,.74);
}
.flow-title {
    color: var(--text);
    font-weight: 760;
    margin-bottom: 12px;
}
.flow-row {
    display: grid;
    grid-template-columns: 34px 1fr;
    gap: 10px;
    align-items: start;
    padding: 11px 0;
    border-top: 1px solid #edf1f7;
}
.flow-row:first-of-type { border-top: none; }
.flow-index {
    width: 30px;
    height: 30px;
    border-radius: 10px;
    background: linear-gradient(135deg, #5f8fcd, #d99a61);
    color: #fff;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-weight: 800;
    font-size: .84rem;
}
.flow-row b {
    color: var(--text);
    font-size: .93rem;
}
.flow-row p {
    color: var(--text3) !important;
    margin: 3px 0 0 !important;
    font-size: .86rem;
    line-height: 1.6;
}
.auth-panel {
    background: rgba(255,255,255,.96);
    border: 1px solid #cfd9e9;
    border-radius: 28px;
    padding: 28px;
    box-shadow: 0 22px 70px rgba(32, 50, 82, .13);
}
.auth-form-card {
    background: rgba(255,255,255,.8);
    border: 1px solid #d7e1ef;
    border-radius: 24px;
    padding: 22px;
    box-shadow: 0 16px 46px rgba(37, 57, 89, .11);
}
.auth-card-spacer {
    height: 180px;
}
.auth-form-surface {
    padding: 8px 2px 0;
}
.auth-logo {
    display: flex;
    align-items: center;
    gap: 14px;
    margin-bottom: 26px;
    padding: 4px 4px 0;
}
.auth-logo-mark {
    width: 54px;
    height: 54px;
    border-radius: 17px;
    background: linear-gradient(135deg, #5f8fcd, #d99a61);
    color: #fff;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-weight: 860;
    box-shadow: 0 12px 28px rgba(79, 113, 170, .22);
}
.auth-logo h1 {
    margin: 0;
    font-size: 1.95rem;
    color: var(--text);
    letter-spacing: -.025em;
}
.auth-logo p {
    margin: 3px 0 0;
    color: var(--text3) !important;
}
.intro-card {
    padding: 18px;
    margin: 8px 0 12px;
}
.intro-card h3 {
    color: var(--text);
    margin: 0 0 8px;
}
.intro-card p,
.intro-card li {
    color: var(--text2) !important;
    line-height: 1.8;
}
.workspace-guide {
    padding: 18px 20px;
    margin: 18px 0;
}
.workspace-brief {
    margin: 18px 0 16px;
    padding: 20px;
    border-radius: 24px;
    border: 1px solid var(--border);
    background:
        radial-gradient(520px 220px at 95% 0%, rgba(91, 132, 197, .12), transparent 65%),
        rgba(255,255,255,.94);
    box-shadow: var(--shadow-md);
}
.brief-top {
    display: grid;
    grid-template-columns: 1.4fr .9fr;
    gap: 18px;
    align-items: start;
}
.brief-title {
    color: var(--text);
    font-weight: 800;
    font-size: 1.06rem;
    margin-bottom: 8px;
}
.brief-copy {
    color: var(--text2);
    font-size: .95rem;
    line-height: 1.75;
}
.brief-status {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
}
.brief-stat {
    border: 1px solid #d9e4f3;
    background: #f8fbff;
    border-radius: 14px;
    padding: 10px 12px;
}
.brief-stat b {
    display: block;
    color: var(--text);
    font-size: .98rem;
    line-height: 1.35;
    overflow-wrap: anywhere;
}
.brief-stat span {
    display: block;
    color: var(--text3);
    font-size: .78rem;
    font-weight: 650;
    margin-top: 3px;
}
.brief-flow {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 8px;
    margin-top: 14px;
}
.brief-step {
    display: flex;
    gap: 8px;
    align-items: center;
    border-radius: 14px;
    background: #ffffff;
    border: 1px solid #dde7f5;
    padding: 9px 10px;
    color: var(--text2);
    font-size: .84rem;
    font-weight: 650;
}
.brief-step i {
    width: 24px;
    height: 24px;
    border-radius: 8px;
    background: linear-gradient(135deg, #5f8fcd, #d99a61);
    color: #fff;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-style: normal;
    font-weight: 800;
    flex-shrink: 0;
}
.workspace-guide h3 {
    color: var(--text);
    margin: 0 0 10px;
    font-size: 1rem;
}
.step-strip {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px;
}
.step-pill {
    background: #f7faff;
    border: 1px solid #dce6f5;
    border-radius: 15px;
    padding: 12px;
}
.step-pill b {
    display: block;
    color: var(--blue2);
    font-size: .9rem;
    margin-bottom: 4px;
}
.step-pill span {
    color: var(--text3);
    font-size: .82rem;
    line-height: 1.55;
}
.student-panel {
    padding: 14px 16px;
    margin-bottom: 12px;
}
.panel-title {
    color: var(--text);
    font-weight: 760;
    margin-bottom: 8px;
}
.panel-muted {
    color: var(--text3);
    font-size: .9rem;
    line-height: 1.7;
}
.ready-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
    margin: 12px 0 16px;
}
.ready-item {
    background: #fbfdff;
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 12px;
}
.ready-item b {
    display: block;
    color: var(--text);
    margin-bottom: 4px;
}
.ready-item span {
    color: var(--text3);
    font-size: .86rem;
}
.sidebar-note {
    color: var(--text3);
    font-size: .84rem;
    line-height: 1.65;
    margin: -2px 0 8px;
}
@media (max-width: 920px) {
    .auth-shell { padding-top: 1vh; }
    .auth-feature-grid,
    .brief-top,
    .brief-status,
    .brief-flow,
    .step-strip,
    .ready-grid { grid-template-columns: 1fr; }
    .auth-unified { padding: 18px; border-radius: 24px; }
    .auth-shell [data-testid="stVerticalBlockBorderWrapper"] { min-height: auto; padding: 18px !important; }
    .auth-shell [data-testid="column"]:nth-of-type(2) { padding-top: 8px; }
    .auth-shell [data-testid="column"]:nth-of-type(2) [data-testid="stVerticalBlock"] { max-width: none; }
    .auth-card-spacer { height: 8px; }
    .auth-panel { padding: 20px; border-radius: 22px; }
    .auth-headline { font-size: 2.1rem; }
}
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
        "goal_input": "", "auto_write_room": True, "auto_snapshot": True,
        "last_run_report": {}, "last_synced_text": "", "last_saved_at": "",
        "room_title": "", "doc_live_preview": True,
        "new_room_id": "", "new_room_title": "协作项目",
        "model_name": "", "model_status_mode": "", "model_status_title": "",
        "model_status_detail": "", "model_status_raw_error": "",
        "model_last_success_at": "", "show_feature_intro": False,
    }.items():
        if k not in st.session_state:
            st.session_state[k] = v


def _rehydrate_orch_status(orch: LLMOrchestrator) -> None:
    orch.last_error = st.session_state.model_status_raw_error
    orch.last_success_at = st.session_state.model_last_success_at


def _remember_orch_status(orch: LLMOrchestrator) -> Dict[str, str]:
    snap = orch.status_snapshot()
    st.session_state.model_status_mode = snap["mode"]
    st.session_state.model_status_title = snap["title"]
    st.session_state.model_status_detail = snap["detail"]
    st.session_state.model_status_raw_error = snap["raw_error"]
    st.session_state.model_last_success_at = orch.last_success_at
    return snap


def _mode_label(mode: str) -> str:
    return {
        "online": "在线推理",
        "configured": "已配置待验证",
        "error": "在线配置异常",
        "offline": "离线演示",
    }.get(mode, "状态未知")


def _diagnostic_banner_html(snap: Dict[str, str]) -> str:
    return (
        f"<div class='diag is-{snap['mode']}'>"
        f"<div class='d-title'>{_html.escape(snap['title'])}</div>"
        f"<div class='d-body'>{_html.escape(snap['detail'])}</div>"
        f"<div class='d-meta'>provider={_html.escape(snap['provider'])}{_html.escape(snap['endpoint'])} · model={_html.escape(snap['model'])}</div>"
        "</div>"
    )


def _quick_status_cards(snap: Dict[str, str]) -> str:
    title = _html.escape(snap["title"])
    provider = _html.escape(snap["provider"])
    model = _html.escape(snap["model"])
    return (
        "<div class='quick-grid'>"
        f"<div class='quick-card'><div class='q-k'>当前推理状态</div><div class='q-v'>{title}</div></div>"
        f"<div class='quick-card'><div class='q-k'>模型服务</div><div class='q-v'>{provider}</div></div>"
        f"<div class='quick-card'><div class='q-k'>当前模型</div><div class='q-v'>{model}</div></div>"
        "</div>"
    )


def _ver(text, note):
    st.session_state.versions.append(
        {"time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "note": note, "text": text}
    )


def _has_fallback_artifact(text: str) -> bool:
    if not text:
        return False
    return any(marker in text for marker in FALLBACK_ARTIFACT_MARKERS)


def _context_safe_text(text: str, empty: str = "（空）") -> str:
    if not text or not text.strip():
        return empty
    if _has_fallback_artifact(text):
        return "（检测到历史离线/兜底结果，本轮已忽略该段上下文）"
    return text


def _clear_room_runtime_state() -> None:
    st.session_state.chat_history = []
    st.session_state.versions = []
    st.session_state.image_captions = {}
    st.session_state.latest_agent_outputs = []
    st.session_state.last_run_report = {}
    st.session_state.last_saved_at = ""
    st.session_state.ctx_edit = ""


def _enter_room(room_id: str) -> bool:
    _clear_room_runtime_state()
    st.session_state.room_id = room_id
    return _sync()


def _sync():
    rid = st.session_state.room_id.strip()
    if not rid:
        return False
    r = get_room(rid)
    if not r:
        return False
    st.session_state.draft_text = r.draft_text
    st.session_state.room_version = r.version
    st.session_state.last_synced_text = r.draft_text
    st.session_state.room_title = r.title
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
        st.session_state.last_synced_text = latest.draft_text
        st.session_state.last_saved_at = datetime.now().strftime("%H:%M:%S")
        st.session_state.room_title = latest.title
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


def _doc_stats(text: str) -> tuple[int, int, int, int]:
    if not text.strip():
        return 0, 0, 0, 0
    lines = text.count("\n") + 1
    cn_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    en_words = len(re.findall(r"[A-Za-z0-9_]+", text))
    total_words = cn_chars + en_words
    # 约 350 字/分钟，适配长文阅读预估
    read_minutes = max(1, round(total_words / 350))
    return len(text), lines, total_words, read_minutes


def _tidy_text(text: str) -> str:
    lines = [ln.rstrip() for ln in text.splitlines()]
    cleaned: List[str] = []
    blank_count = 0
    for ln in lines:
        if not ln.strip():
            blank_count += 1
            if blank_count > 1:
                continue
        else:
            blank_count = 0
        cleaned.append(ln)
    return "\n".join(cleaned).strip()


def _room_option_label(room) -> str:
    title = (room.title or "未命名")[:10]
    if len(room.title or "") > 10:
        title += "…"
    tm = room.updated_at[5:16] if len(room.updated_at) >= 16 else room.updated_at
    return f"{room.room_id} ｜ {title} ｜ v{room.version} ｜ {tm}"


def _student_flow_html(compact: bool = False) -> str:
    rows = []
    for idx, title, body in STUDENT_FLOW_STEPS:
        if compact:
            rows.append(
                f"<div class='step-pill'><b>{idx}. {_html.escape(title)}</b>"
                f"<span>{_html.escape(body)}</span></div>"
            )
        else:
            rows.append(
                f"<div class='flow-row'><span class='flow-index'>{idx}</span>"
                f"<div><b>{_html.escape(title)}</b><p>{_html.escape(body)}</p></div></div>"
            )
    if compact:
        return "<div class='step-strip'>" + "".join(rows) + "</div>"
    return "".join(rows)


def _workspace_brief_html(snap: Dict[str, str], rid: str, words: int, run_label: str) -> str:
    mode_tag = _mode_label(snap["mode"])
    stats = (
        ("房间", rid),
        ("模型", mode_tag),
        ("素材", f"{len(st.session_state.image_captions)} 张图片"),
        ("文稿", f"{words} 字"),
    )
    stat_html = "".join(
        f"<div class='brief-stat'><b>{_html.escape(value)}</b><span>{_html.escape(label)}</span></div>"
        for label, value in stats
    )
    flow_html = "".join(
        f"<div class='brief-step'><i>{idx}</i><span>{_html.escape(title)}</span></div>"
        for idx, title, _ in STUDENT_FLOW_STEPS
    )
    next_action = "先在左侧加入或创建房间" if not st.session_state.room_id else "在下方输入需求开始协作"
    if st.session_state.last_run_report:
        next_action = "继续编辑共享文稿或导出成果"
    return (
        "<div class='workspace-brief'>"
        "<div class='brief-top'>"
        "<div>"
        "<div class='brief-title'>今天的创作工作台</div>"
        f"<div class='brief-copy'>下一步：{_html.escape(next_action)}。"
        "所有功能仍在页面中：左侧管理房间、素材和协作偏好；下方完成生成、编辑、导出和版本恢复。</div>"
        "</div>"
        f"<div class='brief-status'>{stat_html}</div>"
        "</div>"
        f"<div class='brief-flow'>{flow_html}</div>"
        f"<div class='panel-muted' style='margin-top:10px'>最近协作：{_html.escape(run_label)} · 服务：{_html.escape(snap['provider'])} · 模型：{_html.escape(snap['model'])}</div>"
        "</div>"
    )


def _selected_model(default_model: str) -> str:
    current = (st.session_state.model_name or default_model or MODEL_OPTIONS[0]).strip()
    if current not in MODEL_OPTIONS:
        current = MODEL_OPTIONS[0]
    st.session_state.model_name = current
    return current


def _feature_intro_body() -> None:
    st.markdown(
        """
        <div class="intro-card">
            <h3>M-Agent 可以帮你做什么？</h3>
            <p>M-Agent 是面向学生的小组协作创作工具。你可以把课程作业、活动策划、短视频脚本、
            图文故事或项目说明交给不同智能角色共同处理，再把结果整理成共享文稿。</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("**推荐使用流程**")
    for idx, title, body in STUDENT_FLOW_STEPS:
        st.markdown(f"{idx}. **{title}**：{body}")
    st.markdown("**协作小提示**")
    st.markdown("多人共用同一个房间时，先点“同步最新”再编辑，可以减少覆盖同学内容的风险。")
    st.markdown("上传图片后请先解析图片，系统会把图片信息作为创作上下文加入本轮协作。")
    st.markdown("生成后可以在共享文稿中继续修改，并通过版本记录恢复重要节点。")


if hasattr(st, "dialog"):
    @st.dialog("M-Agent 功能介绍")
    def _feature_intro_dialog() -> None:
        _feature_intro_body()
else:
    _feature_intro_dialog = None


def _feature_intro_button(label: str = "功能介绍", key: str = "feature_intro") -> None:
    if st.button(label, key=key, use_container_width=True):
        if _feature_intro_dialog:
            _feature_intro_dialog()
        else:
            st.session_state.show_feature_intro = not st.session_state.show_feature_intro
    if not _feature_intro_dialog and st.session_state.get("show_feature_intro"):
        with st.expander("M-Agent 功能介绍", expanded=True):
            _feature_intro_body()


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Auth
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def pg_auth():
    st.markdown('<div class="auth-shell">', unsafe_allow_html=True)
    with st.container(border=True):
        left, right = st.columns([1.22, .78], gap="large")
        with left:
            st.markdown(
                """
                <div class="auth-kicker">学生协作创作平台</div>
                <h1 class="auth-headline">把灵感、图片和小组讨论整理成一篇好文稿</h1>
                <p class="auth-subtitle">
                    M-Agent 会把你的需求交给多个创作角色协同处理：有人负责结构，有人理解图片，
                    有人规划任务，有人看图提素材，有人扩写内容，也有人帮你润色和检查。适合课程作业、社团活动、短视频脚本和项目展示。
                </p>
                <div class="auth-feature-grid">
                    <div class="auth-feature-card"><b>多人房间</b><span>同学加入同一房间，共享文稿和协作记录。</span></div>
                    <div class="auth-feature-card"><b>多模态素材</b><span>上传图片后解析画面信息，让图片参与写作。</span></div>
                    <div class="auth-feature-card"><b>成果导出</b><span>生成后继续编辑，并导出 Markdown、Word 或 PDF。</span></div>
                </div>
                <div class="flow-card">
                    <div class="flow-title">推荐学习流程</div>
                """
                + _student_flow_html()
                + "</div>",
                unsafe_allow_html=True,
            )

        with right:
            st.markdown('<div class="auth-card-spacer"></div>', unsafe_allow_html=True)
            st.markdown(
                """
                <div class="auth-logo">
                    <div class="auth-logo-mark">M</div>
                    <div><h1>M-Agent</h1><p>登录后开始协作创作</p></div>
                </div>
                <div class="auth-form-surface"></div>
                """,
                unsafe_allow_html=True,
            )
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
                        if ok:
                            st.success("注册成功，请切换到登录页进入系统。")
                        else:
                            st.error(msg)
    st.markdown("</div>", unsafe_allow_html=True)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Sidebar
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def pg_sidebar(orch):
    with st.sidebar:
        affected_rooms = find_rooms_with_legacy_content()
        affected_room_ids = {room.room_id for room in affected_rooms}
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

        st.markdown('<div class="sl">房间</div>', unsafe_allow_html=True)
        st.markdown('<div class="sidebar-note">先进入房间，再开始多人协作。房间会保存共享文稿和版本。</div>', unsafe_allow_html=True)
        st.session_state.nickname = (
            st.text_input("协作昵称", value=st.session_state.nickname).strip()
            or st.session_state.display_name or "guest"
        )
        rooms = list_rooms(50)
        room_map = {r.room_id: r for r in rooms}
        opts = [""] + [r.room_id for r in rooms]
        current_rid = st.session_state.room_id
        if current_rid and current_rid not in room_map:
            opts.append(current_rid)
        idx = opts.index(current_rid) if current_rid in opts else 0
        sel = st.selectbox(
            "选择房间",
            opts,
            index=idx,
            label_visibility="collapsed",
            format_func=lambda rid: "请选择已有房间" if not rid else (
                _room_option_label(room_map[rid]) if rid in room_map else f"{rid} ｜ 当前会话"
            ),
        )
        c1, c2, c3 = st.columns(3)
        if c1.button("加入", use_container_width=True):
            if sel:
                if _enter_room(sel):
                    st.toast(f"已加入房间：{sel}")
                else:
                    st.warning("该房间不存在")
            else:
                st.warning("请选择房间")
        if c2.button("同步", use_container_width=True):
            if _sync():
                st.toast("已同步最新房间内容")
            else:
                st.warning("当前没有可同步的房间")
        if c3.button("刷新", use_container_width=True):
            st.rerun()

        if not st.session_state.new_room_id:
            st.session_state.new_room_id = f"room-{datetime.now().strftime('%m%d')}"
        with st.expander("新建房间", expanded=False):
            nid = st.text_input("房间编号", key="new_room_id", help="支持字母、数字、下划线、中划线，长度 3-32。")
            ntl = st.text_input("房间标题", key="new_room_title")
            if st.button("创建并进入", use_container_width=True):
                rid = nid.strip()
                if not rid:
                    st.error("房间编号不能为空")
                elif not ROOM_ID_RE.match(rid):
                    st.error("房间编号格式不合法，请使用 3-32 位字母/数字/下划线/中划线")
                elif get_room(rid):
                    st.error("该房间已存在")
                else:
                    rm = create_room(rid, ntl.strip() or "未命名", st.session_state.nickname)
                    _clear_room_runtime_state()
                    st.session_state.update(
                        room_id=rm.room_id,
                        draft_text=rm.draft_text,
                        room_version=rm.version,
                        room_title=rm.title,
                        last_synced_text=rm.draft_text,
                    )
                    st.toast(f"已创建并进入房间：{rid}")

        if st.session_state.room_id:
            rm = get_room(st.session_state.room_id)
            if rm:
                st.caption(f"当前房间：{rm.room_id} · {rm.title} · v{rm.version} · 最近编辑：{rm.last_editor or '-'}")

        st.markdown('<div class="sl">图片素材</div>', unsafe_allow_html=True)
        st.markdown('<div class="sidebar-note">图片会先被解析成文字线索，再加入协作上下文。</div>', unsafe_allow_html=True)
        files = st.file_uploader(
            "上传图片",
            type=["png", "jpg", "jpeg", "webp"],
            accept_multiple_files=True,
            label_visibility="collapsed",
        )
        if files:
            st.caption(f"已选择 {len(files)} 张图片")
        if files and st.button("解析图片素材", use_container_width=True):
            for f in files:
                with st.spinner(f.name):
                    st.session_state.image_captions[f.name] = orch.describe_image(
                        image_bytes=f.read(), filename=f.name, mime_type=f.type or "image/jpeg"
                    )
            _remember_orch_status(orch)
            st.toast(f"已解析 {len(files)} 张")
        if st.session_state.image_captions:
            with st.expander(f"已解析素材（{len(st.session_state.image_captions)}）", expanded=False):
                for n, c in st.session_state.image_captions.items():
                    brief = c.replace("\n", " ").strip()
                    st.caption(f"• {n}")
                    st.caption(brief[:80] + ("…" if len(brief) > 80 else ""))

        st.markdown('<div class="sl">协作偏好</div>', unsafe_allow_html=True)
        temp = st.slider("创造性", 0.1, 1.2, 0.7, 0.1)
        seq = st.multiselect(
            "协作角色", list(AG.keys()),
            default=["director", "multimodal", "plot", "style", "editor"],
            format_func=lambda x: AG[x][0],
        )
        st.session_state.auto_write_room = st.checkbox(
            "生成后自动写入房间",
            value=st.session_state.auto_write_room,
            help="开启后，每轮生成结束会自动保存到房间。",
        )
        st.session_state.auto_snapshot = st.checkbox(
            "保存时自动创建快照",
            value=st.session_state.auto_snapshot,
            help="开启后，手动保存和协作保存都会进入版本历史。",
        )

        st.markdown('<div class="sl">模型选择</div>', unsafe_allow_html=True)
        current_model = _selected_model(orch.model)
        model_index = MODEL_OPTIONS.index(current_model)
        st.session_state.model_name = st.selectbox(
            "选择模型",
            MODEL_OPTIONS,
            index=model_index,
            help="不同模型会影响生成速度、推理能力和输出质量。",
        )
        orch.model = st.session_state.model_name

        with st.expander("维护工具", expanded=False):
            if affected_rooms:
                st.warning(f"检测到 {len(affected_rooms)} 个受污染房间")
                st.caption("、".join(sorted(affected_room_ids)))
                if st.button("清理所有受污染房间", use_container_width=True):
                    cleaned = cleanup_legacy_rooms(
                        actor=st.session_state.nickname,
                        clear_events=True,
                    )
                    cleaned_ids = {room.room_id for room in cleaned}
                    if st.session_state.room_id in cleaned_ids:
                        _clear_room_runtime_state()
                        _sync()
                    st.success(f"已清理 {len(cleaned)} 个房间")
                    st.rerun()
            else:
                st.caption("当前未检测到受污染房间。")

            if st.session_state.room_id:
                st.caption("当前房间维护")
                if st.button("重置当前房间并清空历史", use_container_width=True):
                    room = reset_room_state(
                        st.session_state.room_id,
                        actor=st.session_state.nickname,
                        clear_events=True,
                    )
                    if room:
                        _clear_room_runtime_state()
                        _sync()
                        st.toast(f"已重置房间：{room.room_id}")
                        st.rerun()
                    st.error("当前房间重置失败")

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
    snap = orch.status_snapshot()
    if snap["mode"] in ("offline", "error"):
        st.markdown(_diagnostic_banner_html(snap), unsafe_allow_html=True)
    if _has_fallback_artifact(st.session_state.draft_text):
        st.warning("当前文稿包含历史离线/兜底结果，本轮协作会自动忽略这部分上下文；建议使用侧边栏“维护工具”清理房间。")
    st.markdown(
        """
        <div class="student-panel">
            <div class="panel-title">开始创作</div>
            <div class="panel-muted">先确认准备状态，再输入你的创作需求。系统会按当前角色流程协作生成，并自动写入共享文稿。</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    ctx = build_multimodal_context(st.session_state.image_captions)
    if "ctx_edit" not in st.session_state:
        st.session_state.ctx_edit = ctx
    if ctx and not st.session_state.ctx_edit.strip():
        st.session_state.ctx_edit = ctx

    tpl_opt = ["不使用模板"] + list(GOAL_TEMPLATES.keys())
    tpl = st.selectbox("选择创作模板（可选）", tpl_opt, key="goal_template")
    if tpl != "不使用模板":
        st.caption("发送需求时会自动合并该模板，适合还不知道怎么组织任务的同学。")
        st.text_area("模板内容", GOAL_TEMPLATES[tpl], height=100, disabled=True)

    checks = [
        ("房间", "已加入" if st.session_state.room_id else "请先在侧边栏加入或创建房间", bool(st.session_state.room_id)),
        ("协作角色", f"已选择 {len(seq)} 个角色" if seq else "请至少选择一个角色", bool(seq)),
        ("素材", f"已解析 {len(st.session_state.image_captions)} 张图片" if st.session_state.image_captions else "可选：上传图片增强创作", True),
    ]
    st.markdown(
        "<div class='ready-grid'>"
        + "".join(
            f"<div class='ready-item'><b>{_html.escape(name)}</b><span>{_html.escape(detail)}</span></div>"
            for name, detail, _ in checks
        )
        + "</div>",
        unsafe_allow_html=True,
    )

    if st.session_state.last_run_report:
        rp = st.session_state.last_run_report
        st.markdown(
            "<div class='report'>"
            "<div class='r-title'>最近一次协作</div>"
            f"<div class='r-item'>完成时间：{rp.get('time', '-')}</div>"
            f"<div class='r-item'>耗时：{rp.get('seconds', '-') } 秒 · 参与角色：{rp.get('agents', '-') } 个</div>"
            f"<div class='r-item'>写入方式：{rp.get('mode', '-') } · 自动保存：{'已开启' if rp.get('saved') else '未开启'}</div>"
            "</div>",
            unsafe_allow_html=True,
        )

    if st.session_state.chat_history:
        for e in st.session_state.chat_history[-8:]:
            with st.chat_message("user"):
                st.markdown(e["goal"])
            with st.chat_message("assistant"):
                st.markdown("### 最终结果")
                st.markdown(e["result"])
                agent_details = e.get("agents") or []
                if agent_details:
                    with st.expander("协作过程（角色产出，不写入文稿）", expanded=False):
                        st.caption("以下内容用于说明各角色如何协作形成最终结果，默认不展示，也不会自动写入共享文稿。")
                        for a in agent_details:
                            st.markdown(_ag_html(a["name"], a["content"]), unsafe_allow_html=True)
                st.caption(f'时间：{e["time"]}')
    else:
        with st.chat_message("assistant"):
            st.markdown("欢迎使用协同创作。你可以输入课程作业、故事构思、活动方案或短视频脚本需求，我会组织多角色协作生成可编辑文本。")

    user_goal = st.chat_input("请输入你的创作需求，按回车开始协作")
    if not user_goal:
        return

    goal = user_goal.strip()
    if not st.session_state.room_id:
        st.error("请先在侧边栏加入或创建房间。")
        return
    if not goal:
        st.warning("请输入有效的创作需求。")
        return
    if not seq:
        st.warning("请先选择至少一个协作角色。")
        return

    tpl = st.session_state.get("goal_template", "不使用模板")
    if tpl != "不使用模板":
        goal = f"{GOAL_TEMPLATES[tpl]}\n\n补充要求：{goal}"

    mode = st.session_state.get("write_mode", "追加")
    ctx_used = st.session_state.get("ctx_edit", "") if ctx else ""
    _run(orch, seq, goal, ctx_used, mode, display_goal=user_goal.strip())
    st.rerun()


def pg_materials(seq):
    ctx = build_multimodal_context(st.session_state.image_captions)
    if "ctx_edit" not in st.session_state:
        st.session_state.ctx_edit = ctx
    if ctx and not st.session_state.ctx_edit.strip():
        st.session_state.ctx_edit = ctx

    st.markdown(
        """
        <div class="student-panel">
            <div class="panel-title">素材与协作设置</div>
            <div class="panel-muted">这里集中管理图片线索、角色流程和写入方式。上传图片请在左侧栏完成，解析结果会显示在这里。</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("**当前角色流程**")
    st.markdown(_pipe(seq), unsafe_allow_html=True)
    st.radio("生成结果写入共享文稿的方式", ["追加", "覆盖"], horizontal=True, key="write_mode")

    if st.session_state.image_captions:
        st.markdown("**图片解析结果**")
        for name, caption in st.session_state.image_captions.items():
            with st.expander(name, expanded=False):
                st.markdown(caption)
        st.session_state.ctx_edit = st.text_area(
            "多模态上下文（可编辑）",
            value=st.session_state.ctx_edit,
            height=180,
            help="你可以删减或补充图片线索，下一轮协作会使用这里的内容。",
        )
    else:
        st.info("还没有解析图片。可以在左侧栏上传图片并点击“解析图片素材”，也可以直接用文字需求开始创作。")


def _run(orch, seq, goal, ctx, mode, display_goal: str | None = None):
    from agents import AgentOutput
    from prompts import AGENT_ROLES, SYSTEM_PROMPT

    started = perf_counter()
    prog = st.empty()
    pbar = st.progress(0.0)
    outs = []
    safe_draft = _context_safe_text(st.session_state.draft_text)
    safe_ctx = _context_safe_text(ctx, empty="（无）")
    total = len(seq) + 1
    for idx, a in enumerate(seq, start=1):
        prog.info(f"{AG[a][1]} {AG[a][0]} 正在处理（{idx}/{len(seq)}）…")
        shared = (
            f"用户目标:\n{goal}\n\n当前文稿:\n{safe_draft}\n\n"
            f"多模态上下文:\n{safe_ctx}\n\n请基于你的角色产出可执行结果。"
        )
        prior = "\n\n".join(
            f"{o.name}: {_context_safe_text(o.content, empty='（无）')}"
            for o in outs
        ) or "(无)"
        content = orch._call_llm(f"{SYSTEM_PROMPT}\n\n{AGENT_ROLES[a]}", f"{shared}\n\n前序结果:\n{prior}")
        outs.append(AgentOutput(name=a, content=content))
        pbar.progress(min(idx / total, 0.92))

    prog.info("正在汇总最终结果…")
    synthesis_outs = [
        AgentOutput(name=o.name, content=_context_safe_text(o.content, empty="（无）"))
        for o in outs
    ]
    final = orch.synthesize_final(goal, safe_draft, synthesis_outs)
    pbar.progress(1.0)
    prog.empty()
    pbar.empty()
    snap = _remember_orch_status(orch)
    if snap["mode"] == "error":
        st.warning(f"{snap['title']}：{snap['detail']}")
    st.session_state.latest_agent_outputs = outs
    st.session_state.chat_history.append(
        {
            "time": datetime.now().strftime("%H:%M:%S"),
            "goal": display_goal or goal,
            "result": final,
            "agents": [{"name": o.name, "content": o.content} for o in outs],
        }
    )
    prev = st.session_state.draft_text.strip()
    st.session_state.draft_text = final if mode == "覆盖" else (f"{prev}\n\n{final}" if prev else final)
    if st.session_state.auto_snapshot:
        _ver(st.session_state.draft_text, "智能体协作")

    auto_saved = False
    if st.session_state.auto_write_room:
        auto_saved = _save("agent_generate")
        if auto_saved:
            st.toast("已自动写入房间")

    elapsed = round(perf_counter() - started, 2)
    st.session_state.last_run_report = {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "seconds": elapsed,
        "agents": len(seq),
        "mode": mode,
        "saved": auto_saved,
    }


def pg_doc():
    st.session_state.draft_text = st.text_area(
        "共享文稿",
        value=st.session_state.draft_text,
        height=460,
        label_visibility="collapsed",
    )
    if _has_fallback_artifact(st.session_state.draft_text):
        st.warning("当前文稿仍包含历史离线/兜底结果。建议先使用侧边栏“维护工具”清理房间，再继续正式协作。")
    chars, lines, words, mins = _doc_stats(st.session_state.draft_text)
    st.markdown(
        f'<div class="wc"><b>{words}</b> 总字数 · <b>{chars}</b> 字符 · <b>{lines}</b> 行 · 预计阅读 <b>{mins}</b> 分钟</div>',
        unsafe_allow_html=True,
    )

    c1, c2, c3, c4 = st.columns(4)
    if c1.button("保存到房间", type="primary", use_container_width=True):
        if _save("manual_edit"):
            if st.session_state.auto_snapshot:
                _ver(st.session_state.draft_text, "手动保存")
            st.toast("已保存")
    if c2.button("同步最新", use_container_width=True):
        if _sync():
            st.toast("已同步最新内容")
        else:
            st.warning("同步失败，请先确认房间状态")
    if c3.button("智能排版", use_container_width=True):
        st.session_state.draft_text = _tidy_text(st.session_state.draft_text)
        st.toast("已完成排版优化")
    if c4.button("清空", use_container_width=True):
        st.session_state.draft_text = ""

    dirty = bool(st.session_state.room_id and st.session_state.draft_text != st.session_state.last_synced_text)
    if dirty:
        st.warning("当前文稿有未同步修改，建议保存到房间后再离开。")
    elif st.session_state.room_id:
        st.caption("当前文稿已与房间保持同步。")

    st.session_state.doc_live_preview = st.checkbox(
        "显示 Markdown 预览",
        value=st.session_state.doc_live_preview,
    )
    if st.session_state.doc_live_preview and st.session_state.draft_text.strip():
        with st.expander("预览", expanded=False):
            st.markdown(st.session_state.draft_text)


def pg_export():
    t = st.session_state.draft_text or ""
    if not t.strip():
        st.caption("文稿为空，请先在协同对话或共享文稿页生成内容。")
        return
    prefix = st.text_input("导出文件名前缀", value="协作文稿")
    prefix = (prefix or "协作文稿").strip()
    now = datetime.now().strftime("%Y%m%d-%H%M%S")
    c1, c2, c3 = st.columns(3)
    c1.download_button("下载 Markdown 文件", t.encode(), f"{prefix}-{now}.md", "text/markdown", use_container_width=True)
    c2.download_button(
        "下载 Word 文档",
        _docx(t),
        f"{prefix}-{now}.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        use_container_width=True,
    )
    c3.download_button("下载 PDF 文档", _pdf(t), f"{prefix}-{now}.pdf", "application/pdf", use_container_width=True)


def pg_ver():
    evt_map = {
        "create_room": "创建房间",
        "manual_edit": "手动保存",
        "agent_generate": "智能体生成",
        "restore_version": "恢复版本",
        "maintenance_reset": "维护重置",
    }
    vs = st.session_state.versions
    if not vs:
        st.caption("暂无版本")
    for i in range(len(vs) - 1, -1, -1):
        v = vs[i]
        with st.expander(f"v{i+1} · {v['time']} · {v['note']}"):
            st.text_area(f"版本内容 v{i+1}", v["text"], 180, key=f"v_{i}", disabled=True)
            if st.button(f"恢复到当前文稿 v{i+1}", key=f"restore_v_{i}", use_container_width=True):
                st.session_state.draft_text = v["text"]
                st.toast(f"已恢复 v{i+1}，请前往“共享文稿”确认并保存。")
    if st.session_state.room_id:
        st.markdown("---")
        st.caption("房间协作事件")
        for e in list_room_events(st.session_state.room_id, 20):
            evt = evt_map.get(e.event_type, e.event_type)
            payload = e.payload
            if payload.startswith("len="):
                payload = f"文稿长度 {payload.replace('len=', '')}"
            st.caption(f"{e.created_at} · {e.actor} · {evt} · {payload}")


def pg_results():
    st.markdown(
        """
        <div class="student-panel">
            <div class="panel-title">导出与版本</div>
            <div class="panel-muted">完成创作后，在这里下载成果文件；如果需要回到之前的内容，可以从版本记录恢复。</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    export_tab, version_tab = st.tabs(["导出成果", "版本记录"])
    with export_tab:
        pg_export()
    with version_tab:
        pg_ver()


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
        'Press Enter to submit form': '',
    };
    var hiddenPatterns = [
        'Press Enter to submit form',
        'Press Enter to apply',
        'Press Enter to submit',
    ];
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
    function hideInternalHints(){
        doc.querySelectorAll('span, div, p, small').forEach(function(el){
            if(el.children.length!==0) return;
            var t=(el.textContent || '').trim();
            for(var i=0; i<hiddenPatterns.length; i++){
                if(t.indexOf(hiddenPatterns[i]) !== -1){
                    el.textContent='';
                    el.style.display='none';
                    el.style.visibility='hidden';
                    return;
                }
            }
        });
    }
    function patch(){
        try{ patchTextNodes(doc.body); patchLeafEls(); hideInternalHints(); }catch(e){}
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
        st_components.html(_JS_I18N, height=0, scrolling=False)
        return

    model_override = st.session_state.model_name or None
    orch = LLMOrchestrator(model=model_override, temperature=0.7)
    _rehydrate_orch_status(orch)
    temp, seq = pg_sidebar(orch)
    orch.temperature = temp
    snap = orch.status_snapshot()

    rid = st.session_state.room_id or "—"
    _, _, words, _ = _doc_stats(st.session_state.draft_text)
    run_label = "已完成" if st.session_state.last_run_report else "待开始"
    head_left, head_right = st.columns([.78, .22], vertical_alignment="center")
    with head_left:
        st.markdown(
            f'<div class="hd"><div class="ic">M</div>'
            f"<div><h1>M-Agent 学生协作创作台</h1><p>功能集中在一个工作台里：进入房间、补充素材、生成文稿、编辑导出。</p></div></div>",
            unsafe_allow_html=True,
        )
    with head_right:
        _feature_intro_button("功能介绍", key="main_feature_intro")

    st.markdown(_workspace_brief_html(snap, rid, words, run_label), unsafe_allow_html=True)

    t1, t2, t3, t4 = st.tabs(["开始创作", "素材与协作", "共享文稿", "导出与版本"])
    with t1:
        pg_chat(orch, seq)
    with t2:
        pg_materials(seq)
    with t3:
        pg_doc()
    with t4:
        pg_results()

    if snap["mode"] == "offline":
        st.caption("当前为离线演示模式。配置 .env 中的 OPENAI_API_KEY / OPENAI_BASE_URL / OPENAI_MODEL 后可切换到在线推理。")
    elif snap["mode"] == "configured":
        st.caption("接口配置已读取，可以直接发起一次协作完成在线验证。")
    elif snap["mode"] == "error":
        st.caption(f"最近一次在线调用失败：{snap['detail']}")

    st_components.html(_JS_I18N, height=0, scrolling=False)


if __name__ == "__main__":
    _ = main()
