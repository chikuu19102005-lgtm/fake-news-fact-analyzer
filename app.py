"""
app.py - FactCheck AI
Input types: Long Text | URL 
Sidebar: New Check + History
Run: streamlit run app.py
"""
import streamlit as st
import sys, os, time, json, hashlib
sys.path.insert(0, os.path.dirname(__file__))

from database          import create_tables, get_all_inputs, get_full_report
from llm               import check_ollama
from metrics           import reset as reset_metrics, snapshot as metrics_snapshot
from search            import check_searxng, SEARXNG_URL
from source_classifier import tier_badge_html, classify_evidence
from pdf_report        import generate_pdf_report
from input_handler     import fetch_url
from url_pipeline      import run_url_pipeline

st.set_page_config(
    page_title="FactCheck AI",
    page_icon="F",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&family=JetBrains+Mono:wght@400&display=swap');
html,body,[class*="css"]{font-family:'Inter',sans-serif!important}
.stApp,section[data-testid="stMainBlockContainer"],
div[data-testid="stMainBlockContainer"]>div,
div[data-testid="block-container"]{background:#f4f6fb!important}
#MainMenu,footer,header{visibility:hidden}
div[data-testid="stToolbar"]{display:none}
div[data-testid="collapsedControl"]{display:none!important}

/* â”€â”€ Sidebar â”€â”€ */
section[data-testid="stSidebar"]{background:#fff!important;border-right:1px solid #e5e7eb!important;padding:0!important}
section[data-testid="stSidebar"]>div{padding:0!important}
section[data-testid="stSidebar"] .stVerticalBlock{gap:0!important}
section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] div{color:#374151!important}
section[data-testid="stSidebar"] .stButton>button{
    background:#f9fafb!important;border:1px solid #e5e7eb!important;
    border-radius:9px!important;color:#374151!important;
    font-size:12px!important;font-weight:500!important;
    text-align:left!important;padding:8px 12px!important;
    width:100%!important;font-family:'Inter',sans-serif!important;
    transition:all 0.15s!important;height:auto!important;
    min-height:0!important;line-height:1.4!important;
    white-space:nowrap!important;overflow:hidden!important;text-overflow:ellipsis!important}
section[data-testid="stSidebar"] .stButton>button:hover{
    background:#ede9fe!important;border-color:#a78bfa!important;color:#5b21b6!important}
section[data-testid="stSidebar"] .stButton>button[kind="primary"]{
    background:#5b21b6!important;color:#fff!important;border:none!important;
    font-weight:700!important;font-size:13px!important;border-radius:10px!important;
    padding:10px 16px!important;text-align:center!important}
section[data-testid="stSidebar"] .stButton>button[kind="primary"]:hover{background:#4c1d95!important}

/* â”€â”€ Top nav â”€â”€ */
.topnav{background:#fff;border-bottom:1px solid #e5e7eb;padding:0 24px;height:52px;
        display:flex;align-items:center;justify-content:space-between;
        margin:-1rem -1rem 0 -1rem;position:sticky;top:0;z-index:200}
.nav-brand{font-size:14px;font-weight:700;color:#6b7280}
.nav-right{display:flex;align-items:center;gap:7px}
.sdot{width:7px;height:7px;border-radius:50%;display:inline-block}

/* â”€â”€ Page wrap â”€â”€ */
.page-wrap{max-width:820px;margin:0 auto;padding:32px 16px 80px}
.pg-h{font-size:26px;font-weight:900;color:#111827;letter-spacing:-0.5px;margin-bottom:4px;line-height:1.15}
.pg-h span{color:#6d28d9}
.pg-s{font-size:13px;color:#6b7280;margin-bottom:24px}

/* â”€â”€ Input tabs â”€â”€ */
.stTabs [data-baseweb="tab-list"]{background:#fff;border:1px solid #e5e7eb;
    border-radius:11px;padding:4px;gap:4px;margin-bottom:16px}
.stTabs [data-baseweb="tab"]{border-radius:8px;padding:8px 18px;
    font-size:13px;font-weight:600;color:#6b7280;background:transparent;border:none}
.stTabs [aria-selected="true"]{background:#5b21b6!important;color:#fff!important}
.stTabs [data-baseweb="tab-border"]{display:none}
.stTabs [data-baseweb="tab-highlight"]{display:none}

/* â”€â”€ Cards â”€â”€ */
.wcard{background:#fff;border:1px solid #e5e7eb;border-radius:14px;
       padding:22px 24px;margin-bottom:14px;box-shadow:0 1px 4px rgba(0,0,0,0.05)}
.flbl{font-size:10px;font-weight:800;color:#374151;text-transform:uppercase;
      letter-spacing:0.08em;margin-bottom:8px;display:block}

/* â”€â”€ Input type badges â”€â”€ */
.input-type-badge{display:inline-flex;align-items:center;gap:6px;padding:4px 12px;
    border-radius:999px;font-size:11px;font-weight:700;margin-bottom:14px}
.itb-text{background:#ede9fe;color:#5b21b6;border:1px solid #c4b5fd}
.itb-url{background:#dbeafe;color:#1e40af;border:1px solid #93c5fd}

/* â”€â”€ Buttons â”€â”€ */
.stButton>button[kind="primary"],.stFormSubmitButton>button{
    background:#5b21b6!important;color:#fff!important;border:none!important;
    border-radius:10px!important;font-size:14px!important;font-weight:800!important;
    padding:11px 26px!important;font-family:'Inter',sans-serif!important;
    transition:background 0.15s!important;width:100%!important}
.stButton>button[kind="primary"]:hover{background:#4c1d95!important}
.stButton>button[kind="secondary"]{
    background:#fff!important;color:#374151!important;
    border:1px solid #e5e7eb!important;border-radius:10px!important;
    font-size:13px!important;font-weight:700!important;
    font-family:'Inter',sans-serif!important;width:100%!important}
.stButton>button[kind="secondary"]:hover{
    background:#f9fafb!important;border-color:#a78bfa!important}

/* â”€â”€ Textarea / text input â”€â”€ */
.stTextArea>div>div>textarea{
    background:#f9fafb!important;border:1.5px solid #e5e7eb!important;
    border-radius:12px!important;color:#111827!important;
    font-family:'Inter',sans-serif!important;font-size:13px!important;
    resize:none!important;line-height:1.65!important;padding:14px!important}
.stTextArea>div>div>textarea:focus{
    border-color:#7c3aed!important;background:#fff!important;
    box-shadow:0 0 0 3px rgba(124,58,237,0.1)!important}
.stTextInput>div>div>input{
    background:#f9fafb!important;border:1.5px solid #e5e7eb!important;
    border-radius:12px!important;color:#111827!important;
    font-family:'Inter',sans-serif!important;font-size:13px!important;
    padding:10px 14px!important}
.stTextInput>div>div>input:focus{
    border-color:#7c3aed!important;background:#fff!important;
    box-shadow:0 0 0 3px rgba(124,58,237,0.1)!important}

/* â”€â”€ File uploader â”€â”€ */
.stFileUploader>div{
    background:#f9fafb!important;border:2px dashed #e5e7eb!important;
    border-radius:12px!important;padding:20px!important}
.stFileUploader>div:hover{border-color:#a78bfa!important;background:#faf5ff!important}

/* â”€â”€ Steps â”€â”€ */
.steps{display:flex;gap:6px;margin-bottom:12px}
.step{flex:1;padding:9px 4px;border-radius:10px;text-align:center;
      border:1px solid #e5e7eb;background:#f9fafb;transition:all 0.2s}
.step.active{background:#ede9fe;border-color:#a78bfa}
.step.done{background:#f0fdf4;border-color:#86efac}
.step.fail{background:#fff1f2;border-color:#fca5a5}
.step-ico{font-size:15px;display:block;margin-bottom:3px}
.step-lbl{font-size:9px;font-weight:800;text-transform:uppercase;
          letter-spacing:0.07em;color:#9ca3af}
.step.active .step-lbl{color:#5b21b6}
.step.done   .step-lbl{color:#15803d}
.step.fail   .step-lbl{color:#dc2626}

/* â”€â”€ Score grid â”€â”€ */
.sgrid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px;margin-bottom:16px}
.stile{background:#fff;border:1px solid #e5e7eb;border-radius:11px;text-align:center;
       padding:13px 6px;box-shadow:0 1px 3px rgba(0,0,0,0.04)}
.sn{font-size:22px;font-weight:900;line-height:1;letter-spacing:-0.5px}
.sl{font-size:9px;font-weight:800;color:#9ca3af;text-transform:uppercase;
    letter-spacing:0.08em;margin-top:4px}

/* â”€â”€ Summary â”€â”€ */
.sumbox{background:#ede9fe;border:1px solid #c4b5fd;border-radius:11px;
        padding:13px 15px;margin-bottom:14px}
.sumhead{font-size:10px;font-weight:900;color:#5b21b6;text-transform:uppercase;
         letter-spacing:0.1em;margin-bottom:4px}
.sumbody{font-size:13px;color:#3b0764;line-height:1.6}

/* â”€â”€ Verdict cards â”€â”€ */
.vcard{background:#fff;border:1px solid #e5e7eb;border-radius:12px;
       padding:13px 15px;margin-bottom:8px;
       box-shadow:0 1px 3px rgba(0,0,0,0.04);
       transition:border-color 0.15s,box-shadow 0.15s}
.vcard:hover{border-color:#a78bfa;box-shadow:0 3px 10px rgba(109,40,217,0.09)}
.vch{display:flex;justify-content:space-between;align-items:center;margin-bottom:6px}
.vcn{font-size:10px;font-weight:700;color:#9ca3af;font-family:'JetBrains Mono',monospace}
.vct{font-size:13px;font-weight:700;color:#111827;line-height:1.45;margin-bottom:5px}
.vcr{font-size:11.5px;color:#6b7280;border-left:3px solid #ddd6fe;
     padding-left:9px;border-radius:0;line-height:1.6;margin:5px 0}
.cbw{background:#f3f4f6;border-radius:999px;height:5px;overflow:hidden;margin:6px 0 3px}
.cbf{height:100%;border-radius:999px}
.cbl{font-size:10px;color:#9ca3af;font-weight:600}
.srcr{display:flex;gap:5px;flex-wrap:wrap;margin-top:7px;align-items:center}

/* â”€â”€ Badges â”€â”€ */
.badge{display:inline-block;padding:3px 10px;border-radius:999px;
       font-size:10px;font-weight:800;letter-spacing:0.05em;text-transform:uppercase}
.b-t{background:#dcfce7;color:#14532d;border:1px solid #86efac}
.b-f{background:#fee2e2;color:#7f1d1d;border:1px solid #fca5a5}
.b-p{background:#fef9c3;color:#713f12;border:1px solid #fde047}
.b-u{background:#f1f5f9;color:#475569;border:1px solid #cbd5e1}

hr{border-color:#e5e7eb!important;margin:14px 0!important}
details summary{background:#f9fafb!important;border:1px solid #e5e7eb!important;
    border-radius:9px!important;font-size:11px!important;font-weight:600!important;
    color:#6b7280!important;padding:7px 11px!important}
</style>
""", unsafe_allow_html=True)

create_tables()

for k, v in [
    ("page", "input"),
    ("report", None),
    ("input_type", "text"),
    ("metrics", {}),
    ("pdf_sig", None),
    ("pdf_bytes", None),
    ("original_input", ""),
    ("show_advanced_graphs", False),
]:
    if k not in st.session_state:
        st.session_state[k] = v

ollama_ok  = check_ollama()
searxng_ok = check_searxng()
history    = get_all_inputs()


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# SIDEBAR
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

with st.sidebar:
    st.markdown("""
    <div style="padding:20px 16px 12px;border-bottom:1px solid #e5e7eb">
      <div style="display:flex;align-items:center;gap:9px">
        <div style="width:34px;height:34px;border-radius:9px;background:#ede9fe;
                    display:flex;align-items:center;justify-content:center;font-size:13px;font-weight:800">FC</div>
        <div>
          <div style="font-size:15px;font-weight:900;color:#111827;letter-spacing:-0.3px">
            Fact<span style="color:#6d28d9">Check</span> AI</div>
          <div style="font-size:10px;color:#9ca3af;margin-top:1px">Llama 3.2 - SearXNG - Free</div>
        </div>
      </div>
    </div>
    """, unsafe_allow_html=True)

    # Status
    st.markdown(f"""
    <div style="padding:10px 16px 8px;border-bottom:1px solid #f3f4f6">
      <div style="display:flex;align-items:center;gap:6px;margin-bottom:4px">
        <div style="width:7px;height:7px;border-radius:50%;
                    background:{'#22c55e' if ollama_ok else '#ef4444'}"></div>
        <span style="font-size:11px;font-weight:500;
                     color:{'#15803d' if ollama_ok else '#dc2626'}">
          {'Llama 3.2 ready' if ollama_ok else 'Ollama offline - run: ollama serve'}</span>
      </div>
      <div style="display:flex;align-items:center;gap:6px;margin-bottom:4px">
        <div style="width:7px;height:7px;border-radius:50%;
                    background:{'#22c55e' if searxng_ok else '#f59e0b'}"></div>
        <span style="font-size:11px;font-weight:500;
                     color:{'#15803d' if searxng_ok else '#92400e'}">
          {'SearXNG active' if searxng_ok else 'DDG fallback'}</span>
      </div>

    </div>
    """, unsafe_allow_html=True)

    st.markdown("<div style='padding:12px 12px 6px'>", unsafe_allow_html=True)
    if st.button("New Check", type="primary", use_container_width=True):
        st.session_state["page"]   = "input"
        st.session_state["report"] = None
        st.session_state["metrics"] = {}
        st.session_state["pdf_sig"] = None
        st.session_state["pdf_bytes"] = None
        st.session_state["show_advanced_graphs"] = False
        st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

    # History list
    st.markdown("""
    <div style="padding:8px 16px 4px">
      <div style="font-size:10px;font-weight:800;color:#9ca3af;text-transform:uppercase;
                  letter-spacing:0.08em;margin-bottom:6px">History</div>
    </div>""", unsafe_allow_html=True)

    if history:
        for h in history[:25]:
            prev   = h["raw_content"][:42]+"..." if len(h["raw_content"])>42 else h["raw_content"]
            ico    = "[done]" if h["status"]=="done" else "[run]"
            rep    = st.session_state.get("report")
            is_cur = (st.session_state["page"]=="results" and rep
                      and rep.get("input_id")==h["id"])
            if is_cur:
                st.markdown(f"""
                <div style="margin:0 12px 3px;padding:8px 10px;background:#ede9fe;
                            border:1px solid #a78bfa;border-radius:9px;
                            font-size:12px;font-weight:600;color:#5b21b6">
                  {ico} {prev}</div>""", unsafe_allow_html=True)
            else:
                if st.button(f"{ico}  {prev}", key=f"sb_h{h['id']}", use_container_width=True):
                    if h["status"]=="done":
                        report = load_report_cached(int(h["id"]))
                        st.session_state["report"] = report
                        if report and report.get("input"):
                            st.session_state["input_type"] = report["input"].get("input_type", "text")
                            st.session_state["original_input"] = report["input"].get("raw_content", "")
                        st.session_state["page"]   = "results"
                        st.session_state["metrics"] = {}
                        st.session_state["pdf_sig"] = None
                        st.session_state["pdf_bytes"] = None
                        st.session_state["show_advanced_graphs"] = False
                        st.rerun()
    else:
        st.markdown("""
        <div style="padding:4px 16px">
          <div style="font-size:12px;color:#d1d5db;text-align:center;padding:20px 0">
            No analyses yet</div></div>""", unsafe_allow_html=True)

    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
    with st.expander("Settings"):
        nurl = st.text_input("SearXNG URL", value=SEARXNG_URL)
        if nurl and nurl != SEARXNG_URL:
            os.environ["SEARXNG_URL"] = nurl
            st.success("Updated!")



# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# HELPERS
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def badge(v):
    m={"true":("TRUE","b-t"),"false":("FALSE","b-f"),
       "partially_true":("PARTIAL","b-p"),"unverifiable":("?","b-u")}
    t,c=m.get(v,("?","b-u"))
    return f'<span class="badge {c}">{t}</span>'

def cbar(score,v):
    col={"true":"#22c55e","false":"#ef4444","partially_true":"#f59e0b",
         "unverifiable":"#94a3b8"}.get(v,"#94a3b8")
    return (f'<div class="cbw"><div class="cbf" style="width:{int(score*100)}%;'
            f'background:{col}"></div></div>'
            f'<span class="cbl">Confidence {int(score*100)}%</span>')

def pbar(prob):
    p = max(0.0, min(1.0, float(prob)))
    col = "#0ea5e9" if p >= 0.7 else ("#f59e0b" if p >= 0.4 else "#ef4444")
    return (f'<div class="cbw"><div class="cbf" style="width:{int(p*100)}%;'
            f'background:{col}"></div></div>'
            f'<span class="cbl">AI probability {int(p*100)}%</span>')

def scol(s):
    return "#16a34a" if s>=0.75 else ("#d97706" if s>=0.4 else "#dc2626")

def steps_html(states, msg=""):
    icons ={"extract":"EXT","search":"SRCH","verify":"VFY","report":"RPT"}
    labels={"extract":"Extract","search":"Search","verify":"Verify","report":"Report"}
    si    ={"wait":"","active":"...","done":"OK","fail":"X"}
    h='<div class="steps">'
    for k in ["extract","search","verify","report"]:
        s=states.get(k,"wait")
        cls="step "+("done" if s=="done" else "active" if s=="active" else "fail" if s=="fail" else "")
        ico=si[s] or icons[k]
        h+=(f'<div class="{cls}"><span class="step-ico">{ico}</span>'
            f'<span class="step-lbl">{labels[k]}</span></div>')
    h+="</div>"
    if msg:
        h+=f'<p style="font-size:11px;color:#6b7280;font-family:monospace;margin:0 0 10px">{msg}</p>'
    return h

def domain_short(url):
    try:
        from urllib.parse import urlparse
        return urlparse(url).netloc.replace("www.","")[:28]
    except Exception:
        return url[:28]


@st.cache_data(show_spinner=False, ttl=3600, max_entries=64)
def build_pdf_cached(report_json: str, original_input: str, input_type: str, content_about: str):
    report_obj = json.loads(report_json)
    return generate_pdf_report(report_obj, original_input, input_type, content_about)


@st.cache_data(show_spinner=False, ttl=300, max_entries=128)
def load_report_cached(input_id: int):
    return get_full_report(input_id)

# Top nav
dot_l = "#22c55e" if ollama_ok  else "#ef4444"
dot_s = "#22c55e" if searxng_ok else "#f59e0b"
st.markdown(f"""
<div class="topnav">
  <div class="nav-brand">FactCheck AI</div>
  <div class="nav-right">
    <span class="sdot" style="background:{dot_l}"></span>
    <span style="font-size:11px;color:#6b7280;font-weight:500">
      {'Llama 3.2' if ollama_ok else 'Offline'}</span>
    &nbsp;
    <span class="sdot" style="background:{dot_s}"></span>
    <span style="font-size:11px;color:#6b7280;font-weight:500">
      {'SearXNG' if searxng_ok else 'DDG'}</span>
  </div>
</div>
""", unsafe_allow_html=True)


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# PIPELINE RUNNER
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

def run_pipeline(text: str, input_label: str = "text"):
    from database import (
        insert_claims_with_results,
        insert_input,
        insert_report,
        upsert_analysis_history,
    )
    from pipeline  import (
        extract_claims,
        generate_content_about,
        generate_overall_reasoning,
        process_claims_parallel,
        compute_score,
        generate_summary,
    )

    sp = st.empty()
    live_ph = st.empty()
    live_lines = []

    def upd(states, msg):
        sp.markdown(steps_html(states, msg), unsafe_allow_html=True)

    def upd_live(line: str):
        if not line:
            return
        live_lines.append(line)
        shown = live_lines[-8:]
        live_ph.markdown(
            "<br>".join(
                f'<span style="font-size:11px;color:#4b5563;font-family:monospace">{ln}</span>'
                for ln in shown
            ),
            unsafe_allow_html=True,
        )

    try:
        reset_metrics()
        upd({"extract":"active","search":"wait","verify":"wait","report":"wait"},
            "Extracting claims with Llama 3.2...")
        input_id = insert_input("text", text)

        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as boot:
            about_fut = boot.submit(generate_content_about, text, input_label)
            claims = extract_claims(text)
            content_about = about_fut.result()

        st.session_state["content_about"] = content_about

        if not claims:
            st.warning("No verifiable claims found. Try different text.")
            st.session_state["page"] = "input"
            st.rerun()

        upd({"extract":"done","search":"active","verify":"active","report":"wait"},
            f"Found {len(claims)} claim(s); searching and verifying in parallel...")

        def on_progress(msg: str):
            txt = str(msg or "")
            upd({"extract":"done","search":"active","verify":"active","report":"wait"}, txt)
            if txt.startswith("claim "):
                upd_live(f"partial -> {txt}")

        all_results = process_claims_parallel(claims, progress_cb=on_progress)

        upd({"extract":"done","search":"done","verify":"done","report":"active"},
            "Saving results and building report...")

        # Fast path: one transaction for all claim/evidence/result rows
        insert_claims_with_results(input_id, all_results)

        score = compute_score(all_results)
        summary = generate_summary(all_results, score)
        overall_reasoning = generate_overall_reasoning(all_results, score)
        insert_report(input_id, score, summary)
        st.session_state["metrics"] = metrics_snapshot()

        upd({"extract":"done","search":"done","verify":"done","report":"done"},
            f"Done. Accuracy {score:.0%}")
        upd_live(f"overall -> {overall_reasoning}")
        sp.empty()

        # Avoid DB round-trip here for speed; we already have full report data.
        report_payload = {
            "input_id": input_id,
            "overall_score": score,
            "summary": summary,
            "overall_reasoning": overall_reasoning,
            "claims": all_results,
            "input": {"id": input_id, "input_type": input_label, "raw_content": text},
        }
        upsert_analysis_history(
            input_id=input_id,
            input_type=input_label,
            raw_content=text,
            output_payload=report_payload,
        )
        st.session_state["report"] = report_payload
        st.session_state["input_type"] = input_label
        st.session_state["page"] = "results"
        st.rerun()

    except ConnectionError:
        st.error("Cannot reach Ollama. Run `ollama serve` in a terminal.")
    except Exception as e:
        st.error(f"Error: {e}")

# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# INPUT PAGE
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

if st.session_state["page"] == "input":

    st.markdown('<div class="page-wrap">', unsafe_allow_html=True)
    st.markdown("""
    <div class="pg-h">Verify <span>Any Claim</span></div>
    <div class="pg-s">Choose an input type below - text or URL.</div>
    """, unsafe_allow_html=True)

    tab_text, tab_url = st.tabs([
        "Long Text",
        "URL",
    ])

    # â”€â”€ Tab 1: Text â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    with tab_text:
        st.markdown('<div class="wcard">', unsafe_allow_html=True)
        st.markdown('<span class="flbl">Paste your text (short or long)</span>',
                    unsafe_allow_html=True)
        prefill    = st.session_state.pop("prefill_text", "")
        text_input = st.text_area("Text input", height=200,
            label_visibility="collapsed", value=prefill,
            placeholder=(
                "Paste any text - news article, paragraph, statement, research abstract...\n\n"
                "Long texts are automatically split into chunks for full coverage."
            ), key="text_tab_input")
        st.markdown('</div>', unsafe_allow_html=True)

        st.markdown('<span class="flbl">Quick examples - click to analyze instantly</span>',
                    unsafe_allow_html=True)
        examples = [
            "India is the largest democracy in the world with over 1.4 billion people.",
            "The Great Wall of China is visible from space with the naked eye.",
            "Water boils at 100 degrees Celsius at sea level.",
            "The Eiffel Tower was completed in 1889 and stands 330 metres tall.",
        ]
        ec = st.columns(2)
        for i, ex in enumerate(examples):
            with ec[i%2]:
                if st.button(f"Use: {ex[:52]}..." if len(ex)>52 else f"Use: {ex}",
                             key=f"ex{i}", use_container_width=True):
                    if not ollama_ok:
                        st.error("Start Ollama: `ollama serve`")
                    else:
                        # Auto-analyze immediately - no need to click Analyze
                        st.session_state["page"]          = "loading"
                        st.session_state["pending_text"]  = ex
                        st.session_state["pending_label"] = "text"
                        st.session_state["original_input"] = ex
                        st.session_state["pdf_sig"] = None
                        st.session_state["pdf_bytes"] = None
                        st.session_state["show_advanced_graphs"] = False
                        st.rerun()

        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("Analyze Text", type="primary", key="btn_text"):
            if not text_input.strip():
                st.warning("Please enter some text.")
            elif not ollama_ok:
                st.error("Start Ollama: `ollama serve`")
            else:
                st.session_state["page"]          = "loading"
                st.session_state["pending_text"]  = text_input.strip()
                st.session_state["pending_label"] = "text"
                st.session_state["original_input"] = text_input.strip()
                st.session_state["pdf_sig"] = None
                st.session_state["pdf_bytes"] = None
                st.session_state["show_advanced_graphs"] = False
                st.rerun()

    # â”€â”€ Tab 2: URL â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    with tab_url:
        st.markdown('<div class="wcard">', unsafe_allow_html=True)
        st.markdown('<span class="flbl">Paste any article or webpage URL</span>',
                    unsafe_allow_html=True)
        url_input = st.text_input("URL input", label_visibility="collapsed",
            placeholder="https://www.bbc.com/news/...", key="url_tab_input")
        st.markdown("""
        <div style="font-size:11px;color:#9ca3af;margin-top:8px;line-height:1.6">
          Works with news articles, Wikipedia, research pages, blog posts.<br>
          <b style="color:#374151">How it works:</b>
          Fetch article -> Extract all claims -> Search each claim online ->
          Classify sources -> Verify -> Generate report.
        </div>
        """, unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("Fetch & Analyze URL", type="primary", key="btn_url"):
            if not url_input.strip():
                st.warning("Please enter a URL.")
            elif not ollama_ok:
                st.error("Start Ollama: `ollama serve`")
            elif not (url_input.startswith("http://") or url_input.startswith("https://")):
                st.error("Please enter a valid URL starting with http:// or https://")
            else:
                st.session_state["page"]          = "url_loading"
                st.session_state["pending_url"]   = url_input.strip()
                st.session_state["original_input"] = url_input.strip()
                st.session_state["pdf_sig"] = None
                st.session_state["pdf_bytes"] = None
                st.session_state["show_advanced_graphs"] = False
                st.rerun()



    st.markdown('</div>', unsafe_allow_html=True)


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# URL LOADING PAGE  â€” dedicated 5-step URL pipeline
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

elif st.session_state["page"] == "url_loading":

    st.markdown('<div class="page-wrap">', unsafe_allow_html=True)
    st.markdown("""
    <div class="pg-h">Analysing <span>URL Article</span></div>
    <div class="pg-s">
      <span class="input-type-badge itb-url">URL INPUT</span>
      &nbsp; Fetch -> Extract claims -> Search each claim -> Verify -> Report
    </div>
    """, unsafe_allow_html=True)

    url = st.session_state.get("pending_url","")

    # â”€â”€ Live progress display â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    # Step indicators
    step_names = ["fetch","extract","search","verify","report"]
    step_icons = {"fetch":"WEB","extract":"EXT","search":"SRCH","verify":"VFY","report":"RPT"}
    step_labels= {"fetch":"Fetch","extract":"Extract","search":"Search",
                  "verify":"Verify","report":"Report"}

    step_ph  = st.empty()   # step bar
    log_ph   = st.empty()   # live log messages
    count_ph = st.empty()   # claim count badge

    log_lines = []

    def render_steps(current_step, done_steps):
        h = '<div class="steps">'
        for s in step_names:
            if s in done_steps:
                cls = "step done"
                ico = "OK"
            elif s == current_step:
                cls = "step active"
                ico = "..."
            else:
                cls = "step"
                ico = step_icons[s]
            h += (f'<div class="{cls}"><span class="step-ico">{ico}</span>'
                  f'<span class="step-lbl">{step_labels[s]}</span></div>')
        h += "</div>"
        step_ph.markdown(h, unsafe_allow_html=True)

    def log(msg):
        log_lines.append(msg)
        # Show last 6 lines
        shown = log_lines[-6:]
        log_ph.markdown(
            "<br>".join(
                f'<span style="font-size:11px;color:#6b7280;font-family:monospace">{l}</span>'
                for l in shown
            ), unsafe_allow_html=True)

    # Use a dict so nested cb() can mutate state without nonlocal
    state = {"current": "fetch", "done": set()}

    render_steps(state["current"], state["done"])

    # Step callback
    def cb(event, msg):
        log(msg)
        if event == "fetch":
            render_steps("fetch", state["done"])
        elif event == "fetch_done":
            state["done"].add("fetch")
            state["current"] = "extract"
            render_steps(state["current"], state["done"])
        elif event == "extract":
            render_steps("extract", state["done"])
        elif event == "extract_done":
            state["done"].add("extract")
            state["current"] = "search"
            render_steps(state["current"], state["done"])
            # Show claim count
            n = [int(s) for s in msg.split() if s.isdigit()]
            if n:
                count_ph.markdown(
                    f'''<div style="display:inline-flex;align-items:center;gap:8px;
                        padding:8px 14px;background:#f0fdf4;border:1px solid #86efac;
                        border-radius:10px;margin:8px 0">
                      <span style="font-size:20px;font-weight:900;color:#15803d">{n[0]}</span>
                      <div>
                        <div style="font-size:12px;font-weight:700;color:#15803d">
                          Claims found in article</div>
                        <div style="font-size:10px;color:#6b7280">
                          Each claim will be searched and verified independently</div>
                      </div>
                    </div>''', unsafe_allow_html=True)
        elif event in ("search","search_done"):
            render_steps("search", state["done"])
        elif event in ("verify","verify_done"):
            state["done"].discard("search")
            state["done"].add("search")
            state["current"] = "verify"
            render_steps(state["current"], state["done"])
        elif event == "report":
            state["done"].add("verify")
            state["current"] = "report"
            render_steps(state["current"], state["done"])
        elif event == "report_done":
            state["done"].add("report")
            render_steps("", state["done"])

    try:
        reset_metrics()
        result = run_url_pipeline(url, cb=cb)

        # Save to DB
        from database import (
            insert_claims_with_results,
            insert_input,
            insert_report,
            upsert_analysis_history,
        )
        input_id = insert_input("url", url)
        insert_claims_with_results(input_id, result["claims"])

        insert_report(input_id, result["score"], result["summary"])
        st.session_state["metrics"] = metrics_snapshot()

        step_ph.empty(); log_ph.empty(); count_ph.empty()

        report_payload = {
            "input_id": input_id,
            "overall_score": result["score"],
            "summary": result["summary"],
            "overall_reasoning": result.get("overall_reasoning", ""),
            "claims": result["claims"],
            "input": {"id": input_id, "input_type": "url", "raw_content": url},
        }
        upsert_analysis_history(
            input_id=input_id,
            input_type="url",
            raw_content=url,
            output_payload=report_payload,
        )
        st.session_state["report"] = report_payload
        st.session_state["input_type"]    = "url"
        st.session_state["content_about"] = result.get("content_about","")
        st.session_state["page"]          = "results"
        st.rerun()

    except Exception as e:
        st.error(f"Error: {e}")
        if st.button("<- Back"):
            st.session_state["page"] = "input"
            st.rerun()

    st.markdown('</div>', unsafe_allow_html=True)


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# LOADING PAGE
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

elif st.session_state["page"] == "loading":

    st.markdown('<div class="page-wrap">', unsafe_allow_html=True)

    label = st.session_state.get("pending_label","text")
    icons = {"text":"TEXT","url":"URL"}
    st.markdown(f"""
    <div class="pg-h">Analysing <span>Your {label.title()}</span></div>
    <div class="pg-s">
      <span class="input-type-badge itb-{label}">{icons.get(label,'TEXT')} {label.upper()} INPUT</span>
      &nbsp; Extracting claims - Searching evidence - Verifying with Llama 3.2
    </div>
    """, unsafe_allow_html=True)

    run_pipeline(st.session_state.get("pending_text",""),
                 st.session_state.get("pending_label","text"))

    st.markdown('</div>', unsafe_allow_html=True)


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# RESULTS PAGE
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

elif st.session_state["page"] == "results":

    report = st.session_state.get("report")
    if not report:
        st.session_state["page"] = "input"
        st.rerun()

    score  = float(report.get("overall_score", 0.0))
    summ   = report.get("summary","")
    claims = report.get("claims",[])
    label  = st.session_state.get("input_type","text")
    bd     = {"true":0,"false":0,"partially_true":0,"unverifiable":0}
    for c in claims:
        bd[c.get("verdict","unverifiable")] += 1

    icons = {"text":"TEXT","url":"URL"}

    st.markdown('<div class="page-wrap">', unsafe_allow_html=True)

    hc, bc = st.columns([3,2])
    with hc:
        st.markdown(f"""
        <div class="pg-h">Verification <span>Results</span></div>
        <div class="pg-s">
          <span class="input-type-badge itb-{label}">{icons.get(label,'TEXT')} {label.upper()}</span>
          &nbsp; {len(claims)} claim(s) analysed
        </div>
        """, unsafe_allow_html=True)
    with bc:
        st.markdown("<div style='height:18px'></div>", unsafe_allow_html=True)
        dc, jc, nc = st.columns(3)
        with dc:
            # Lazy + cached PDF generation for faster results page rendering
            try:
                original_input  = st.session_state.get("original_input","")
                content_about_p = st.session_state.get("content_about","")
                report_json = json.dumps(report, sort_keys=True, ensure_ascii=False)
                report_sig = hashlib.md5(report_json.encode("utf-8")).hexdigest()
                pdf_sig = f"{report.get('input_id','')}:{report_sig}"

                if st.session_state.get("pdf_sig") != pdf_sig:
                    st.session_state["pdf_sig"] = pdf_sig
                    st.session_state["pdf_bytes"] = None

                if st.session_state.get("pdf_bytes"):
                    st.download_button("PDF Report",
                        data=st.session_state["pdf_bytes"],
                        file_name=f"factcheck_{report.get('input_id','')}.pdf",
                        mime="application/pdf",
                        use_container_width=True, type="primary")
                else:
                    if st.button("Prepare PDF", use_container_width=True, type="primary"):
                        with st.spinner("Generating PDF report..."):
                            st.session_state["pdf_bytes"] = build_pdf_cached(
                                report_json,
                                original_input,
                                st.session_state.get("input_type","text"),
                                content_about_p,
                            )
                        st.rerun()
            except Exception as pdf_err:
                st.warning(f"PDF unavailable: {pdf_err}")
        with jc:
            st.download_button("Download JSON",
                data=json.dumps(report, indent=2),
                file_name=f"factcheck_{report.get('input_id','')}.json",
                mime="application/json",
                use_container_width=True, type="secondary")
        with nc:
            if st.button("<- New Check", use_container_width=True, type="secondary"):
                st.session_state["page"]   = "input"
                st.session_state["report"] = None
                st.session_state["pdf_sig"] = None
                st.session_state["pdf_bytes"] = None
                st.session_state["show_advanced_graphs"] = False
                st.rerun()

    # Content about box
    content_about = st.session_state.get("content_about","")
    if content_about:
        st.markdown(f'''
        <div style="background:#fff;border:1px solid #e5e7eb;border-radius:11px;
                    padding:12px 16px;margin-bottom:16px;
                    box-shadow:0 1px 3px rgba(0,0,0,0.04)">
          <div style="font-size:10px;font-weight:800;color:#6b7280;text-transform:uppercase;
                      letter-spacing:0.08em;margin-bottom:5px">
            About this {"article" if st.session_state.get("input_type")=="url" else "text"}
          </div>
          <div style="font-size:13px;color:#374151;line-height:1.6">{content_about}</div>
        </div>''', unsafe_allow_html=True)

    # Show original input text
    original_input = st.session_state.get("original_input","")
    itype = st.session_state.get("input_type","text")
    if original_input:
        with st.expander(
            f"{'URL analyzed' if itype=='url' else 'Input text analyzed'} - click to view",
            expanded=False
        ):
            if itype == "url":
                st.markdown(
                    f'<a href="{original_input}" target="_blank" '
                    f'style="font-size:13px;color:#4f46e5;font-weight:600">'
                    f'{original_input}</a>',
                    unsafe_allow_html=True
                )
            else:
                st.markdown(
                    f'<div style="background:#f9fafb;border:1px solid #e5e7eb;'
                    f'border-radius:10px;padding:12px 14px;font-size:13px;'
                    f'color:#374151;line-height:1.6;white-space:pre-wrap">'
                    f'{original_input[:1000]}'
                    f'{"..." if len(original_input)>1000 else ""}'
                    f'</div>',
                    unsafe_allow_html=True
                )

    st.markdown("<br>", unsafe_allow_html=True)

    # â”€â”€ Gauge + verdict tiles â€” pure HTML, no st.columns nesting â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    import plotly.graph_objects as go

    score_pct = int(score * 100)
    if score_pct >= 75:
        gauge_color = "#16a34a"; gauge_label = "High Accuracy"
    elif score_pct >= 40:
        gauge_color = "#d97706"; gauge_label = "Moderate Accuracy"
    else:
        gauge_color = "#dc2626"; gauge_label = "Low Accuracy"

    # Build plotly gauge as embedded HTML
    gauge_fig = go.Figure(go.Indicator(
        mode="gauge+number+delta",
        value=score_pct,
        number={
            "suffix": "%",
            "font": {"size": 40, "color": gauge_color, "family": "Inter,sans-serif"},
        },
        delta={
            "reference": 75,
            "increasing": {"color": "#16a34a"},
            "decreasing": {"color": "#dc2626"},
            "font": {"size": 13},
        },
        title={
            "text": (f"Overall Accuracy<br>"
                     f"<span style='font-size:13px;color:{gauge_color}'>"
                     f"{gauge_label}</span>"),
            "font": {"size": 14, "color": "#374151", "family": "Inter,sans-serif"},
        },
        gauge={
            "axis": {
                "range": [0, 100],
                "tickwidth": 1,
                "tickcolor": "#e5e7eb",
                "ticksuffix": "%",
                "tickfont": {"size": 10, "color": "#9ca3af"},
                "nticks": 6,
            },
            "bar": {"color": gauge_color, "thickness": 0.28},
            "bgcolor": "white",
            "borderwidth": 0,
            "steps": [
                {"range": [0,  40], "color": "#fef2f2"},
                {"range": [40, 75], "color": "#fffbeb"},
                {"range": [75,100], "color": "#f0fdf4"},
            ],
            "threshold": {
                "line": {"color": "#374151", "width": 3},
                "thickness": 0.8,
                "value": score_pct,
            },
        },
    ))
    gauge_fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=240,
        margin=dict(t=70, b=0, l=20, r=20),
        font=dict(family="Inter,sans-serif"),
    )

    # Summary cards
    # Stable Streamlit metric cards (avoids raw HTML rendering issues)
    st.plotly_chart(gauge_fig, use_container_width=True,
                    config={"displayModeBar": False, "responsive": True})

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("True", bd["true"] )
    m2.metric("False", bd["false"])
    m3.metric("Partial", bd["partially_true"])
    m4.metric("Unknown", bd["unverifiable"])

    metrics = st.session_state.get("metrics", {}) or {}
    if metrics:
        d1, d2, d3, d4 = st.columns(4)
        d1.metric("LLM avg ms", int(metrics.get("llm_request_avg_ms", 0)))
        d2.metric("Search avg ms", int(metrics.get("search_round_avg_ms", 0)))
        d3.metric("Pipeline avg ms", int(metrics.get("pipeline_total_avg_ms", 0)))
        d4.metric("Timeouts", int(metrics.get("llm_timeouts", 0)))

    if summ:
        st.markdown(
            f'<div class="sumbox"><div class="sumhead">Summary</div>'
            f'<div class="sumbody">{summ}</div></div>',
            unsafe_allow_html=True)

    overall_reasoning = str(report.get("overall_reasoning", "")).strip()
    if overall_reasoning:
        st.markdown(
            f'<div class="sumbox" style="background:#ecfeff;border-color:#a5f3fc">'
            f'<div class="sumhead" style="color:#0e7490">AI Overall Reasoning</div>'
            f'<div class="sumbody" style="color:#155e75">{overall_reasoning}</div></div>',
            unsafe_allow_html=True,
        )

    if claims:
        avg_conf = sum(float(c.get("confidence", 0.0)) for c in claims) / len(claims)
        avg_ai = sum(float(c.get("ai_probability", (c.get("confidence_explanation") or {}).get("ai_probability", 0.0))) for c in claims) / len(claims)
        k1, k2 = st.columns(2)
        k1.metric("Avg Confidence", f"{int(avg_conf * 100)}%")
        k2.metric("Avg AI Probability", f"{int(avg_ai * 100)}%")
        st.toggle(
            "Show AI confidence graphs (slower)",
            key="show_advanced_graphs",
            help="Enable detailed confidence/evidence charts only when needed for faster report rendering.",
        )

    # Confidence explanation graphs
    if claims and st.session_state.get("show_advanced_graphs", False):
        import plotly.graph_objects as go

        labels = [f"#{i+1}" for i in range(len(claims))]
        confs = [round(float(c.get("confidence", 0.0)) * 100, 1) for c in claims]
        ai_probs = []
        verdicts = [c.get("verdict", "unverifiable") for c in claims]
        texts = [
            (c.get("claim_text", "")[:55] + "..." if len(c.get("claim_text", "")) > 55 else c.get("claim_text", ""))
            for c in claims
        ]

        source_weighted = []
        llm_weighted = []
        tier1_counts = []
        tier2_counts = []
        untrusted_counts = []
        memory_x, memory_y, memory_txt = [], [], []

        vcolor_map = {
            "true": "#16a34a",
            "false": "#dc2626",
            "partially_true": "#d97706",
            "unverifiable": "#94a3b8",
        }
        pt_colors = [vcolor_map.get(v, "#94a3b8") for v in verdicts]

        hover_final = []
        for i, cl in enumerate(claims):
            exp = cl.get("confidence_explanation") or {}
            conf_raw = float(cl.get("confidence", 0.0))

            src_w = float(exp.get("source_weighted", conf_raw * 0.70))
            llm_w = float(exp.get("llm_weighted", conf_raw * 0.30))
            source_weighted.append(round(src_w * 100, 1))
            llm_weighted.append(round(llm_w * 100, 1))
            ai_prob = float(cl.get("ai_probability", exp.get("ai_probability", conf_raw)))
            ai_probs.append(round(ai_prob * 100, 1))

            tier1_counts.append(int(exp.get("tier1_sources", 0)))
            tier2_counts.append(int(exp.get("tier2_sources", 0)))
            untrusted_counts.append(int(exp.get("untrusted_sources", 0)))

            mem_type = cl.get("memory_type") or exp.get("memory_type")
            mem_sim = float(cl.get("memory_similarity") or exp.get("memory_similarity") or 1.0)
            mem_note = "none"
            if mem_type:
                mem_note = f"{mem_type} ({int(mem_sim * 100)}%)"
                memory_x.append(labels[i])
                memory_y.append(confs[i])
                memory_txt.append(
                    f"<b>Claim {labels[i]}</b><br><i>{texts[i]}</i><br>Memory reuse: <b>{mem_note}</b>"
                )

            hover_final.append(
                f"<b>Claim {labels[i]}</b><br>"
                f"<i>{texts[i]}</i><br>"
                f"Verdict: <b>{verdicts[i].replace('_', ' ').upper()}</b><br>"
                f"Final confidence: <b>{confs[i]}%</b><br>"
                f"AI probability: <b>{ai_probs[i]}%</b><br>"
                f"Source weighted: <b>{source_weighted[i]}%</b><br>"
                f"LLM weighted: <b>{llm_weighted[i]}%</b><br>"
                f"Memory: <b>{mem_note}</b>"
            )

        fig = go.Figure()
        fig.add_trace(
            go.Bar(
                x=labels,
                y=source_weighted,
                name="Source weighted",
                marker_color="#5b21b6",
                opacity=0.78,
            )
        )
        fig.add_trace(
            go.Bar(
                x=labels,
                y=llm_weighted,
                name="LLM weighted",
                marker_color="#0891b2",
                opacity=0.78,
            )
        )
        fig.add_trace(
            go.Scatter(
                x=labels,
                y=confs,
                mode="lines+markers",
                name="Final confidence",
                line=dict(color="#111827", width=2.5),
                marker=dict(color=pt_colors, size=11, line=dict(color="white", width=2)),
                hovertemplate="%{customdata}<extra></extra>",
                customdata=hover_final,
            )
        )
        fig.add_trace(
            go.Scatter(
                x=labels,
                y=ai_probs,
                mode="lines+markers",
                name="AI probability",
                line=dict(color="#0284c7", width=2, dash="dot"),
                marker=dict(color="#0284c7", size=8, line=dict(color="white", width=1)),
            )
        )
        if memory_x:
            fig.add_trace(
                go.Scatter(
                    x=memory_x,
                    y=memory_y,
                    mode="markers",
                    name="Memory reused",
                    marker=dict(symbol="star", size=13, color="#0f766e", line=dict(color="white", width=1)),
                    hovertemplate="%{customdata}<extra></extra>",
                    customdata=memory_txt,
                )
            )

        fig.update_layout(
            barmode="stack",
            height=340,
            margin=dict(l=10, r=10, t=10, b=10),
            paper_bgcolor="white",
            plot_bgcolor="white",
            font=dict(family="Inter, sans-serif", size=12, color="#374151"),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
            xaxis=dict(showgrid=True, gridcolor="#f3f4f6", title=None, zeroline=False),
            yaxis=dict(range=[0, 105], showgrid=True, gridcolor="#f3f4f6", ticksuffix="%", title=None),
            hovermode="closest",
        )

        st.markdown(
            "<p style='font-size:10px;font-weight:800;color:#9ca3af;"
            "text-transform:uppercase;letter-spacing:0.08em;margin:4px 0 2px'>"
            "AI Confidence Explanation</p>"
            "<p style='font-size:11px;color:#6b7280;margin:0 0 8px'>"
            "Stacked source+LLM weighted confidence with final confidence, AI probability, and memory markers</p>",
            unsafe_allow_html=True,
        )
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False, "responsive": True})

        quality_fig = go.Figure()
        quality_fig.add_trace(go.Bar(x=labels, y=tier1_counts, name="Tier 1 sources", marker_color="#16a34a"))
        quality_fig.add_trace(go.Bar(x=labels, y=tier2_counts, name="Tier 2 sources", marker_color="#0ea5e9"))
        quality_fig.add_trace(go.Bar(x=labels, y=untrusted_counts, name="Untrusted sources", marker_color="#ef4444"))
        quality_fig.update_layout(
            barmode="group",
            height=260,
            margin=dict(l=10, r=10, t=6, b=6),
            paper_bgcolor="white",
            plot_bgcolor="white",
            font=dict(family="Inter, sans-serif", size=11, color="#374151"),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
            xaxis=dict(showgrid=True, gridcolor="#f3f4f6"),
            yaxis=dict(showgrid=True, gridcolor="#f3f4f6", title="Source count"),
        )
        st.markdown(
            "<p style='font-size:10px;font-weight:800;color:#9ca3af;"
            "text-transform:uppercase;letter-spacing:0.08em;margin:2px 0 6px'>"
            "Evidence Quality Graph</p>",
            unsafe_allow_html=True,
        )
        st.plotly_chart(quality_fig, use_container_width=True, config={"displayModeBar": False, "responsive": True})
    # Source legend
    st.markdown("""
    <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:14px">
      <span style="font-size:10px;font-weight:800;color:#9ca3af;
                   text-transform:uppercase;letter-spacing:0.07em">Source trust:</span>
      <span style="padding:2px 9px;border-radius:999px;font-size:9px;font-weight:700;
                   background:#dcfce7;color:#14532d;border:1px solid #86efac">
                   Authoritative - Gov/Edu/WHO/Reuters (85-95%)</span>
      <span style="padding:2px 9px;border-radius:999px;font-size:9px;font-weight:700;
                   background:#dbeafe;color:#1e40af;border:1px solid #93c5fd">
                   Reference - Wikipedia/Britannica (60-80%)</span>
      <span style="padding:2px 9px;border-radius:999px;font-size:9px;font-weight:700;
                   background:#fef9c3;color:#713f12;border:1px solid #fde047">
                   Local/Regional News (40-55%)</span>
      <span style="padding:2px 9px;border-radius:999px;font-size:9px;font-weight:700;
                   background:#fee2e2;color:#7f1d1d;border:1px solid #fca5a5">
                   Social/Blogs - unreliable</span>
    </div>""", unsafe_allow_html=True)

    st.divider()

    claim_num_by_id = {}
    classified_by_id = {}
    for i, cl in enumerate(claims, start=1):
        key = cl.get("claim_id", i)
        claim_num_by_id[key] = i
        classified_by_id[key] = classify_evidence(cl.get("evidence", []))

    view_options = {
        f"All ({len(claims)})": None,
        f"True ({bd['true']})": "true",
        f"False ({bd['false']})": "false",
        f"Partial ({bd['partially_true']})": "partially_true",
        f"Unknown ({bd['unverifiable']})": "unverifiable",
    }
    selected_view = st.radio(
        "Filter claims",
        options=list(view_options.keys()),
        horizontal=True,
        label_visibility="collapsed",
    )
    selected_filter = view_options[selected_view]

    def render_claims(filtered):
        if not filtered:
            st.markdown('<p style="font-size:13px;color:#9ca3af;padding:8px 0">No claims in this category.</p>',
                        unsafe_allow_html=True)
            return
        for cl in filtered:
            v          = cl.get("verdict","unverifiable")
            c          = float(cl.get("confidence",0.0))
            ai_p       = float(cl.get("ai_probability", (cl.get("confidence_explanation") or {}).get("ai_probability", 0.0)))
            claim_key  = cl.get("claim_id")
            num        = claim_num_by_id.get(claim_key, 1)
            classified = classified_by_id.get(claim_key, [])
            mem_type   = cl.get("memory_type")
            mem_sim    = cl.get("memory_similarity")

            src_html = ""
            if classified:
                src_html = '<div class="srcr">'
                for e in classified[:4]:
                    dom       = domain_short(e.get("url",""))
                    tier      = e.get("tier","unknown")
                    tier_lvl  = e.get("tier_level", 0)
                    rank      = e.get("rank_score")
                    rank_lbl  = e.get("rank_label", "")
                    src_html += (tier_badge_html(tier, tier_lvl) +
                                 f'&nbsp;<span style="font-size:10px;color:#6b7280;'
                                 f'font-family:monospace">{dom}</span>'
                                 f'&nbsp;<span style="font-size:9px;color:#0f766e;font-weight:700">'
                                 f'R{e.get("ai_rank","")} {rank_lbl} {rank if rank is not None else ""}</span>&nbsp;&nbsp;')
                src_html += "</div>"

            memory_html = ""
            if mem_type:
                sim_label = f"{int(float(mem_sim) * 100)}%" if mem_sim is not None else "cached"
                memory_html = (
                    f'<div style="display:inline-flex;align-items:center;gap:6px;'
                    f'padding:3px 9px;border-radius:999px;border:1px solid #99f6e4;'
                    f'background:#ecfeff;color:#0f766e;font-size:9px;font-weight:800;'
                    f'letter-spacing:0.04em;text-transform:uppercase;margin:2px 0 6px">'
                    f'Memory {mem_type} {sim_label}</div>'
                )

            # Build contradiction box if present
            contra_html = ""
            if v == "partially_true":
                reasoning = cl.get("reasoning","")
                # Check if reasoning mentions contradiction
                if any(w in reasoning.lower() for w in
                       ["contradict","conflict","disagree","opposing",
                        "mixed","inconsistent","dispute"]):
                    contra_html = f'''
                    <div style="background:#fffbeb;border-left:3px solid #f59e0b;
                                border-radius:0;padding:7px 10px;margin:6px 0;
                                font-size:11px;color:#92400e;line-height:1.5">
                      <span style="font-weight:700;text-transform:uppercase;
                                   font-size:9px;letter-spacing:0.06em">
                        Contradiction detected:</span><br>
                      {reasoning}
                    </div>'''

            st.markdown(f"""
            <div class="vcard">
              <div class="vch">
                <span class="vcn">CLAIM #{num}</span>
                {badge(v)}
              </div>
              <div class="vct">{cl.get('claim_text','')}</div>
              {memory_html}
              {"" if contra_html else f'<div class="vcr">{cl.get("reasoning","")}</div>'}
              {contra_html}
              {cbar(c,v)}
              {pbar(ai_p)}
              {src_html}
            </div>""", unsafe_allow_html=True)

            if classified:
                with st.expander(f"View {len(classified)} source(s)"):
                    for e in classified:
                        url   = e.get("url","#")
                        title = e.get("title") or url
                        snip  = e.get("snippet","")
                        tier  = e.get("tier","unknown")
                        src   = e.get("source","")
                        rank  = e.get("rank_score")
                        rank_label = e.get("rank_label", "")
                        src_conf = float(e.get("source_confidence", 0.0)) * 100
                        st.markdown(f"""
                        <div style="background:#f9fafb;border:1px solid #e5e7eb;
                                    border-radius:9px;padding:10px 12px;margin-bottom:6px">
                          <div style="display:flex;align-items:center;gap:7px;margin-bottom:4px">
                            {tier_badge_html(tier)}
                            <a href="{url}" target="_blank"
                               style="font-size:12px;font-weight:600;color:#4f46e5;
                                      text-decoration:none">{title[:85]}</a>
                            {"<span style='font-size:10px;color:#9ca3af'>["+src+"]</span>" if src else ""}
                            <span style='font-size:10px;color:#0f766e;font-weight:700'>
                              AI rank {e.get("ai_rank","")} - {rank_label} - {rank if rank is not None else ""}</span>
                          </div>
                          <div style="font-size:11.5px;color:#6b7280;line-height:1.5">{snip[:200]}</div>
                          <div style="font-size:10px;color:#0f766e;margin-top:4px">
                            Source confidence: {int(src_conf)}%
                          </div>
                          <div style="font-size:10px;color:#9ca3af;font-family:monospace;
                                      margin-top:4px;white-space:nowrap;overflow:hidden;
                                      text-overflow:ellipsis">{url[:80]}</div>
                        </div>""", unsafe_allow_html=True)

    render_claims([c for c in claims if selected_filter is None or c.get("verdict") == selected_filter])

    st.markdown('</div>', unsafe_allow_html=True)







