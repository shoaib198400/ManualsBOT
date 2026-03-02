# HPCL Integrated Assistant - Windows Setup

## 1) What this app does
HPCL Integrated Assistant is a Windows desktop chatbot (PySide6) that answers operational questions using **local manuals** only.

- Manuals source (read-only): `C:\Users\PC\Desktop\MANUALS`
- All generated data (index/cache/logs/temp/assets/demo): `C:\ManpowerAutomation\BotData\`
- Never writes into the manuals directory.

## 2) Recommended Python version
Use **Python 3.11** for best compatibility.

## 3) Create virtual environment
```powershell
cd "d:\SHOAIB\VS CODE PROJECTS\ManualsBOT"
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

## 4) Install dependencies
Normal install:
```powershell
pip install -r requirements.txt
```

If corporate SSL inspection blocks pip:
```powershell
pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org -r requirements.txt
```

If behind proxy:
```powershell
setx HTTPS_PROXY http://username:password@proxy-host:proxy-port
setx HTTP_PROXY http://username:password@proxy-host:proxy-port
```

If your company uses a custom CA bundle:
```powershell
setx PIP_CERT C:\path\to\company-ca-bundle.pem
```

Last resort only (not recommended):
- Temporarily disable HTTPS verification for troubleshooting. Do not keep this in normal use.

## 5) Add robot avatar image
Copy your robot image to one of these:
- `C:\ManpowerAutomation\BotData\assets\robot.jpg` (default)
- or update `avatar_image_path` in `config/config.yaml`

## 6) Configure LLM provider (optional)
Edit `config/config.yaml`:
- `mock` (default, offline conservative mode)
- `openai` (requires `OPENAI_API_KEY` env variable)
- `ollama` (requires local Ollama at `http://localhost:11434`)

For OpenAI key:
```powershell
setx OPENAI_API_KEY "your_key_here"
```

## 7) PDF password handling (encrypted OISD PDFs)
Do **not** hardcode passwords.

Supported password sources:
1. Environment variable (comma-separated):
```powershell
setx BOT_PDF_PASSWORDS "pass1,pass2,pass3"
```
2. JSON file at `C:\ManpowerAutomation\BotData\secrets.json`:
```json
{
  "pdf_passwords": ["pass1", "pass2"]
}
```

If passwords fail, files are marked locked and indexing continues.
Logs only contain password-required/failed status, never actual password values.

## 8) Run the app
```powershell
python -m app.main
```

## 9) Re-index behavior
- Click **Re-index** in UI.
- Incremental by SHA-256 hash via `manifest.json` in `C:\ManpowerAutomation\BotData\index\manifest.json`.
- Unchanged files are skipped.
- If manuals folder is empty, demo docs are auto-created under `C:\ManpowerAutomation\BotData\demo_manuals`.

## 10) Index output files
Under `C:\ManpowerAutomation\BotData\index\`:
- `manifest.json`
- `chunks.json`
- `vectors.faiss`
- `stats.json`

Logs under:
- `C:\ManpowerAutomation\BotData\logs\assistant.log`
