"""
app.py - FactCheck AI
Two pages: Input page + Results page
Light theme, bold headings, download report button
Run: streamlit run app.py
"""
import streamlit as st
import sys, os, time, json
sys.path.insert(0, os.path.dirname(__file__))

from database import create_tables, get_all_inputs, get_full_report
from llm      import check_ollama
from search   import check_searxng, SEARXNG_URL

st.set_page_config(
    page_title="FactCheck AI",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&family=JetBrains+Mono:wght@400&display=swap');

html, body, [class*="css"] { font-family:'Inter',sans-serif !important; }

/* ── Background ── */
.stApp,
section[data-testid="stMainBlockContainer"],
div[data-testid="stMainBlockContainer"] > div,
div[data-testid="block-container"] { background:#f4f6fb !important; }

/* ── Hide default streamlit chrome ── */
#MainMenu, footer, header { visibility:hidden; }
div[data-testid="stToolbar"] { display:none; }

/* ── Top nav bar ── */
.topnav {
    background:#ffffff;
    border-bottom:1px solid #e5e7eb;
    padding:0 32px;
    height:56px;
    display:flex;
    align-items:center;
    justify-content:space-between;
    position:sticky;
    top:0;
    z-index:100;
    margin:-1rem -1rem 0 -1rem;
}
.nav-logo { display:flex; align-items:center; gap:10px; }
.nav-icon {
    width:34px; height:34px; border-radius:9px;
    background:#ede9fe; display:flex; align-items:center;
    justify-content:center; font-size:17px;
}
.nav-brand { font-size:16px; font-weight:900; color:#111827; letter-spacing:-0.3px; }
.nav-brand span { color:#6d28d9; }
.nav-meta { font-size:11px; color:#9ca3af; }
.nav-status { display:flex; align-items:center; gap:6px; }
.status-dot { width:7px; height:7px; border-radius:50%; }

/* ── Page wrapper ── */
.page-wrap { max-width:860px; margin:0 auto; padding:36px 20px 60px; }

/* ── Bold page headings ── */
.page-heading {
    font-size:28px; font-weight:900; color:#111827;
    letter-spacing:-0.5px; margin-bottom:4px; line-height:1.15;
}
.page-heading span { color:#6d28d9; }
.page-sub { font-size:14px; color:#6b7280; margin-bottom:28px; font-weight:400; }

/* ── Input card ── */
.input-card {
    background:#ffffff;
    border:1px solid #e5e7eb;
    border-radius:14px;
    padding:24px;
    margin-bottom:16px;
    box-shadow:0 1px 4px rgba(0,0,0,0.05);
}
.field-label {
    font-size:11px; font-weight:800; color:#374151;
    text-transform:uppercase; letter-spacing:0.08em; margin-bottom:8px;
    display:block;
}

/* ── Example chips ── */
.chips-wrap { display:flex; gap:6px; flex-wrap:wrap; margin-top:8px; }
.chip {
    background:#f9fafb; border:1px solid #e5e7eb;
    border-radius:999px; padding:5px 12px;
    font-size:11px; color:#6b7280; cursor:pointer;
    transition:all 0.15s;
}
.chip:hover { background:#ede9fe; border-color:#a78bfa; color:#5b21b6; }

/* ── Analyze button ── */
.stButton > button[kind="primary"],
.stFormSubmitButton > button {
    background:#5b21b6 !important;
    color:#fff !important;
    border:none !important;
    border-radius:10px !important;
    font-size:14px !important;
    font-weight:800 !important;
    padding:12px 28px !important;
    font-family:'Inter',sans-serif !important;
    letter-spacing:0.01em !important;
    transition:background 0.15s !important;
    width:100% !important;
}
.stButton > button[kind="primary"]:hover,
.stFormSubmitButton > button:hover { background:#4c1d95 !important; }

.stButton > button[kind="secondary"] {
    background:#ffffff !important;
    color:#374151 !important;
    border:1px solid #e5e7eb !important;
    border-radius:10px !important;
    font-size:13px !important;
    font-weight:700 !important;
    font-family:'Inter',sans-serif !important;
}
.stButton > button[kind="secondary"]:hover { background:#f9fafb !important; border-color:#a78bfa !important; }

/* ── Text area ── */
.stTextArea > div > div > textarea {
    background:#f9fafb !important;
    border:1.5px solid #e5e7eb !important;
    border-radius:12px !important;
    color:#111827 !important;
    font-family:'Inter',sans-serif !important;
    font-size:13px !important;
    resize:none !important;
    line-height:1.65 !important;
    padding:14px !important;
}
.stTextArea > div > div > textarea:focus {
    border-color:#7c3aed !important;
    background:#fff !important;
    box-shadow:0 0 0 3px rgba(124,58,237,0.1) !important;
}

/* ── Step tracker ── */
.steps { display:flex; gap:6px; margin-bottom:14px; }
.step {
    flex:1; padding:10px 6px; border-radius:10px; text-align:center;
    border:1px solid #e5e7eb; background:#f9fafb; transition:all 0.2s;
}
.step.active { background:#ede9fe; border-color:#a78bfa; }
.step.done   { background:#f0fdf4; border-color:#86efac; }
.step.fail   { background:#fff1f2; border-color:#fca5a5; }
.step-ico { font-size:15px; display:block; margin-bottom:3px; }
.step-lbl {
    font-size:9px; font-weight:800; text-transform:uppercase;
    letter-spacing:0.07em; color:#9ca3af;
}
.step.active .step-lbl { color:#5b21b6; }
.step.done   .step-lbl { color:#15803d; }
.step.fail   .step-lbl { color:#dc2626; }
.step-status { font-size:10px; color:#6b7280; margin-top:2px; font-weight:400; }

/* ── Score tiles ── */
.score-grid {
    display:grid; grid-template-columns:repeat(5,minmax(0,1fr));
    gap:8px; margin-bottom:18px;
}
.sc-tile {
    background:#ffffff; border:1px solid #e5e7eb;
    border-radius:11px; text-align:center; padding:14px 6px;
    box-shadow:0 1px 3px rgba(0,0,0,0.04);
}
.sc-n { font-size:24px; font-weight:900; line-height:1; letter-spacing:-0.5px; }
.sc-l {
    font-size:9px; font-weight:800; color:#9ca3af;
    text-transform:uppercase; letter-spacing:0.08em; margin-top:4px;
}

/* ── Summary ── */
.sumbox {
    background:#ede9fe; border:1px solid #c4b5fd;
    border-radius:11px; padding:14px 16px; margin-bottom:16px;
}
.sum-head {
    font-size:10px; font-weight:900; color:#5b21b6;
    text-transform:uppercase; letter-spacing:0.1em; margin-bottom:5px;
}
.sum-body { font-size:13px; color:#3b0764; line-height:1.6; }

/* ── Verdict cards ── */
.sec-head {
    font-size:13px; font-weight:800; color:#111827;
    text-transform:uppercase; letter-spacing:0.07em;
    margin-bottom:10px; display:flex; align-items:center; gap:8px;
}
.sec-count {
    background:#f3f4f6; color:#6b7280; font-size:10px; font-weight:700;
    border-radius:999px; padding:2px 8px;
}
.vcard {
    background:#ffffff; border:1px solid #e5e7eb;
    border-radius:12px; padding:14px 16px; margin-bottom:8px;
    box-shadow:0 1px 3px rgba(0,0,0,0.04);
    transition:border-color 0.15s, box-shadow 0.15s;
}
.vcard:hover {
    border-color:#a78bfa;
    box-shadow:0 3px 10px rgba(109,40,217,0.09);
}
.vc-head {
    display:flex; justify-content:space-between;
    align-items:center; margin-bottom:7px;
}
.vc-num { font-size:10px; font-weight:700; color:#9ca3af; font-family:'JetBrains Mono',monospace; }
.vc-txt { font-size:13px; font-weight:700; color:#111827; line-height:1.45; margin-bottom:6px; }
.vc-reason {
    font-size:11.5px; color:#6b7280;
    border-left:3px solid #ddd6fe; padding-left:10px;
    border-radius:0; line-height:1.6; margin:6px 0;
}
.cbar-wrap { background:#f3f4f6; border-radius:999px; height:5px; overflow:hidden; margin:7px 0 3px; }
.cbar-fill { height:100%; border-radius:999px; }
.cbar-lbl { font-size:10px; color:#9ca3af; font-weight:600; }

/* ── Badges ── */
.badge {
    display:inline-block; padding:3px 10px; border-radius:999px;
    font-size:10px; font-weight:800; letter-spacing:0.05em; text-transform:uppercase;
}
.b-t { background:#dcfce7; color:#14532d; border:1px solid #86efac; }
.b-f { background:#fee2e2; color:#7f1d1d; border:1px solid #fca5a5; }
.b-p { background:#fef9c3; color:#713f12; border:1px solid #fde047; }
.b-u { background:#f1f5f9; color:#475569; border:1px solid #cbd5e1; }

/* ── Source chips ── */
.src-chips { display:flex; gap:5px; flex-wrap:wrap; margin-top:7px; }
.src-chip {
    background:#f3f4f6; border:1px solid #e5e7eb;
    border-radius:6px; padding:2px 8px;
    font-size:10px; color:#6b7280; font-family:'JetBrains Mono',monospace;
}

/* ── Action row ── */
.action-bar {
    display:flex; gap:10px; align-items:center;
    margin-bottom:24px;
}

/* ── Divider ── */
hr { border-color:#e5e7eb !important; margin:16px 0 !important; }

/* expander */
details summary {
    background:#f9fafb !important;
    border:1px solid #e5e7eb !important;
    border-radius:9px !important;
    font-size:11px !important;
    font-weight:600 !important;
    color:#6b7280 !important;
    padding:7px 12px !important;
}

/* sidebar collapsed override */
section[data-testid="stSidebar"] { display:none !important; }
div[data-testid="collapsedControl"] { display:none !important; }
</style>
""", unsafe_allow_html=True)

create_tables()


# ── Session defaults ──────────────────────────────────────────────────────────
if "page"    not in st.session_state: st.session_state["page"]    = "input"
if "report"  not in st.session_state: st.session_state["report"]  = None
if "running" not in st.session_state: st.session_state["running"] = False


# ── Helpers ───────────────────────────────────────────────────────────────────

def badge(v):
    m = {"true":("TRUE","b-t"),"false":("FALSE","b-f"),
         "partially_true":("PARTIAL","b-p"),"unverifiable":("?","b-u")}
    t, c = m.get(v, ("?","b-u"))
    return f'<span class="badge {c}">{t}</span>'

def cbar(score, v):
    col = {"true":"#22c55e","false":"#ef4444",
           "partially_true":"#f59e0b","unverifiable":"#94a3b8"}.get(v,"#94a3b8")
    return (f'<div class="cbar-wrap"><div class="cbar-fill" style="width:{int(score*100)}%;'
            f'background:{col}"></div></div>'
            f'<span class="cbar-lbl">Confidence {int(score*100)}%</span>')

def scol(s):
    return "#16a34a" if s >= 0.75 else ("#d97706" if s >= 0.4 else "#dc2626")

def steps_html(states, msg=""):
    icons  = {"extract":"🧠","search":"🔍","verify":"⚖️","report":"📋"}
    labels = {"extract":"Extract","search":"Search","verify":"Verify","report":"Report"}
    si     = {"wait":"","active":"⏳","done":"✅","fail":"❌"}
    h = '<div class="steps">'
    for k in ["extract","search","verify","report"]:
        s   = states.get(k, "wait")
        cls = "step "+("done" if s=="done" else "active" if s=="active" else "fail" if s=="fail" else "")
        ico = si[s] or icons[k]
        h  += (f'<div class="{cls}"><span class="step-ico">{ico}</span>'
               f'<span class="step-lbl">{labels[k]}</span></div>')
    h += "</div>"
    if msg:
        h += f'<p style="font-size:11px;color:#6b7280;font-family:monospace;margin:0 0 12px">{msg}</p>'
    return h


# ── Top Nav ───────────────────────────────────────────────────────────────────

page       = st.session_state["page"]
ollama_ok  = check_ollama()
searxng_ok = check_searxng()

dot_llama  = "#22c55e" if ollama_ok  else "#ef4444"
dot_srx    = "#22c55e" if searxng_ok else "#f59e0b"

st.markdown(f"""
<div class="topnav">
  <div class="nav-logo">
    <div class="nav-icon">🔍</div>
    <div>
      <div class="nav-brand">Fact<span>Check</span> AI</div>
    </div>
  </div>
  <div class="nav-status">
    <div class="status-dot" style="background:{dot_llama}"></div>
    <span style="font-size:11px;color:#6b7280;font-weight:500">
      {"Llama 3.2 ready" if ollama_ok else "Ollama offline"}
    </span>
    &nbsp;
    <div class="status-dot" style="background:{dot_srx}"></div>
    <span style="font-size:11px;color:#6b7280;font-weight:500">
      {"SearXNG" if searxng_ok else "DDG fallback"}
    </span>
  </div>
</div>
""", unsafe_allow_html=True)


# ═══════════════════════════════════════════════════════════
# INPUT PAGE
# ═══════════════════════════════════════════════════════════

if page == "input":

    st.markdown('<div class="page-wrap">', unsafe_allow_html=True)
    st.markdown("""
    <div class="page-heading">Verify <span>Any Claim</span></div>
    <div class="page-sub">
        Paste text or a statement below — we extract every factual claim,
        search for real evidence, and return a verdict for each one.
    </div>
    """, unsafe_allow_html=True)

    if not ollama_ok:
        st.error("⚠️  Ollama is not running. Open a VS Code terminal and run: `ollama serve`")

    # Input card
    st.markdown('<div class="input-card">', unsafe_allow_html=True)
    st.markdown('<span class="field-label">Your text</span>', unsafe_allow_html=True)

    text_input = st.text_area("",
        height=160,
        label_visibility="collapsed",
        placeholder=(
            "Paste any text here…\n\n"
            "e.g. India is the largest democracy in the world. "
            "The Great Wall of China is visible from space. "
            "Water boils at 100 degrees Celsius at sea level."
        ),
        key="text_input",
    )
    st.markdown('</div>', unsafe_allow_html=True)

    # Example chips
    st.markdown('<span class="field-label">Try an example</span>', unsafe_allow_html=True)
    examples = [
        "India is the largest democracy in the world with over 1.4 billion people.",
        "The Great Wall of China is visible from space with the naked eye.",
        "Water boils at 100 degrees Celsius at sea level.",
        "The Eiffel Tower was completed in 1889 and stands 330 metres tall.",
    ]
    cols = st.columns(2)
    for i, ex in enumerate(examples):
        with cols[i % 2]:
            if st.button(f"📝 {ex[:55]}…" if len(ex)>55 else f"📝 {ex}",
                         key=f"ex_{i}", use_container_width=True):
                st.session_state["prefill"] = ex
                st.rerun()

    if "prefill" in st.session_state:
        text_input = st.session_state.pop("prefill")
        st.rerun()

    st.markdown("<br>", unsafe_allow_html=True)

    # Analyze button
    if st.button("🔍  Analyze Text", type="primary", use_container_width=False):
        if not text_input.strip():
            st.warning("Please enter some text to analyze.")
        elif not ollama_ok:
            st.error("Start Ollama first: run `ollama serve` in a VS Code terminal.")
        else:
            st.session_state["pending_text"] = text_input.strip()
            st.session_state["page"] = "loading"
            st.rerun()

    st.markdown('</div>', unsafe_allow_html=True)


# ═══════════════════════════════════════════════════════════
# LOADING PAGE  (runs pipeline, then redirects to results)
# ═══════════════════════════════════════════════════════════

elif page == "loading":

    st.markdown('<div class="page-wrap">', unsafe_allow_html=True)
    st.markdown("""
    <div class="page-heading">Analysing <span>Your Text</span></div>
    <div class="page-sub">Extracting claims, searching evidence, verifying with Llama 3.2…</div>
    """, unsafe_allow_html=True)

    from database import (create_tables, insert_input, insert_claim,
                           insert_evidence, insert_result, insert_report, get_full_report)
    from pipeline  import (extract_claims, generate_queries, verify_claim,
                            compute_score, generate_summary)
    from search    import multi_search

    text = st.session_state.get("pending_text","")

    sp = st.empty()
    mp = st.empty()

    def upd(states, msg):
        sp.markdown(steps_html(states, msg), unsafe_allow_html=True)

    try:
        upd({"extract":"active","search":"wait","verify":"wait","report":"wait"},
            "🧠 Asking Llama 3.2 to extract claims…")
        input_id = insert_input("text", text)
        claims   = extract_claims(text)

        if not claims:
            st.warning("No verifiable claims found. Try different text.")
            time.sleep(2)
            st.session_state["page"] = "input"
            st.rerun()

        upd({"extract":"done","search":"wait","verify":"wait","report":"wait"},
            f"✅ Found {len(claims)} claim(s) — searching evidence…")
        time.sleep(0.2)

        all_results = []
        for idx, claim_text in enumerate(claims):
            upd({"extract":"done","search":"active","verify":"wait","report":"wait"},
                f"🔍 Searching — claim {idx+1}/{len(claims)}: {claim_text[:60]}…")
            claim_id = insert_claim(input_id, claim_text, idx)
            queries  = generate_queries(claim_text)
            evidence = multi_search(queries, max_per_query=3)
            for e in evidence:
                insert_evidence(claim_id, e["url"], e["title"], e["snippet"])

            upd({"extract":"done","search":"done","verify":"active","report":"wait"},
                f"⚖️  Verifying claim {idx+1}/{len(claims)} with Llama 3.2…")
            result = verify_claim(claim_text, evidence)
            insert_result(claim_id, result["verdict"],
                          result["confidence"], result["reasoning"])
            all_results.append({
                "claim_id":  claim_id,
                "claim_text":claim_text,
                "verdict":   result["verdict"],
                "confidence":result["confidence"],
                "reasoning": result["reasoning"],
                "evidence":  evidence,
            })

        upd({"extract":"done","search":"done","verify":"done","report":"active"},
            "📋 Building report…")
        score   = compute_score(all_results)
        summary = generate_summary(all_results, score)
        insert_report(input_id, score, summary)

        upd({"extract":"done","search":"done","verify":"done","report":"done"},
            f"✅ Done! Accuracy: {score:.0%}")
        time.sleep(0.4)

        st.session_state["report"] = get_full_report(input_id)
        st.session_state["page"]   = "results"
        st.rerun()

    except ConnectionError:
        st.error("Cannot reach Ollama. Run `ollama serve` in a terminal.")
        time.sleep(2)
        st.session_state["page"] = "input"
        st.rerun()
    except Exception as e:
        st.error(f"Error: {e}")
        time.sleep(2)
        st.session_state["page"] = "input"
        st.rerun()

    st.markdown('</div>', unsafe_allow_html=True)


# ═══════════════════════════════════════════════════════════
# RESULTS PAGE
# ═══════════════════════════════════════════════════════════

elif page == "results":

    report = st.session_state.get("report")
    if not report:
        st.session_state["page"] = "input"
        st.rerun()

    score  = float(report.get("overall_score", 0.0))
    summ   = report.get("summary","")
    claims = report.get("claims",[])
    bd     = {"true":0,"false":0,"partially_true":0,"unverifiable":0}
    for c in claims:
        bd[c.get("verdict","unverifiable")] += 1

    st.markdown('<div class="page-wrap">', unsafe_allow_html=True)

    # Header row: title + action buttons
    h_col, btn_col = st.columns([3, 2])
    with h_col:
        st.markdown(f"""
        <div class="page-heading">Verification <span>Results</span></div>
        <div class="page-sub">{len(claims)} claim(s) analysed</div>
        """, unsafe_allow_html=True)
    with btn_col:
        st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)
        dl_col, back_col = st.columns(2)
        with dl_col:
            st.download_button(
                "⬇️  Download Report",
                data=json.dumps(report, indent=2),
                file_name=f"factcheck_report_{report.get('input_id','')}.json",
                mime="application/json",
                use_container_width=True,
                type="primary",
            )
        with back_col:
            if st.button("← New Check", use_container_width=True, type="secondary"):
                st.session_state["page"]   = "input"
                st.session_state["report"] = None
                st.rerun()

    st.markdown("<br>", unsafe_allow_html=True)

    # Score tiles
    sc = scol(score)
    tiles = [
        (f"{int(score*100)}%", "Accuracy",  sc),
        (bd["true"],           "True",      "#16a34a"),
        (bd["false"],          "False",     "#dc2626"),
        (bd["partially_true"], "Partial",   "#d97706"),
        (bd["unverifiable"],   "Unknown",   "#94a3b8"),
    ]
    grid = '<div class="score-grid">'
    for n, l, c in tiles:
        grid += (f'<div class="sc-tile"><div class="sc-n" style="color:{c}">{n}</div>'
                 f'<div class="sc-l">{l}</div></div>')
    grid += "</div>"
    st.markdown(grid, unsafe_allow_html=True)

    # Summary box
    if summ:
        st.markdown(
            f'<div class="sumbox"><div class="sum-head">AI Summary</div>'
            f'<div class="sum-body">{summ}</div></div>',
            unsafe_allow_html=True)

    st.divider()

    # Claims heading
    st.markdown(
        f'<div class="sec-head">Claims '
        f'<span class="sec-count">{len(claims)}</span></div>',
        unsafe_allow_html=True)

    # Filter tabs
    tab_all, tab_t, tab_f, tab_p, tab_u = st.tabs([
        f"All ({len(claims)})",
        f"✅ True ({bd['true']})",
        f"❌ False ({bd['false']})",
        f"⚠️ Partial ({bd['partially_true']})",
        f"❓ Unknown ({bd['unverifiable']})",
    ])

    def render_claims(filtered):
        if not filtered:
            st.markdown('<p style="font-size:13px;color:#9ca3af;padding:8px 0">No claims in this category.</p>',
                        unsafe_allow_html=True)
            return
        for i, cl in enumerate(filtered):
            v  = cl.get("verdict","unverifiable")
            c  = float(cl.get("confidence",0.0))
            ev = cl.get("evidence",[])

            # source domain chips
            src_html = ""
            if ev:
                src_html = '<div class="src-chips">'
                for e in ev[:4]:
                    url = e.get("url","")
                    try:
                        from urllib.parse import urlparse
                        domain = urlparse(url).netloc.replace("www.","")[:30]
                    except Exception:
                        domain = url[:30]
                    if domain:
                        src_html += f'<span class="src-chip">{domain}</span>'
                src_html += "</div>"

            orig_idx = claims.index(cl) + 1
            st.markdown(f"""
            <div class="vcard">
              <div class="vc-head">
                <span class="vc-num">CLAIM #{orig_idx}</span>
                {badge(v)}
              </div>
              <div class="vc-txt">{cl.get('claim_text','')}</div>
              <div class="vc-reason">{cl.get('reasoning','')}</div>
              {cbar(c,v)}
              {src_html}
            </div>""", unsafe_allow_html=True)

            if ev:
                with st.expander(f"📎 View {len(ev)} source(s)"):
                    for e in ev:
                        url   = e.get("url","#")
                        title = e.get("title") or url
                        snip  = e.get("snippet","")
                        src   = e.get("source","")
                        st.markdown(f"""
                        <div style="background:#f9fafb;border:1px solid #e5e7eb;border-radius:9px;
                                    padding:10px 12px;margin-bottom:6px">
                          <div style="font-size:12px;font-weight:600;color:#4f46e5;margin-bottom:3px">
                            <a href="{url}" target="_blank"
                               style="color:#4f46e5;text-decoration:none">{title[:90]}</a>
                            {"&nbsp;<span style='font-size:10px;color:#9ca3af;font-weight:400'>["+src+"]</span>" if src else ""}
                          </div>
                          <div style="font-size:12px;color:#6b7280;line-height:1.5">{snip[:200]}</div>
                          <div style="font-size:10px;color:#9ca3af;font-family:monospace;margin-top:4px;
                                      white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{url[:80]}</div>
                        </div>""", unsafe_allow_html=True)

    filt_map = {
        tab_all: None,
        tab_t:   "true",
        tab_f:   "false",
        tab_p:   "partially_true",
        tab_u:   "unverifiable",
    }
    for tab, filt in filt_map.items():
        with tab:
            shown = [c for c in claims if filt is None or c.get("verdict")==filt]
            render_claims(shown)

    st.markdown('</div>', unsafe_allow_html=True)