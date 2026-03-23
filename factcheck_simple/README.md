# AI Fact-Check System
**100% local · Python · SQLite · Llama 3 · DuckDuckGo · No cloud APIs**

---

## Project files (that's all there is)

```
factcheck_simple/
├── app.py          ← Streamlit UI  (run this)
├── factcheck.py    ← Pipeline orchestrator
├── pipeline.py     ← LLM logic (extract, verify, summarize)
├── search.py       ← DuckDuckGo scraping
├── database.py     ← SQLite (pure sqlite3, no ORM)
├── llm.py          ← Ollama/Llama 3 client
└── requirements.txt
```

---

## Setup in VS Code (step by step)

### Step 1 — Install Ollama (one time)
- **Windows**: https://ollama.com/download → download & install
- **Mac**: `brew install ollama`
- **Linux**: `curl -fsSL https://ollama.com/install.sh | sh`

### Step 2 — Pull Llama 3 (one time, ~4.7 GB)
Open VS Code terminal (`Ctrl + backtick`):
```
ollama pull llama3
```

### Step 3 — Open the project folder in VS Code
```
File → Open Folder → select the factcheck_simple folder
```

### Step 4 — Install Python packages
In VS Code terminal:
```
pip install requests beautifulsoup4 streamlit
```

### Step 5 — Open TWO terminals in VS Code
Click the `+` button in the terminal panel to open a second terminal.

**Terminal 1 — Start Ollama:**
```
ollama serve
```
Leave this running. You should see: `Listening on 127.0.0.1:11434`

**Terminal 2 — Run the app:**
```
streamlit run app.py
```

### Step 6 — Open in browser
VS Code will show a popup. Click **Open in Browser**, or go to:
```
http://localhost:8501
```

---

## That's it. Paste text, click Analyze.

---

## How it works

```
Your text
   ↓
Llama 3 extracts factual claims
   ↓
Llama 3 generates search queries per claim
   ↓
DuckDuckGo fetches real evidence (no API key)
   ↓
Llama 3 verifies each claim → True / False / Partial / Unknown
   ↓
Results saved to SQLite database
   ↓
Report shown in Streamlit UI
```

---

## Troubleshooting

| Error | Fix |
|-------|-----|
| `streamlit: command not found` | Run `pip install streamlit` |
| `File does not exist: app.py` | Make sure you're in the `factcheck_simple` folder: `cd factcheck_simple` |
| Ollama offline (red dot in sidebar) | Run `ollama serve` in Terminal 1 |
| `llama3 not found` | Run `ollama pull llama3` |
| Slow results | Normal — Llama 3 runs on your CPU locally, takes 1-3 min |
| No search results | DuckDuckGo may be rate-limiting — wait 30s and retry |
