"""
AI HUB - Multi-Agent AI Platform (Streamlit)
Features: anime mascot agents, 3D Lab (three.js), analytics, working agent outputs, DSA lab.
Needs ai_hub.py in the same folder.   Run:  python -m streamlit run streamlit_app.py
"""
import base64
import colorsys
import hashlib
import io
import html as H
import json
import math
import random
import re
import time
import urllib.parse
from functools import lru_cache

import pandas as pd
import streamlit as st

from ai_hub import HashMap, MasterAgent, binary_search_iter, binary_search_rec


def get_supabase_client():
    """Create a Supabase client from Streamlit Secrets; never hard-code credentials."""
    try:
        from supabase import create_client
        url = st.secrets.get("SUPABASE_URL", "").strip()
        key = st.secrets.get("SUPABASE_KEY", "").strip()
        if not url or not key:
            return None
        client = create_client(url, key)
        token = st.session_state.get("sb_access_token")
        refresh = st.session_state.get("sb_refresh_token")
        if token and refresh:
            try:
                client.auth.set_session(token, refresh)
            except Exception:
                st.session_state.pop("sb_access_token", None)
                st.session_state.pop("sb_refresh_token", None)
                st.session_state.pop("sb_user", None)
                return None
        return client
    except Exception:
        return None


def render_auth_gate():
    """Show login/signup before the private AI Hub workspace."""
    client = get_supabase_client()
    if client is None:
        st.error("Supabase connection is not ready. Check SUPABASE_URL and SUPABASE_KEY in Streamlit Secrets, then reboot the app.")
        st.stop()

    st.markdown("<div style='max-width:620px;margin:7vh auto 0;text-align:center'>"
                "<h1 style='color:white'>✨ AI Hub</h1>"
                "<p style='color:#a9b1e6'>Sign in to save your conversations securely.</p></div>",
                unsafe_allow_html=True)
    left, center, right = st.columns([1, 2, 1])
    with center:
        mode = st.radio("Choose", ["Login", "Sign up"], horizontal=True, label_visibility="collapsed")
        email = st.text_input("Email", key="auth_email")
        password = st.text_input("Password", type="password", key="auth_password")
        if mode == "Login":
            if st.button("Login", type="primary", use_container_width=True):
                try:
                    result = client.auth.sign_in_with_password({"email": email.strip(), "password": password})
                    st.session_state.sb_access_token = result.session.access_token
                    st.session_state.sb_refresh_token = result.session.refresh_token
                    st.session_state.sb_user = result.user.id
                    st.rerun()
                except Exception as exc:
                    st.error(f"Login failed: {exc}")
        else:
            if st.button("Create account", type="primary", use_container_width=True):
                try:
                    result = client.auth.sign_up({"email": email.strip(), "password": password})
                    if result.session:
                        st.session_state.sb_access_token = result.session.access_token
                        st.session_state.sb_refresh_token = result.session.refresh_token
                        st.session_state.sb_user = result.user.id
                        st.rerun()
                    else:
                        st.success("Account created. Check your email to confirm it, then return here and log in.")
                except Exception as exc:
                    st.error(f"Signup failed: {exc}")
        st.caption("Use a strong password. Never share your password or API keys.")
    st.stop()


def save_chat_record(client, prompt, response, agent_name):
    """Persist one agent response. RLS restricts rows to the signed-in user."""
    try:
        client.table("chat_history").insert({
            "user_id": st.session_state.get("sb_user"),
            "prompt": prompt,
            "response": response,
            "agent_name": agent_name
        }).execute()
    except Exception as exc:
        st.warning(f"Could not save chat history: {exc}")


def load_chat_records(client, limit=100):
    try:
        return (client.table("chat_history").select(
            "id,prompt,response,agent_name,created_at"
        ).order("created_at", desc=True).limit(limit).execute().data) or []
    except Exception as exc:
        st.warning(f"Could not load saved chats: {exc}")
        return []

def load_conversations(client):
    try:
        return (client.table("conversations").select(
            "id,title,created_at,updated_at"
        ).eq("user_id", st.session_state.get("sb_user")).order(
            "updated_at", desc=True
        ).limit(100).execute().data) or []
    except Exception as exc:
        st.warning(f"Could not load conversations: {exc}")
        return []


def create_conversation(client, title="New chat"):
    try:
        result = client.table("conversations").insert({
            "user_id": st.session_state.get("sb_user"), "title": title[:100]
        }).execute()
        rows = result.data or []
        return rows[0] if rows else None
    except Exception as exc:
        st.error(f"Advanced Chat database setup is missing. Run supabase_upgrade.sql in Supabase SQL Editor. Details: {exc}")
        return None


def load_messages(client, conversation_id):
    try:
        return (client.table("chat_messages").select(
            "id,role,content,agent_name,created_at"
        ).eq("conversation_id", conversation_id).eq(
            "user_id", st.session_state.get("sb_user")
        ).order("created_at", desc=False).limit(300).execute().data) or []
    except Exception as exc:
        st.warning(f"Could not load messages: {exc}")
        return []


def save_message(client, conversation_id, role, content, agent_name=None):
    client.table("chat_messages").insert({
        "conversation_id": conversation_id,
        "user_id": st.session_state.get("sb_user"),
        "role": role, "content": content, "agent_name": agent_name
    }).execute()
    import datetime
    client.table("conversations").update({
        "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
    }).eq("id", conversation_id).eq(
        "user_id", st.session_state.get("sb_user")
    ).execute()


def extract_uploaded_text(uploaded_file):
    name = uploaded_file.name.lower()
    if name.endswith((".txt", ".md", ".json")):
        return uploaded_file.getvalue().decode("utf-8", errors="replace")[:60000]
    if name.endswith(".csv"):
        return "CSV preview:\n" + pd.read_csv(uploaded_file).head(100).to_string(index=False)
    if name.endswith(".xlsx"):
        return "Excel preview:\n" + pd.read_excel(uploaded_file).head(100).to_string(index=False)
    if name.endswith(".pdf"):
        from pypdf import PdfReader
        reader = PdfReader(uploaded_file)
        return "\n".join((page.extract_text() or "") for page in reader.pages)[:60000]
    if name.endswith(".docx"):
        from docx import Document
        doc = Document(uploaded_file)
        return "\n".join(par.text for par in doc.paragraphs)[:60000]
    raise ValueError("Supported formats: PDF, DOCX, TXT, MD, CSV, JSON and XLSX.")


def make_docx_bytes(markdown_text):
    from docx import Document
    doc = Document()
    for line in markdown_text.splitlines():
        clean = line.strip()
        if clean.startswith("# "):
            doc.add_heading(clean[2:], level=1)
        elif clean.startswith("## "):
            doc.add_heading(clean[3:], level=2)
        elif clean.startswith("- "):
            doc.add_paragraph(clean[2:], style="List Bullet")
        elif clean:
            doc.add_paragraph(clean)
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def make_pptx_bytes(markdown_text, title="AI Hub Presentation"):
    from pptx import Presentation
    from pptx.util import Inches, Pt
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    lines = [line.strip().lstrip("#").strip() for line in markdown_text.splitlines() if line.strip()]
    chunks = [lines[i:i + 6] for i in range(0, len(lines), 6)] or [["Generated by AI Hub"]]
    for index, chunk in enumerate(chunks):
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = chunk[0][:100] if index == 0 else f"{title} · {index + 1}"
        body = slide.placeholders[1].text_frame
        body.clear()
        for j, line in enumerate(chunk[1:] if index == 0 else chunk):
            paragraph = body.paragraphs[0] if j == 0 else body.add_paragraph()
            paragraph.text = line[:250]
            paragraph.font.size = Pt(20)
    buffer = io.BytesIO()
    prs.save(buffer)
    return buffer.getvalue()


def generate_gemini_text(prompt, system_instruction="You are a helpful AI assistant."):
    api_key = gemini_api_key()
    if not api_key:
        return None, "Gemini API key missing. Add GEMINI_API_KEY in Streamlit Secrets."
    try:
        from google import genai
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=gemini_model_name(),
            contents=f"{system_instruction}\n\n{prompt}"
        )
        answer = (response.text or "").strip()
        return (answer, None) if answer else (None, "Gemini returned an empty response.")
    except Exception as exc:
        return None, f"Gemini request failed: {type(exc).__name__}: {exc}"

st.set_page_config(page_title="AI Hub | Multi-Agent AI Platform", page_icon="✨", layout="wide")

CSS = """<style>
#MainMenu, footer, header[data-testid="stHeader"], [data-testid="stToolbar"] {visibility:hidden; height:0;}
.stApp {background: radial-gradient(1200px 600px at 80% -10%, #2a1d6b 0%, transparent 60%), radial-gradient(900px 500px at -10% 10%, #0b4f6c 0%, transparent 55%), #0b0e1f;}
.block-container {padding-top:1rem; max-width:1180px;}
html, body, [class*="css"] {font-family:'Inter','Segoe UI',Arial,sans-serif;}
section[data-testid="stSidebar"] {background:#0c1030; border-right:1px solid #232a5a;}
div[role="radiogroup"] {gap:4px;}
div[role="radiogroup"] label {padding:10px 14px; border-radius:10px; width:100%; cursor:pointer; border:1px solid transparent;}
div[role="radiogroup"] label > div:first-child {display:none;}
div[role="radiogroup"] label:hover {background:#1a2050;}
div[role="radiogroup"] label:has(input:checked) {background:linear-gradient(135deg,#6d4dff,#2f8cff); box-shadow:0 6px 20px rgba(109,77,255,.35);}
div[role="radiogroup"] label p {font-size:15px; font-weight:500;}
h1 a, h2 a, h3 a, h4 a, h5 a, [data-testid="stHeaderActionElements"] {display:none !important;}
.brand {display:flex; align-items:center; gap:10px; margin-bottom:6px;}
.logo {width:40px; height:40px; border-radius:11px; background:linear-gradient(135deg,#7c5cff,#22d3ee); display:grid; place-items:center; font-size:20px;}
.brand b {font-size:20px; color:#fff;} .brand small {display:block; color:#8f98d6; font-size:11px; letter-spacing:.8px;}
.live {background:#0f3d33; color:#34d399; border-radius:20px; padding:4px 12px; font-size:12px; font-weight:600; margin-left:10px;}
.hero {display:flex; align-items:center; justify-content:space-between; gap:20px; padding:44px; border-radius:22px; background:linear-gradient(120deg,rgba(109,77,255,.55),rgba(14,143,176,.45)), #141a38; border:1px solid #3a4290; margin-bottom:22px;}
.eyebrow {color:#c9bdff; font-size:12px; letter-spacing:2px; font-weight:700; margin-bottom:10px;}
.hero h1 {font-size:48px; line-height:1.08; margin:0 0 14px; color:#fff; font-weight:800;}
.hero p {font-size:17px; color:#dfe3ff; max-width:600px; margin:0 0 20px;}
.badge {display:inline-block; background:rgba(255,255,255,.12); border:1px solid rgba(255,255,255,.22); color:#fff; padding:6px 14px; border-radius:20px; font-size:13px; margin:0 8px 8px 0;}
.mascot {animation:float 3.2s ease-in-out infinite; filter:drop-shadow(0 12px 18px rgba(0,0,0,.45));}
@keyframes float {0%,100%{transform:translateY(0)} 50%{transform:translateY(-9px)}}
.stats {display:grid; grid-template-columns:repeat(4,1fr); gap:14px; margin-bottom:26px;}
.stat {background:#131841; border:1px solid #2a3170; border-radius:16px; padding:18px; text-align:center;}
.stat b {display:block; font-size:30px; color:#fff;} .stat span {color:#9aa3d9; font-size:13px;}
h2.sec {color:#fff; font-size:26px; margin:26px 0 4px; font-weight:700;} p.secsub {color:#9aa3d9; margin:0 0 16px;}
.grid {display:grid; grid-template-columns:repeat(auto-fit,minmax(240px,1fr)); gap:14px; margin-bottom:10px;}
.card {background:#131841; border:1px solid #2a3170; border-radius:16px; padding:20px; transition:.2s;}
.card:hover {transform:translateY(-3px); border-color:#6d4dff; box-shadow:0 10px 30px rgba(0,0,0,.35);}
.card h4 {color:#fff; margin:8px 0 6px; font-size:17px;} .card p {color:#a9b1e6; font-size:14px; margin:0;}
.ico {width:44px; height:44px; border-radius:12px; display:grid; place-items:center; font-size:22px;}
.chip {display:inline-block; background:#1d2459; border:1px solid #333c85; color:#dfe3ff; border-radius:16px; padding:4px 11px; font-size:12px; margin:3px 4px 0 0;}
a.chip {text-decoration:none; cursor:pointer;} a.chip:hover {background:#6d4dff; border-color:#6d4dff; color:#fff;}
.pill {display:inline-block; background:linear-gradient(135deg,#6d4dff,#2f8cff); color:#fff; border-radius:20px; padding:6px 14px; font-size:13px; font-weight:600;}
.arr {color:#7f89d6; margin:0 8px; font-size:18px;}
.node {display:inline-block; background:#1d2459; border:1px solid #6d4dff; color:#fff; border-radius:9px; padding:5px 11px; font-size:13px; margin:3px 0;}
.pagehead h1 {color:#fff; font-size:34px; margin:0; font-weight:800;} .pagehead p {color:#9aa3d9; margin:4px 0 18px;}
.say {display:flex; gap:14px; align-items:center; margin:14px 0 8px;}
.bubble {position:relative; background:#fff; color:#1b1f45; border-radius:16px; padding:11px 16px; font-size:14px; max-width:460px;}
.bubble:before {content:""; position:absolute; left:-9px; top:22px; border:9px solid transparent; border-right-color:#fff; border-left:0;}
.sw {display:inline-block; width:92px; height:78px; border-radius:14px; margin:4px 10px 4px 0; color:#fff; font-size:12px; font-weight:700; text-align:center; line-height:78px; text-shadow:0 1px 3px #0008;}
.ok {background:#0f3d33; border:1px solid #1f7a63; color:#7ff0c8; border-radius:12px; padding:12px 16px; margin-bottom:12px;}
.footer {margin-top:40px; border-top:1px solid #232a5a; padding-top:26px;}
.fgrid {display:grid; grid-template-columns:2fr 1fr 1fr 1fr; gap:24px;} .fgrid h5 {color:#fff; margin:0 0 10px;} .fgrid p {color:#8f98d6; font-size:13px; margin:5px 0;}
.copy {text-align:center; color:#6f78b8; font-size:12px; margin:24px 0 10px;}
.stButton>button {border-radius:11px; padding:.55rem 1.2rem; font-weight:600; border:1px solid #3a4290;}
.stButton>button[kind="primary"] {background:linear-gradient(135deg,#7c5cff,#2f8cff); border:0; color:#fff; box-shadow:0 8px 22px rgba(109,77,255,.4);}
.stTextInput input, .stSelectbox div[data-baseweb="select"] > div {border-radius:11px !important; background:#10153a !important; border:1px solid #333c85 !important;}
[data-testid="stMetric"] {background:#131841; border:1px solid #2a3170; border-radius:14px; padding:14px;}
.hero h1 .gt {background:linear-gradient(90deg,#fff,#c4b5fd,#67e8f9,#fff); background-size:200% auto; -webkit-background-clip:text; background-clip:text; color:transparent; animation:shine 5s linear infinite;}
@keyframes shine {to {background-position:200% center}}
.bdg {background:#131841; border:1px solid #2a3170; border-radius:16px; padding:16px; text-align:center; color:#fff;}
.bdg.on {border-color:#fbbf24; box-shadow:0 0 22px rgba(251,191,36,.35);} .bdg.off {opacity:.45; filter:grayscale(1);}
.bdg b {display:block; font-size:32px;} .bdg span {color:#a9b1e6; font-size:12px;}
.orb {position:fixed; border-radius:50%; filter:blur(80px); opacity:.22; pointer-events:none; z-index:0; animation:float 8s ease-in-out infinite;}
@media(max-width:800px){.stats{grid-template-columns:repeat(2,1fr)} .hero{flex-direction:column} .hero h1{font-size:32px} .fgrid{grid-template-columns:1fr}}
</style>"""

AGENTS = {  # icon, color, description
    "Image": ("🎨", "#ec4899", "Generates pictures, art and visuals from text."),
    "Video": ("🎬", "#f59e0b", "Turns scripts and images into storyboards and videos."),
    "Code": ("💻", "#22c55e", "Writes, fixes and explains programs."),
    "Writing": ("✍️", "#3b82f6", "Essays, emails, stories and copy."),
    "Research": ("🔎", "#06b6d4", "Finds and organizes information."),
    "Marketing": ("📈", "#f97316", "SEO, ads, sales and lead generation."),
    "Design": ("🧩", "#a855f7", "Logos, palettes, posters and UI design."),
}
SAY = {"Image": "I painted it for you! 🎨", "Video": "Lights, camera, action! 🎬",
       "Code": "Compiled in my head, zero bugs! 💻", "Writing": "Words are my superpower ✍️",
       "Research": "I found the key facts 🔎", "Marketing": "Let's grow your audience! 📈",
       "Design": "Pixel-perfect, nya~ 🧩", "Master": "I'll route your request! 👑"}
EXAMPLES = {"Image": "draw a picture of a sunset over mountains", "Video": "make a video about cats",
            "Code": "fix a bug in my python code", "Writing": "write an email to my teacher",
            "Research": "research the latest AI trends", "Marketing": "plan marketing and seo for my shop",
            "Design": "design a logo for my cafe"}

TOOL_URLS = {
    "Midjourney": "https://www.midjourney.com", "DALL-E 3": "https://openai.com/dall-e-3",
    "Leonardo AI": "https://leonardo.ai", "Adobe Firefly": "https://firefly.adobe.com",
    "Canva AI": "https://www.canva.com", "HeyGen": "https://www.heygen.com", "Pictory": "https://pictory.ai",
    "Invideo AI": "https://invideo.io", "Runway ML": "https://runwayml.com", "Synthesia": "https://www.synthesia.io",
    "GitHub Copilot": "https://github.com/features/copilot", "Cursor": "https://cursor.com",
    "Replit Agent": "https://replit.com", "Blackbox AI": "https://www.blackbox.ai", "Codeium": "https://codeium.com",
    "ChatGPT": "https://chatgpt.com", "Claude": "https://claude.ai", "Jasper": "https://www.jasper.ai",
    "Grammarly": "https://www.grammarly.com", "Copy.ai": "https://www.copy.ai",
    "Perplexity": "https://www.perplexity.ai", "You.com": "https://you.com",
    "Notion AI": "https://www.notion.com/product/ai", "Ahrefs": "https://ahrefs.com",
    "SEMrush": "https://www.semrush.com", "HubSpot AI": "https://www.hubspot.com/artificial-intelligence",
    "Apollo AI": "https://www.apollo.io", "Figma AI": "https://www.figma.com/ai/",
    "Looka": "https://looka.com", "Uizard": "https://uizard.io",
}


def tool_chip(t):
    """Clickable chip: opens the tool's official website in a new tab."""
    url = TOOL_URLS.get(t)
    if not url:
        return f'<span class="chip">{H.escape(t)}</span>'
    return f'<a class="chip" href="{url}" target="_blank" rel="noopener noreferrer">{H.escape(t)} ↗</a>'


# ------------------------------------------------------------------ anime mascots (original SVG art)
HAIR = {"Master": ("#e5e7eb", "#7c5cff"), "Image": ("#ec4899", "#7c3aed"), "Video": ("#f59e0b", "#b45309"),
        "Code": ("#22c55e", "#0e7490"), "Writing": ("#3b82f6", "#1d4ed8"), "Research": ("#06b6d4", "#0f766e"),
        "Marketing": ("#f97316", "#c2410c"), "Design": ("#a855f7", "#db2777")}


def accessory(name, hair):
    return {
        "Master": '<path d="M38 26 L44 8 L54 22 L60 6 L66 22 L76 8 L82 26Z" fill="#fbbf24"/>',
        "Image": '<ellipse cx="62" cy="22" rx="28" ry="9" fill="#ec4899"/><circle cx="62" cy="12" r="3.5" fill="#f9a8d4"/>',
        "Video": '<path d="M24 64 Q24 18 60 18 Q96 18 96 64" stroke="#f59e0b" stroke-width="5" fill="none"/>'
                 '<rect x="17" y="58" width="11" height="22" rx="5" fill="#f59e0b"/><rect x="92" y="58" width="11" height="22" rx="5" fill="#f59e0b"/>',
        "Code": '<circle cx="46" cy="69" r="13" fill="none" stroke="#16a34a" stroke-width="3"/><circle cx="74" cy="69" r="13" fill="none" stroke="#16a34a" stroke-width="3"/><path d="M59 69h2" stroke="#16a34a" stroke-width="3"/>',
        "Writing": '<path d="M84 30 L99 21 L99 43Z M84 30 L69 21 L69 43Z" fill="#3b82f6"/><circle cx="84" cy="31" r="4.5" fill="#93c5fd"/>',
        "Research": '<circle cx="97" cy="96" r="10" fill="#06b6d433" stroke="#06b6d4" stroke-width="4"/><path d="M104 103 L113 112" stroke="#06b6d4" stroke-width="4" stroke-linecap="round"/>',
        "Marketing": '<path d="M86 26 l3.5 8.5 9 .6 -7 5.8 2.3 8.8 -7.8-5 -7.8 5 2.3-8.8 -7-5.8 9-.6z" fill="#fb923c"/>',
        "Design": f'<path d="M24 44 L28 8 L52 28Z M96 44 L92 8 L68 28Z" fill="{hair}"/><path d="M31 32 L33 17 L44 27Z M89 32 L87 17 L76 27Z" fill="#fbcfe8"/>',
    }[name]


@lru_cache(maxsize=None)
def avatar(name, size=100):
    hair, eye = HAIR[name]
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 120 120">
<ellipse cx="60" cy="110" rx="30" ry="6" fill="#0006"/>
<path d="M20 74 Q14 18 60 14 Q106 18 100 74 Q100 50 60 46 Q20 50 20 74Z" fill="{hair}"/>
<rect x="38" y="92" width="44" height="18" rx="9" fill="{eye}"/>
<ellipse cx="60" cy="66" rx="34" ry="36" fill="#ffe3d3"/>
<path d="M24 62 Q26 22 60 20 Q94 22 96 62 Q88 40 62 36 Q36 40 24 62Z" fill="{hair}"/>
<path d="M60 20 Q52 38 40 42" stroke="#0002" stroke-width="2" fill="none"/>
<ellipse cx="46" cy="69" rx="8.5" ry="11" fill="#fff"/><ellipse cx="46" cy="71" rx="6.5" ry="9" fill="{eye}"/><circle cx="46" cy="72" r="3.4" fill="#111"/><circle cx="43.5" cy="66.5" r="2.8" fill="#fff"/>
<ellipse cx="74" cy="69" rx="8.5" ry="11" fill="#fff"/><ellipse cx="74" cy="71" rx="6.5" ry="9" fill="{eye}"/><circle cx="74" cy="72" r="3.4" fill="#111"/><circle cx="71.5" cy="66.5" r="2.8" fill="#fff"/>
<ellipse cx="36" cy="83" rx="6.5" ry="3.6" fill="#ff8fa3" opacity=".6"/><ellipse cx="84" cy="83" rx="6.5" ry="3.6" fill="#ff8fa3" opacity=".6"/>
<path d="M54 86 Q60 93 66 86" stroke="#b5524a" stroke-width="2.4" fill="none" stroke-linecap="round"/>
{accessory(name, hair)}</svg>'''
    b64 = base64.b64encode(svg.encode()).decode()
    return f'<img class="mascot" width="{size}" height="{size}" src="data:image/svg+xml;base64,{b64}"/>'


# ------------------------------------------------------------------ helpers
def ui(s):
    st.markdown(" ".join(s.split()), unsafe_allow_html=True)


def pagehead(title, sub):
    ui(f'<div class="pagehead"><h1>{title}</h1><p>{sub}</p></div>')


def nodes(items):
    if not items:
        return '<span style="color:#8f98d6">Empty</span>'
    return '<span class="arr">→</span>'.join(f'<span class="node">{H.escape(str(x))}</span>' for x in items) \
        + '<span class="arr">→</span><span style="color:#8f98d6">null</span>'


def goto(p):
    st.session_state.page = p


def try_agent(name):
    st.session_state.prompt_in = EXAMPLES[name]
    st.session_state.page = "🚀  Workspace"


def set_ex():
    v = st.session_state.ex_sel
    if v != "Custom prompt":
        st.session_state.prompt_in = v


def bump(name):                                   # usage counter stored in OUR HashMap
    u = st.session_state.usage
    u.put(name, (u.get(name) or 0) + 1)


def usage_counts():
    d = {a: 0 for a in AGENTS}
    for chain in st.session_state.usage.buckets:
        for k, v in chain:
            d[k] = v
    return d


def embed_html(html, height):
    """st.iframe on new Streamlit versions, components.html on older ones."""
    if hasattr(st, "iframe"):
        st.iframe(html, height=height)
    else:
        import streamlit.components.v1 as components
        components.html(html, height=height)


def img_url(p, w=640, h=400):
    return "https://image.pollinations.ai/prompt/" + urllib.parse.quote(p) + f"?width={w}&height={h}&nologo=true"


def palette(prompt):
    h = int(hashlib.md5(prompt.encode()).hexdigest()[:4], 16) / 65535
    out = []
    for i in range(5):
        r, g, b = colorsys.hls_to_rgb((h + i * 0.09) % 1, 0.58 if i % 2 else 0.42, 0.65)
        out.append("#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255)))
    return out


AGENT_INSTRUCTIONS = {
    "Image": "Act as an image art director. Produce a detailed image-generation prompt, composition, style, lighting, colors and negative prompt.",
    "Video": "Act as a video director. Produce a practical short-video concept with title, duration, scene-by-scene storyboard, camera movement, voiceover and editing notes.",
    "Code": "Act as a senior software engineer. Return complete, runnable code for the requested task, explain how to run it, and mention important assumptions. Prefer Python unless another language is requested.",
    "Writing": "Act as a professional writer. Create the complete requested writing artifact in the appropriate tone and format. Do not give only an outline unless asked.",
    "Research": "Act as a careful research analyst. Give a structured explanation, distinguish established facts from uncertainty, and never invent citations or sources.",
    "Marketing": "Act as a digital marketing strategist. Give a practical campaign with audience, positioning, channels, sample copy, schedule and measurable KPIs.",
    "Design": "Act as a professional brand and UX designer. Give a complete design direction including visual concept, color palette with hex codes, typography, layout and accessibility notes.",
}


def gemini_api_key():
    """Read credentials from Streamlit Secrets first, then local environment."""
    import os
    key = os.getenv("GEMINI_API_KEY", "").strip()
    try:
        key = st.secrets.get("GEMINI_API_KEY", key).strip()
    except Exception:
        pass
    return key


def gemini_model_name():
    import os
    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    try:
        model = st.secrets.get("GEMINI_MODEL", model).strip()
    except Exception:
        pass
    return model or "gemini-3.5-flash-lite"


def generate_agent_response(name, prompt):
    """Generate a genuine response from Gemini. Never silently fake an AI answer."""
    api_key = gemini_api_key()
    if not api_key:
        return None, "Gemini API key missing. Add GEMINI_API_KEY in Streamlit Cloud → Settings → Secrets."
    try:
        from google import genai
        client = genai.Client(api_key=api_key)
        instruction = AGENT_INSTRUCTIONS.get(name, "You are a helpful specialist AI assistant.")
        response = client.models.generate_content(
            model=gemini_model_name(),
            contents=f"{instruction}\n\nUser request:\n{prompt}\n\nGive a useful, complete answer."
        )
        answer = (response.text or "").strip()
        if not answer:
            return None, "Gemini returned an empty response. Please try again."
        return answer, None
    except Exception as exc:
        # Show a concise diagnostic without ever exposing the API key.
        return None, f"Gemini request failed: {type(exc).__name__}: {exc}"


def agent_output(name, prompt, k="x", saved_response=None):
    """Render Gemini-generated agent work. Image/video previews remain separate services."""
    answer, error = (saved_response, None) if saved_response else generate_agent_response(name, prompt)
    if error:
        st.error(error)
        return
    if not answer:
        st.warning("No AI response was returned.")
        return

    st.markdown(answer)
    if name == "Image":
        st.caption("Visual preview (external image-preview service); the art direction above was generated by Gemini.")
        st.image(img_url(prompt), caption="Image preview — internet required")
    elif name == "Video":
        st.caption("Storyboard preview images (external image-preview service); the storyboard above was generated by Gemini.")
        for col, i in zip(st.columns(3), range(1, 4)):
            col.image(img_url(f"{prompt}, scene {i} of 3, cinematic", 420, 300), caption=f"Scene {i}")
    elif name == "Code":
        code = answer
        match = re.search(r"```(?:[a-zA-Z0-9_+-]+)?\s*([\s\S]*?)```", answer)
        if match:
            code = match.group(1).strip()
            st.download_button("⬇ Download code", code, file_name="ai_hub_code.txt", key=f"dlc_{k}")
    elif name == "Writing":
        st.download_button("⬇ Download draft", answer, file_name="ai_hub_draft.md", key=f"dlw_{k}")
    elif name == "Design":
        cols = palette(prompt)
        ui("".join(f'<span class="sw" style="background:{c}">{c}</span>' for c in cols))
        st.caption("Extra palette preview (algorithmic). Gemini's design recommendations are shown above.")


THEMES = {"Neon Purple": ("#6d4dff", "#2f8cff", "#2a1d6b", "#0b4f6c"), "Ocean": ("#0ea5e9", "#22d3ee", "#0c4a6e", "#064e3b"),
          "Sunset": ("#f43f5e", "#f59e0b", "#7f1d1d", "#78350f"), "Matcha": ("#22c55e", "#a3e635", "#14532d", "#365314")}
POOL = ["draw a cyberpunk city at night", "make a video about a robot learning to dance",
        "write python code for a calculator website", "write a story about a dragon and a teacher",
        "research how hash tables work", "plan marketing and seo for a bakery", "design a logo for a gaming club"]
QUIZ = [
    ("Average time of a hash map lookup?", ["O(1)", "O(log n)", "O(n)", "O(n log n)"], 0, "Hashing jumps straight to the bucket."),
    ("Which BST traversal gives sorted output?", ["Preorder", "Inorder", "Postorder", "Level order"], 1, "Left, node, right gives ascending order."),
    ("BFS uses which data structure?", ["Stack", "Queue", "Heap", "Tree"], 1, "A queue explores level by level."),
    ("Binary search needs the array to be...", ["Sorted", "Unique", "Even sized", "Hashed"], 0, "Each step discards half using the order."),
    ("Our project handles hash collisions with...", ["Open addressing", "Chaining", "Rehash only", "Deletion"], 1, "Each bucket holds a chain of keys."),
    ("In a circular linked list the last node points to...", ["null", "itself only", "the head", "the middle"], 2, "That is what makes the list circular."),
    ("Worst-case BST search time?", ["O(1)", "O(log n)", "O(n)", "O(n^2)"], 2, "A skewed tree behaves like a linked list."),
    ("Time to reverse a singly linked list?", ["O(1)", "O(log n)", "O(n)", "O(n^2)"], 2, "Every node is visited once."),
]
SPEAK_HTML = """<button id="b" style="background:linear-gradient(135deg,#7c5cff,#2f8cff);color:#fff;border:0;border-radius:11px;padding:10px 18px;font:600 14px Arial;cursor:pointer">🔊 Listen to summary</button>
<script>document.getElementById('b').onclick=()=>{const u=new SpeechSynthesisUtterance(__TEXT__);u.rate=1;speechSynthesis.cancel();speechSynthesis.speak(u)};</script>"""


def theme_css(name):
    a, b, c1, c2 = THEMES.get(name, THEMES["Neon Purple"])
    return (f"<style>.stApp{{background: radial-gradient(1200px 600px at 80% -10%, {c1} 0%, transparent 60%), "
            f"radial-gradient(900px 500px at -10% 10%, {c2} 0%, transparent 55%), #0b0e1f;}} "
            f"div[role=radiogroup] label:has(input:checked){{background:linear-gradient(135deg,{a},{b});}} "
            f".stButton>button[kind=primary], .pill, .logo{{background:linear-gradient(135deg,{a},{b}) !important;}} "
            f".hero{{background:linear-gradient(120deg,{a}99,{b}66), #141a38;}} .node{{border-color:{a};}} "
            f"a.chip:hover{{background:{a};border-color:{a};}}</style>")


def surprise():
    st.session_state.prompt_in = random.choice(POOL)


def xp_info():
    xp = sum(usage_counts().values()) * 10 + len(m.history.to_list()) * 5 + st.session_state.bonus_xp
    return xp, xp // 50 + 1, xp % 50


def badges(c):
    p = len(m.history.to_list())
    return [("🚀", "First Prompt", "Send your first prompt", p >= 1), ("🎬", "Director", "Run the Video agent", c["Video"] >= 1),
            ("🧠", "Polymath", "Use all 7 agents", all(v >= 1 for v in c.values())), ("🔥", "Power User", "Send 5 prompts", p >= 5),
            ("🧊", "Explorer", "Visit the 3D Lab", st.session_state.explored),
            ("🎯", "Quiz Master", "Score 6+ in the quiz", st.session_state.quiz_best >= 6)]


def stream(text):
    for w in text.split(" "):
        yield w + " "
        time.sleep(0.03)


# ------------------------------------------------------------------ 3D scenes (three.js inside an iframe)
THREE_HTML = """<div id="c" style="width:100%;height:520px;border-radius:16px;overflow:hidden;position:relative;
background:radial-gradient(circle at 50% 40%,#1d1650,#0b0e1f)"></div>
<div style="color:#9aa3d9;font:13px Arial;margin-top:8px">Drag to rotate · scroll to zoom · double-click to auto-rotate</div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<script>
const D = __DATA__, el = document.getElementById('c'), W = el.clientWidth || 900, HH = 520;
const renderer = new THREE.WebGLRenderer({antialias:true, alpha:true}); renderer.setSize(W, HH); el.appendChild(renderer.domElement);
const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(55, W/HH, .1, 200); cam.position.z = D.cam;
scene.add(new THREE.AmbientLight(0xffffff, .65)); const pl = new THREE.PointLight(0xffffff, 1.3); pl.position.set(10, 10, 15); scene.add(pl);
const g = new THREE.Group(); scene.add(g); const meshes = [];
function label(t){const c=document.createElement('canvas');c.width=256;c.height=64;const x=c.getContext('2d');x.font='bold 30px Arial';x.fillStyle='#fff';x.textAlign='center';x.fillText(t,128,42);
 const s=new THREE.Sprite(new THREE.SpriteMaterial({map:new THREE.CanvasTexture(c),transparent:true}));s.scale.set(2.4,.6,1);return s;}
D.nodes.forEach(n=>{const m=new THREE.Mesh(new THREE.SphereGeometry(n.r,32,32),new THREE.MeshStandardMaterial({color:n.c,emissive:n.c,emissiveIntensity:n.a?.9:.25,roughness:.35,metalness:.3}));
 m.position.set(n.p[0],n.p[1],n.p[2]);m.userData=n;g.add(m);meshes.push(m);const s=label(n.t);s.position.set(n.p[0],n.p[1]+n.r+.5,n.p[2]);g.add(s);});
D.edges.forEach(e=>{const a=D.nodes[e[0]].p,b=D.nodes[e[1]].p;const geo=new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(a[0],a[1],a[2]),new THREE.Vector3(b[0],b[1],b[2])]);
 g.add(new THREE.Line(geo,new THREE.LineBasicMaterial({color:0x7f89d6})));});
const sp=[];for(let i=0;i<500;i++)sp.push((Math.random()-.5)*90,(Math.random()-.5)*90,(Math.random()-.5)*90);
const sg=new THREE.BufferGeometry();sg.setAttribute('position',new THREE.Float32BufferAttribute(sp,3));scene.add(new THREE.Points(sg,new THREE.PointsMaterial({color:0x9aa3ff,size:.15})));
let drag=false,px=0,py=0,auto=true;
el.onmousedown=e=>{drag=true;auto=false;px=e.clientX;py=e.clientY};
window.onmouseup=()=>{drag=false};
window.onmousemove=e=>{if(drag){g.rotation.y+=(e.clientX-px)*.008;g.rotation.x+=(e.clientY-py)*.008;px=e.clientX;py=e.clientY}};
el.onwheel=e=>{e.preventDefault();cam.position.z=Math.max(4,Math.min(45,cam.position.z+e.deltaY*.012))};
el.ondblclick=()=>{auto=true};
function loop(t){requestAnimationFrame(loop);if(auto)g.rotation.y+=.004;
 meshes.forEach(m=>{if(m.userData.a){const s=1+.14*Math.sin(t*.004);m.scale.set(s,s,s)}});renderer.render(scene,cam);}
loop(0);
</script>"""


def scene_data(m, mode, active):
    if mode == "Agent Universe":
        names = list(m.graph.adj)
        others = [n for n in names if n != "Master"]
        pos = {"Master": (0, 0, 0)}
        for i, n in enumerate(others):
            k = (i + 0.5) / len(others)
            phi, th = math.acos(1 - 2 * k), math.pi * (1 + 5 ** 0.5) * (i + 0.5)
            pos[n] = (4.2 * math.sin(phi) * math.cos(th), 4.2 * math.cos(phi), 4.2 * math.sin(phi) * math.sin(th))
        idx = {n: i for i, n in enumerate(names)}
        nd = [{"t": n, "p": pos[n], "c": "#fbbf24" if n == "Master" else AGENTS[n][1],
               "a": n in active, "r": 0.95 if n == "Master" else 0.6} for n in names]
        ed = [[idx[u], idx[v]] for u, vs in m.graph.adj.items() for v in vs]
        return {"nodes": nd, "edges": ed, "cam": 11}
    if mode == "Hash Table 3D":
        nd, ed = [], []
        bks = m.keywords.buckets
        for i, chain in enumerate(bks):
            ang = 2 * math.pi * i / len(bks)
            x, z = 5.5 * math.cos(ang), 5.5 * math.sin(ang)
            nd.append({"t": f"[{i}]", "p": (x, -2.2, z), "c": "#94a3b8", "a": False, "r": 0.42})
            prev = len(nd) - 1
            for j, (key, agent) in enumerate(chain):
                nd.append({"t": key, "p": (x, -0.9 + j * 1.0, z), "c": AGENTS[agent][1], "a": False, "r": 0.3})
                ed.append([prev, len(nd) - 1])
                prev = len(nd) - 1
        return {"nodes": nd, "edges": ed, "cam": 15}
    pts, edges_k, counter = {}, [], [0]

    def walk(n, d, parent):
        if not n:
            return
        walk(n.left, d + 1, n.key)
        pts[n.key] = (counter[0], d, n.agent)
        counter[0] += 1
        if parent:
            edges_k.append((parent, n.key))
        walk(n.right, d + 1, n.key)
    walk(m.bst.root, 0, None)
    keys = list(pts)
    idx = {k: i for i, k in enumerate(keys)}
    N = counter[0]
    nd = [{"t": k, "p": ((pts[k][0] - N / 2) * 0.62, 4 - pts[k][1] * 1.25, 0),
           "c": AGENTS[pts[k][2]][1], "a": False, "r": 0.28} for k in keys]
    return {"nodes": nd, "edges": [[idx[a], idx[b]] for a, b in edges_k], "cam": 17}


# ------------------------------------------------------------------ state
ui(CSS)
ui(theme_css(st.session_state.get("theme", "Neon Purple")))
ui('<div class="orb" style="width:280px;height:280px;background:#7c5cff;top:8%;left:62%"></div>'
   '<div class="orb" style="width:240px;height:240px;background:#22d3ee;top:62%;left:8%"></div>')
if "m" not in st.session_state:
    st.session_state.m = MasterAgent()
    st.session_state.last = []
    st.session_state.usage = HashMap()
    st.session_state.page = "🏠  Home"
    st.session_state.prompt_in = ""
    st.session_state.bonus_xp = 0
    st.session_state.quiz_best = 0
    st.session_state.quiz_done = False
    st.session_state.explored = False
    st.session_state.chat = [{"role": "assistant", "agents": [], "prompt": "",
                              "text": "Hi! I'm the Master Agent 👑 Ask for an image, a video, code, writing, research, marketing or a design."}]
# Require an authenticated Supabase user before showing the app.
if "sb_user" not in st.session_state:
    render_auth_gate()
sb_client = get_supabase_client()
if sb_client is None:
    render_auth_gate()

m = st.session_state.m

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    ui('<div class="brand"><div class="logo">✨</div><div><b>AI Hub</b><small>MULTI-AGENT PLATFORM</small></div></div>')
    st.write("")
    page = st.radio("Navigation", ["🏠  Home", "🚀  Workspace", "💬  Chat", "📁  File Analyzer",
                                   "🎨  Content Studio", "🧊  3D Lab", "📊  Analytics", "🕘  History",
                                   "🧰  AI Tools", "🕸️  Agent Network", "🧪  DSA Lab", "👤  Profile"],
                    key="page", label_visibility="collapsed")
    st.write("")
    xp, lvl, into = xp_info()
    ui(f'<div class="card" style="text-align:center">{avatar("Master", 96)}<h4>Master Agent</h4>'
       f'<p>🟢 online · Level {lvl} · {xp} XP</p></div>')
    st.progress(into / 50)
    st.selectbox("🎨 Theme", list(THEMES), key="theme")
    if gemini_api_key():
        st.caption("🟢 Gemini API key configured")
    else:
        st.caption("🟡 Gemini setup needed — add API key in Secrets")
    st.toggle("🎉 Celebrations", value=True, key="celebrate")
    st.caption("Signed in: " + str(st.session_state.get("sb_user", ""))[:8] + "…")
    if st.button("Log out", key="logout_btn"):
        try:
            sb_client.auth.sign_out()
        except Exception:
            pass
        for key in ("sb_user", "sb_access_token", "sb_refresh_token"):
            st.session_state.pop(key, None)
        st.rerun()
# ------------------------------------------------------------------ top bar
NAV = [
    ("🏠 Home", "🏠  Home"),
    ("🚀 Workspace", "🚀  Workspace"),
    ("💬 Chat", "💬  Chat"),
    ("📁 File Analyzer", "📁  File Analyzer"),
    ("🎨 Content Studio", "🎨  Content Studio"),
    ("🧊 3D Lab", "🧊  3D Lab"),
    ("📊 Analytics", "📊  Analytics"),
    ("🕘 History", "🕘  History"),
    ("🧰 AI Tools", "🧰  AI Tools"),
    ("🕸️ Agent Network", "🕸️  Agent Network"),
    ("🧪 DSA Lab", "🧪  DSA Lab"),
    ("👤 Profile", "👤  Profile"),
]

ui('<div style="padding:12px 0"><b style="color:#fff;font-size:24px">✨ AI Hub</b> '
   '<span class="live">● Live</span></div>')

for start in range(0, len(NAV), 6):
    nav_row = NAV[start:start + 6]
    cols = st.columns(6)
    for col, (label, target) in zip(cols, nav_row):
        col.button(
            label,
            key="nav_" + str(start) + "_" + label,
            on_click=goto,
            args=(target,),
            use_container_width=True
        )

st.write("")

# ================================================================== HOME
if page.endswith("Home"):
    ui('<div class="hero"><div><div class="eyebrow">MULTI-AGENT AI PLATFORM</div>'
       '<h1>One prompt.<br>The right <span class="gt">AI agent.</span></h1>'
       '<p>AI Hub reads your request, routes it to the best specialist agent and orchestrates '
       'images, video, code, writing, research, marketing and design in one place.</p>'
       '<span class="badge">⚡ Instant routing</span><span class="badge">🤖 7 anime agents</span>'
       '<span class="badge">🧊 3D Lab</span><span class="badge">📊 Live analytics</span></div>'
       f'<div>{avatar("Master", 200)}</div></div>')
    st.button("Open Workspace  →", type="primary", on_click=goto, args=("🚀  Workspace",))
    ui(f'<div class="stats"><div class="stat"><b>{len(m.sorted_names)}</b><span>AI tools integrated</span></div>'
       f'<div class="stat"><b>{len(m.agents)}</b><span>Specialist agents</span></div>'
       '<div class="stat"><b>O(1)</b><span>Request routing</span></div>'
       '<div class="stat"><b>6</b><span>Core DSA modules</span></div></div>')
    ui('<h2 class="sec">Meet the agents</h2><p class="secsub">Each anime agent owns a set of best-in-class AI tools.</p><div class="grid">'
       + "".join(f'<div class="card" style="text-align:center">{avatar(n, 110)}<h4>{n} Agent</h4><p>{d}</p>'
                 + "".join(tool_chip(t) for t in m.agents[n].tools[:3]) + '</div>'
                 for n, (i, c, d) in AGENTS.items()) + '</div>')
    ui('<p class="secsub" style="margin-top:12px">Try an agent instantly:</p>')
    for col, (n, (i, _, _)) in zip(st.columns(7), AGENTS.items()):
        col.button(f"{i} {n}", key="try_" + n, on_click=try_agent, args=(n,))

# ================================================================== WORKSPACE
elif page.endswith("Workspace"):
    pagehead("Workspace", "Describe what you need. The Master Agent does the rest.")
    c1, c2 = st.columns([1, 3])
    c1.selectbox("Quick examples", ["Custom prompt", "draw a logo for my cafe", "make a video about cats",
                                    "write python code for a website", "research AI marketing trends"],
                 key="ex_sel", on_change=set_ex)
    prompt = c2.text_input("Your prompt", key="prompt_in",
                           placeholder="e.g. draw a logo and make a video about my brand")
    b1, b2, _ = st.columns([1, 1, 4])
    run = b1.button("Run agents  ▶", type="primary")
    b2.button("🎲 Surprise me", on_click=surprise)
    if run and prompt.strip():
        prompt = prompt.strip()
        m.history.insert_end(prompt)
        m.browser.visit(prompt)
        m.recent.add(prompt)
        matched = []
        for w in re.findall(r"[a-z0-9]+", prompt.lower()):
            a = m.keywords.get(w)
            if a and a not in matched:
                matched.append(a)
        default = not matched
        if default:
            matched = ["Writing"]
        with st.status("Master Agent is working...", expanded=True) as status:
            st.write("🔎 Hash map lookup of every word in your prompt")
            time.sleep(0.35)
            st.write("🧭 Matched agents: " + ", ".join(matched) + (" (default)" if default else ""))
            time.sleep(0.35)
            st.write("🕸️ Building the pipeline with BFS shortest path")
            time.sleep(0.35)
            status.update(label="Pipeline ready", state="complete", expanded=False)
        st.session_state.last = []
        for target in matched:
            pipe = m.graph.shortest_path("Writing", "Video") if target == "Video" else [target]
            st.session_state.last += pipe
            ui(f'<div class="card" style="margin-top:10px"><h4>{AGENTS[target][0]} {target} request</h4>'
               + '<span class="arr">→</span>'.join(f'<span class="pill">{p}</span>' for p in pipe) + '</div>')
            for name in pipe:
                tool = random.choice(m.agents[name].tools)
                bump(name)
                ui(f'<div class="say">{avatar(name, 84)}<div class="bubble"><b>{name} Agent</b> · {tool_chip(tool)}<br>{SAY[name]}</div></div>')
                answer, err = generate_agent_response(name, prompt)
                if err:
                    st.error(err)
                else:
                    agent_output(name, prompt, f"w{target}{name}", saved_response=answer)
                    save_chat_record(sb_client, prompt, answer, name)
        summary = f"Master Agent matched {', '.join(matched)}. The pipeline finished successfully."
        embed_html(SPEAK_HTML.replace("__TEXT__", json.dumps(summary)), 56)
        if st.session_state.get("celebrate", True):
            st.balloons()
        st.toast("All agents finished!", icon="✅")

# ================================================================== CHAT
elif page.endswith("Chat"):
    pagehead("Advanced AI Chat", "Create separate conversations, search chats, rename or delete them.")
    conversations = load_conversations(sb_client)
    top1, top2 = st.columns([1, 3])
    with top1:
        if st.button("＋ New chat", type="primary", use_container_width=True):
            created = create_conversation(sb_client)
            if created:
                st.session_state.active_conversation_id = created["id"]
                st.rerun()
    with top2:
        search_chat = st.text_input("🔎 Search your conversations", placeholder="Search chat titles...", key="chat_search")
    filtered = [c for c in conversations if search_chat.lower() in (c.get("title") or "").lower()]
    if not filtered:
        st.info("No conversations yet. Click New chat to begin.")
    else:
        labels = {f'{c.get("title","New chat")} · {str(c.get("updated_at",""))[:10]}': c["id"] for c in filtered}
        label_list = list(labels)
        active_id = st.session_state.get("active_conversation_id")
        active_label = next((label for label, cid in labels.items() if cid == active_id), label_list[0])
        chosen_label = st.selectbox("Your conversations", label_list, index=label_list.index(active_label))
        active_id = labels[chosen_label]
        st.session_state.active_conversation_id = active_id
        edit1, edit2, edit3 = st.columns([3, 1, 1])
        new_title = edit1.text_input("Rename conversation", value=chosen_label.split(" · ")[0], key=f"rename_{active_id}")
        if edit2.button("Save name", key=f"save_title_{active_id}"):
            sb_client.table("conversations").update({"title": new_title.strip()[:100]}).eq(
                "id", active_id).eq("user_id", st.session_state.sb_user).execute()
            st.rerun()
        if edit3.button("Delete chat", key=f"delete_chat_{active_id}"):
            sb_client.table("conversations").delete().eq(
                "id", active_id).eq("user_id", st.session_state.sb_user).execute()
            st.session_state.pop("active_conversation_id", None)
            st.rerun()
        messages = load_messages(sb_client, active_id)
        for msg in messages:
            with st.chat_message(msg.get("role", "assistant"), avatar="🧑" if msg.get("role") == "user" else "✨"):
                st.markdown(msg.get("content", ""))
                if msg.get("agent_name"):
                    st.caption(f'{msg["agent_name"]} Agent')
        prompt_text = st.chat_input("Ask AI Hub anything...")
        if prompt_text and prompt_text.strip():
            prompt_text = prompt_text.strip()
            if len(messages) == 0:
                sb_client.table("conversations").update({"title": prompt_text[:70]}).eq(
                    "id", active_id).eq("user_id", st.session_state.sb_user).execute()
            save_message(sb_client, active_id, "user", prompt_text)
            matched = []
            for word in re.findall(r"[a-z0-9]+", prompt_text.lower()):
                agent_name = m.keywords.get(word)
                if agent_name and agent_name not in matched:
                    matched.append(agent_name)
            agents = matched or ["Writing"]
            for agent_name in agents:
                answer, err = generate_agent_response(agent_name, prompt_text)
                if err:
                    st.error(f"{agent_name} Agent: {err}")
                else:
                    save_message(sb_client, active_id, "assistant", answer, agent_name)
                    save_chat_record(sb_client, prompt_text, answer, agent_name)
            st.rerun()

# ================================================================== SAVED HISTORY
# ================================================================== FILE ANALYZER
elif page.endswith("File Analyzer"):
    pagehead("AI File Analyzer", "Upload a document or data file and ask Gemini to explain, summarize or analyze it.")
    uploaded = st.file_uploader("Upload a file", type=["pdf", "docx", "txt", "md", "csv", "json", "xlsx"])
    if uploaded:
        st.success(f"Loaded: {uploaded.name} · {uploaded.size:,} bytes")
        task = st.selectbox("What should AI do?", [
            "Summarize this file", "Explain it in very easy words", "Find key points and important terms",
            "Create study notes", "Analyze the data and identify patterns", "Answer questions about this file"
        ])
        question = st.text_area("Extra instructions / question", placeholder="For example: explain chapter 2 with simple examples.")
        if st.button("Analyze file with Gemini", type="primary"):
            try:
                extracted = extract_uploaded_text(uploaded)
                with st.spinner("Gemini is reading your file..."):
                    answer, err = generate_gemini_text(
                        f"Task: {task}\nExtra instructions: {question or 'Use your best judgment.'}\n\nFILE CONTENT:\n{extracted}",
                        "You are an expert document and data analyst. Use only the supplied file content for file-specific facts. State clearly if information is missing."
                    )
                if err:
                    st.error(err)
                else:
                    st.markdown(answer)
                    st.download_button("⬇ Download analysis", answer, file_name="ai_hub_file_analysis.md")
                    save_chat_record(sb_client, f"File: {uploaded.name} | {task} | {question}", answer, "File Analyzer")
            except Exception as exc:
                st.error(f"Could not read this file: {type(exc).__name__}: {exc}")
    else:
        st.info("Supported: PDF, Word, TXT, Markdown, CSV, JSON and Excel.")

# ================================================================== CONTENT STUDIO
elif page.endswith("Content Studio"):
    pagehead("AI Content Studio", "Generate polished writing, study notes, plans and presentation outlines.")
    kind = st.selectbox("Choose content type", [
        "Professional document", "Study notes", "Presentation outline", "Email or message",
        "Creative writing", "Image generation prompt", "Video storyboard"
    ])
    topic = st.text_area("What should AI create?", placeholder="Describe your topic, audience, length and style...")
    tone = st.selectbox("Tone", ["Clear and professional", "Very easy / beginner-friendly", "Academic", "Creative"])
    if st.button("Create with Gemini", type="primary") and topic.strip():
        instruction = f"You are a professional content creator. Create: {kind}. Tone: {tone}. Make the result complete, well-structured and ready to use. If asked for an image prompt, create a detailed prompt, not a claim that an image file was generated."
        with st.spinner("Creating your content..."):
            answer, err = generate_gemini_text(topic.strip(), instruction)
        if err:
            st.error(err)
        else:
            st.session_state.studio_output = answer
            save_chat_record(sb_client, f"Content Studio: {kind} | {topic}", answer, "Content Studio")
    if st.session_state.get("studio_output"):
        st.markdown(st.session_state.studio_output)
        st.download_button("⬇ Download Markdown", st.session_state.studio_output,
                           file_name="ai_hub_content.md", mime="text/markdown")
        export1, export2 = st.columns(2)
        try:
            export1.download_button("⬇ Download Word", make_docx_bytes(st.session_state.studio_output),
                                    file_name="ai_hub_content.docx")
            export2.download_button("⬇ Download PowerPoint", make_pptx_bytes(st.session_state.studio_output),
                                    file_name="ai_hub_presentation.pptx")
        except Exception as exc:
            st.info(f"Office export is not ready: {exc}")
        if st.button("Clear generated content"):
            st.session_state.pop("studio_output", None)
            st.rerun()
    st.caption("Image generation currently creates detailed image prompts; it does not claim to render an image file.")

# ================================================================== 3D LAB
elif page.endswith("3D Lab"):
    pagehead("3D Lab", "Explore the data structures in 3D. Drag to rotate, scroll to zoom.")
    st.session_state.explored = True
    mode = st.selectbox("Scene", ["Agent Universe", "BST Tool Tree", "Hash Table 3D"])
    data = scene_data(m, mode, set(st.session_state.last))
    embed_html(THREE_HTML.replace("__DATA__", json.dumps(data)), 580)
    if mode == "Agent Universe":
        st.caption("Gold = Master Agent. Pulsing planets = agents used by your last prompt. Lines are graph edges.")
    elif mode == "BST Tool Tree":
        st.caption(f"Every sphere is an AI tool in the Binary Search Tree (height {m.bst.height()}). Colors show the owning agent.")
    else:
        st.caption("Each tower is a hash bucket. Stacked spheres are keywords chained in that bucket (collision handling).")

# ================================================================== ANALYTICS
elif page.endswith("Analytics"):
    pagehead("Analytics", "Live usage stats, stored in our own hash map.")
    counts = usage_counts()
    total = sum(counts.values())
    top = max(counts, key=counts.get) if total else "-"
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Prompts sent", len(m.history.to_list()))
    c2.metric("Agent runs", total)
    c3.metric("Top agent", top)
    c4.metric("AI tools", len(m.sorted_names))
    xp, lvl, into = xp_info()
    ui(f'<div class="card" style="margin:12px 0"><h4>🏆 Level {lvl} · {xp} XP</h4>'
       f'<p>{50 - into} XP to the next level. Earn XP by sending prompts, running agents and finishing the quiz.</p></div>')
    st.progress(into / 50)
    ui('<div class="grid" style="margin:12px 0">' + "".join(
        f'<div class="bdg {"on" if ok else "off"}"><b>{ic}</b>{nm}<br><span>{ds}</span></div>' for ic, nm, ds, ok in badges(counts)) + '</div>')
    df = pd.DataFrame({"Agent": list(counts), "Runs": list(counts.values())}).set_index("Agent")
    st.bar_chart(df)
    st.download_button("⬇ Download session report (JSON)",
                       json.dumps({"prompts": m.history.to_list(), "agent_runs": counts}, indent=2),
                       file_name="ai_hub_report.json", mime="application/json")
    if not total:
        st.info("No runs yet. Open the Workspace and run a prompt to see the chart fill up.")

# ================================================================== HISTORY
elif page.endswith("History"):
    pagehead("Saved Chat History", "Your recent Gemini agent responses saved to Supabase.")
    records = load_chat_records(sb_client)
    if not records:
        st.info("No saved conversations yet. Send a message in Chat or run an agent in Workspace.")
    else:
        for row in records:
            with st.expander(f"{row.get('agent_name') or 'Agent'} · {row.get('prompt','')[:90]}"):
                st.caption(str(row.get("created_at", "")))
                st.markdown("**Your prompt**")
                st.write(row.get("prompt", ""))
                st.markdown("**AI response**")
                st.markdown(row.get("response", ""))
    with st.expander("Local DSA prompt history"):
        ui(f'<div class="card"><h4>Prompt history · Singly linked list</h4>{nodes(m.history.to_list())}</div>')
        ui(f'<div class="card"><h4>Recent prompts · Circular linked list</h4>{nodes(m.recent.to_list())}</div>')
elif page.endswith("Profile"):
    pagehead("Your Profile", "Account details and saved activity.")
    records = load_chat_records(sb_client, limit=500)
    c1, c2, c3 = st.columns(3)
    c1.metric("Saved AI responses", len(records))
    c2.metric("Conversations", len(load_conversations(sb_client)))
    c3.metric("Agents used", len(set(r.get("agent_name") for r in records if r.get("agent_name"))))
    st.markdown("### Account")
    st.write("Signed-in user ID:", st.session_state.get("sb_user", ""))
    st.write("Authentication: Supabase email/password")
    st.markdown("### Recent activity")
    if records:
        st.dataframe(pd.DataFrame([{
            "Agent": r.get("agent_name"), "Prompt": r.get("prompt", "")[:100],
            "Saved at": r.get("created_at", "")
        } for r in records[:30]]), use_container_width=True, hide_index=True)
    else:
        st.info("Your saved activity will appear here after you use AI Hub.")

elif page.endswith("AI Tools"):
    pagehead("AI Tools", "A catalog of 30 tools, searchable with a BST and binary search.")
    c1, c2 = st.columns(2)
    agent = c1.selectbox("Filter by agent", ["All agents"] + list(m.agents))
    q = c2.text_input("Search a tool", placeholder="e.g. Claude")
    if q:
        path, cur, found = [], m.bst.root, None
        while cur:
            path.append(cur.key)
            if q.lower() == cur.key.lower():
                found = cur
                break
            cur = cur.left if q.lower() < cur.key.lower() else cur.right
        if found:
            ui(f'<div class="ok">✅ <b>{found.key}</b> belongs to the {found.agent} Agent · <a class="chip" href="{TOOL_URLS.get(found.key, '#')}" target="_blank">Open {found.key} ↗</a> · found in {len(path)} BST steps · '
               f'binary search index {binary_search_iter(m.sorted_names, q)} (iterative) / '
               f'{binary_search_rec(m.sorted_names, q, 0, len(m.sorted_names) - 1)} (recursive)</div>')
            ui(f'<div class="card" style="margin-bottom:14px"><h4>BST search path</h4>{nodes(path)}</div>')
        else:
            st.warning("Tool not found.")
    ag = list(m.agents) if agent == "All agents" else [agent]
    ui('<div class="grid">' + "".join(
        f'<div class="card">{avatar(a, 70)}<h4>{a} Agent</h4>'
        + "".join(tool_chip(t) for t in m.agents[a].tools) + '</div>' for a in ag) + '</div>')
    st.caption("Click a tool to open its website, or open an agent in the Workspace:")
    for col, a in zip(st.columns(len(ag)), ag):
        col.button(f"{AGENTS[a][0]} Open {a}", key="open_" + a, on_click=try_agent, args=(a,))
    t = st.selectbox("BST traversal", ["Inorder", "Preorder", "Postorder"])
    order = {"Inorder": m.bst.inorder, "Preorder": m.bst.preorder, "Postorder": m.bst.postorder}[t]()
    ui(f'<div class="card" style="margin-top:14px"><h4>{t} · tree height {m.bst.height()}</h4>'
       + "".join(f'<span class="chip">{x}</span>' for x in order) + '</div>')

# ================================================================== GRAPH
elif page.endswith("Agent Network"):
    pagehead("Agent Network", "How agents connect. BFS, DFS and shortest path run on this graph.")
    ns = list(m.graph.adj)
    c1, c2 = st.columns(2)
    with c1:
        algo = st.selectbox("Traversal", ["BFS", "DFS"])
        start = st.selectbox("Start node", ns)
        ui(f'<div class="card"><h4>{algo} from {start} · O(V+E)</h4>'
           f'{nodes(m.graph.bfs(start) if algo == "BFS" else m.graph.dfs(start))}</div>')
    with c2:
        s1 = st.selectbox("Path from", ns, index=ns.index("Research"))
        s2 = st.selectbox("Path to", ns, index=ns.index("Video"))
        path = m.graph.shortest_path(s1, s2)
        ui(f'<div class="card"><h4>Shortest path (BFS)</h4>{nodes(path) if path else "No path"}</div>')
    hl = set(path or st.session_state.last)
    dot = ('digraph G { bgcolor="transparent"; rankdir=LR; node [shape=circle style=filled fillcolor="#1d2459" '
           'fontcolor=white color="#6d4dff" fontname=Helvetica]; edge [color="#6f78c8"]; ')
    dot += "".join(f'"{n}" [fillcolor="#7c5cff"]; ' for n in ns if n in hl)
    dot += "".join(f'"{u}" -> "{v}"; ' for u, vs in m.graph.adj.items() for v in vs)
    st.graphviz_chart(dot + "}")

# ================================================================== DSA LAB
else:
    pagehead("DSA Lab", "The data structures behind every feature.")
    t1, t2, t3, t4 = st.tabs(["Hash Map", "Complexity", "Docs", "🎯 Quiz"])
    with t1:
        hm = m.keywords
        st.write(f"{hm.count} keywords, {hm.size} buckets, {hm.collisions} collisions handled by chaining.")
        k = st.text_input("Test a keyword", placeholder="e.g. video").strip().lower()
        if k:
            ui(f'<div class="ok">hash("{H.escape(k)}") = bucket <b>{hm._hash(k)}</b> → {hm.get(k) or "no agent"}</div>')
        ui('<div class="card">' + "".join(
            f'<div style="margin:6px 0"><b style="color:#22d3ee">[{i}]</b> &nbsp;'
            + ('<span class="arr">→</span>'.join(f'<span class="node">{x}</span>' for x, _ in c) if c else '<span style="color:#8f98d6">empty</span>')
            + '</div>' for i, c in enumerate(hm.buckets)) + '</div>')
    with t2:
        if st.button("Run benchmark · 1,000,000 items", type="primary"):
            n = 1_000_000
            arr = list(range(n))
            target = n - 1
            t0 = time.perf_counter()
            for x in arr:
                if x == target:
                    break
            lin = (time.perf_counter() - t0) * 1000
            t0 = time.perf_counter()
            lo, hi, steps = 0, n - 1, 0
            while lo <= hi:
                steps += 1
                mid = (lo + hi) // 2
                if arr[mid] == target:
                    break
                lo, hi = (mid + 1, hi) if arr[mid] < target else (lo, mid - 1)
            b = (time.perf_counter() - t0) * 1000
            c1, c2 = st.columns(2)
            c1.metric("Linear search · O(n)", f"{lin:.3f} ms")
            c2.metric("Binary search · O(log n)", f"{b:.5f} ms", f"{steps} steps")
        rows = [("HashMap put/get", "O(1)", "O(1)", "O(n)"), ("BST insert/search", "O(log n)", "O(log n)", "O(n)"),
                ("Binary search", "O(1)", "O(log n)", "O(log n)"), ("Linked list insert end / search", "O(1)", "O(n)", "O(n)"),
                ("Circular / Doubly list ops", "O(1)", "O(1)", "O(1)"), ("Graph BFS / DFS", "O(V+E)", "O(V+E)", "O(V+E)")]
        ui('<div class="card" style="margin-top:14px"><table style="width:100%;color:#dfe3ff;border-collapse:collapse">'
           '<tr style="color:#22d3ee;text-align:left"><th>Operation</th><th>Best</th><th>Average</th><th>Worst</th></tr>'
           + "".join('<tr style="border-top:1px solid #2a3170">' + "".join(f'<td style="padding:9px 4px">{c}</td>' for c in r) + '</tr>'
                     for r in rows) + '</table></div>')
    with t3:
        rows = [("Keyword routing", "Hash Map (chaining)", "O(1)"), ("Agent pipelines", "Graph + BFS", "O(V+E)"),
                ("3D BST tool tree", "Binary Search Tree", "O(log n)"), ("Tool lookup", "Binary Search", "O(log n)"),
                ("Prompt history", "Singly Linked List", "O(n)"), ("Last 5 prompts", "Circular Linked List", "O(1)"),
                ("Back / Forward", "Doubly Linked List", "O(1)"), ("Usage analytics", "Hash Map counters", "O(1)")]
        ui('<div class="card"><table style="width:100%;color:#dfe3ff;border-collapse:collapse">'
           '<tr style="color:#22d3ee;text-align:left"><th>Feature</th><th>Data structure</th><th>Complexity</th></tr>'
           + "".join('<tr style="border-top:1px solid #2a3170">' + "".join(f'<td style="padding:9px 4px">{c}</td>' for c in r) + '</tr>'
                     for r in rows) + '</table></div>')

    with t4:
        st.caption("8 questions. Finish the quiz to earn bonus XP and the Quiz Master badge (6+ correct).")
        with st.form("quiz"):
            ans = [st.radio(f"{i + 1}. {q}", opts, index=None, key=f"q{i}") for i, (q, opts, _, _) in enumerate(QUIZ)]
            done = st.form_submit_button("Submit answers", type="primary")
        if done:
            ok = [a is not None and opts.index(a) == k for a, (_, opts, k, _) in zip(ans, QUIZ)]
            score = sum(ok)
            st.session_state.quiz_best = max(st.session_state.quiz_best, score)
            if not st.session_state.quiz_done:
                st.session_state.bonus_xp += 20
                st.session_state.quiz_done = True
            ui(f'<div class="ok">🎯 Score: <b>{score}/{len(QUIZ)}</b></div>')
            for good, (q, opts, k, why) in zip(ok, QUIZ):
                st.write(("✅ " if good else "❌ ") + f"**{q}** Answer: {opts[k]}. {why}")
            if score == len(QUIZ):
                st.balloons()

# ------------------------------------------------------------------ footer
ui('<div class="footer"><div class="fgrid"><div><div class="brand"><div class="logo">✨</div><b>AI Hub</b></div>'
   '<p>A multi-agent AI platform that routes every request to the right specialist.</p></div>'
   '<div><h5>Platform</h5><p>Workspace</p><p>3D Lab</p><p>Analytics</p></div>'
   '<div><h5>Engine</h5><p>Hash Map routing</p><p>Graph pipelines</p><p>BST tool registry</p></div>'
   '<div><h5>Company</h5><p>About</p><p>Privacy</p><p>Terms</p></div></div>'
   '<div class="copy">© 2026 AI Hub · Data Structures &amp; Algorithms Final Project · All rights reserved</div></div>')
