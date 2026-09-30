# Krishi Sakhi: command cheat sheet

Every command you need to start, check, stop and debug the WhatsApp chatbot.
First-time setup (accounts, keys, `.env`) is in [README.md](README.md). This file assumes that's done.

> Commands are for **Windows PowerShell** unless marked otherwise.
> On **Mac/Linux**: use `source .venv/bin/activate` instead of `.venv\Scripts\Activate.ps1`, and `curl` instead of `curl.exe`.
>
> Replace the placeholders with your own values from `.env`. **Don't paste real tokens into this file.**
> `YOUR-NGROK-DOMAIN` · `TOKEN` (WA_ACCESS_TOKEN) · `PHONE_ID` (WA_PHONE_NUMBER_ID) · `WABA_ID` (WA_BUSINESS_ACCOUNT_ID) · `APP_ID` · `APP_SECRET` · `GEMINI_KEY` · `ADMIN_KEY` (ADMIN_API_KEY)

---

## ▶️ Start the bot (every day)

You need **3 things running**: Redis, the server, and ngrok.

### Step 1: Redis
Open **Docker Desktop** and wait until it says *Engine running*. Then:
```powershell
docker start krishi-redis
```
First time ever? Create the container instead:
```powershell
docker run -d --name krishi-redis -p 6379:6379 --restart unless-stopped redis:7-alpine
```

### Step 2: Server (Terminal 1)
```powershell
cd E:\Krushit_ALL\AKRSP\Whatsapp-Chatbot
.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --port 8000
```

### Step 3: ngrok (Terminal 2)
```powershell
ngrok http 8000 --url=https://YOUR-NGROK-DOMAIN.ngrok-free.dev
```
(Find your free fixed domain at dashboard.ngrok.com → Domains. Without `--url`, the address changes every time and you must update the Callback URL in Meta.)

### Step 4: Check it's working
```powershell
curl.exe http://localhost:8000/health
curl.exe https://YOUR-NGROK-DOMAIN.ngrok-free.dev/health
```
Both should print `{"ok":true}`. Now send **"hi"** to the bot on WhatsApp.

---

## ⏹️ Stop the bot

| What | How |
|---|---|
| Server | **Ctrl+C** in Terminal 1 |
| ngrok | **Ctrl+C** in Terminal 2 |
| Redis (optional) | `docker stop krishi-redis` |

Server still running in the background (port 8000 busy)?
```powershell
Stop-Process -Id (Get-NetTCPConnection -LocalPort 8000 -State Listen).OwningProcess -Force
```

---

## 🔄 After changing `.env`

The server **does not** re-read `.env` by itself. Restart it:
```powershell
# In Terminal 1: Ctrl+C, then
uvicorn app.main:app --reload --port 8000
```

---

## 🩺 Health checks

```powershell
# Server + Redis
curl.exe http://localhost:8000/health

# Redis directly (expect PONG)
docker exec krishi-redis redis-cli ping

# Is something listening on port 8000?
Get-NetTCPConnection -LocalPort 8000 -State Listen

# ngrok live request inspector (open in browser)
start http://127.0.0.1:4040
```

---

## 📱 Meta / WhatsApp checks

```powershell
# 1. Is the access token valid? (expect your bot's phone number)
curl.exe "https://graph.facebook.com/v23.0/PHONE_ID?fields=display_phone_number,verified_name" -H "Authorization: Bearer TOKEN"

# 2. Is your app linked to the WhatsApp Business Account? (your app's name must be listed)
curl.exe "https://graph.facebook.com/v23.0/WABA_ID/subscribed_apps" -H "Authorization: Bearer TOKEN"

# 2b. Not listed? Link it (expect {"success":true})
curl.exe -X POST "https://graph.facebook.com/v23.0/WABA_ID/subscribed_apps" -H "Authorization: Bearer TOKEN"

# 3. Webhook URL + subscribed fields (expect your ngrok URL + "messages")
curl.exe "https://graph.facebook.com/v23.0/APP_ID/subscriptions" -H "Authorization: Bearer APP_ID|APP_SECRET"

# 4. Which app/user does the token belong to, and when does it expire?
curl.exe "https://graph.facebook.com/v23.0/debug_token?input_token=TOKEN" -H "Authorization: Bearer TOKEN"
```

---

## 🤖 Gemini checks

```powershell
# Is the key valid and does the model exist?
curl.exe "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite" -H "x-goog-api-key: GEMINI_KEY"

# List the models your key can use
curl.exe "https://generativelanguage.googleapis.com/v1beta/models?pageSize=100" -H "x-goog-api-key: GEMINI_KEY"
```
| Result | Meaning |
|---|---|
| model details | ✅ key and model OK |
| `401 ACCESS_TOKEN_TYPE_UNSUPPORTED` | wrong kind of key: get an API key (e.g. starting with `AQ.` or `AIza`) from aistudio.google.com/apikey |
| `404` | model name wrong or retired |
| `429` | free-tier limit hit: wait or enable billing |
| `503 high demand` | Google is overloaded: temporary, try again in a minute |

**Ask the bot's brain a question without WhatsApp** (in Terminal with `.venv` active):
```powershell
$env:PYTHONIOENCODING="utf-8"; python -c "import asyncio; from app.config import Settings; from app.brain import Brain, GeminiClient; s=Settings(); b=Brain(GeminiClient(s.gemini_api_key), s.gemini_model, s.gemini_thinking_level); print(asyncio.run(b.answer('ટામેટાના પાન પીળા કેમ પડે?', 'gu-IN')))"
```

---

## 💬 See conversations

```powershell
# Last 20 chats (all farmers)
curl.exe "http://localhost:8000/admin/chats?limit=20" -H "X-Admin-Key: ADMIN_KEY"

# One farmer's chats (number with country code, no +)
curl.exe "http://localhost:8000/admin/chats?phone=919800000001&limit=50" -H "X-Admin-Key: ADMIN_KEY"
```

---

## 🗄️ Redis commands

```powershell
# Open the Redis shell (type exit to leave)
docker exec -it krishi-redis redis-cli

# Count chat log entries
docker exec krishi-redis redis-cli XLEN chatlog

# A farmer's saved language / memory / today's message count
docker exec krishi-redis redis-cli GET ks:lang:919800000001
docker exec krishi-redis redis-cli LRANGE ks:hist:919800000001 0 -1
docker exec krishi-redis redis-cli KEYS "ks:count:919800000001:*"

# Reset one farmer (language + memory) so they get the language buttons again
docker exec krishi-redis redis-cli DEL ks:lang:919800000001 ks:hist:919800000001

# ⚠️ Wipe EVERYTHING (all farmers, all logs). Local testing only!
docker exec krishi-redis redis-cli FLUSHDB
```

---

## 🧪 Tests

```powershell
.venv\Scripts\Activate.ps1
pytest -q            # all tests
pytest -q -x         # stop at first failure
pytest -q -k voice   # only tests with "voice" in the name
```

---

## 📦 Install / update

```powershell
# First time
git clone https://github.com/Sumit-Patel08/Whatsapp-Chatbot.git
cd Whatsapp-Chatbot
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # then fill it in

# Get the latest code
git pull
pip install -r requirements.txt

# Tools
winget install ffmpeg        # needed for voice notes
ffmpeg -version
ngrok config add-authtoken YOUR_NGROK_AUTHTOKEN
```

---

## 🐳 Run everything in Docker (optional, like production)

```powershell
docker build -t krishi-sakhi .
docker run --rm -p 8000:8000 --env-file .env -e REDIS_URL=redis://host.docker.internal:6379/0 krishi-sakhi
```
(`host.docker.internal` lets the container reach the Redis on your laptop.)

---

## 🚀 Deploy

**Railway**: push to GitHub, then railway.app → New Project → Deploy from GitHub repo (see README §12).

**Google Cloud Run**
```powershell
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
gcloud run deploy krishi-sakhi --source . --region asia-south1 --allow-unauthenticated --min-instances 1 --no-cpu-throttling --memory 1Gi
gcloud run services logs read krishi-sakhi --region asia-south1 --limit 100
```
After deploying, set the Meta Callback URL to `https://YOUR-DEPLOYED-URL/webhook`.

---

## 🆘 Quick fixes

| You see | Do this |
|---|---|
| `/health` → `"redis":"unreachable"` | Open Docker Desktop → `docker start krishi-redis` |
| Bot replies "માફ કરજો, અત્યારે થોડી તકલીફ છે…" | Read the error in Terminal 1. Usually a Gemini key or `503 high demand` problem ([Gemini checks](#-gemini-checks)) |
| ngrok shows no `POST /webhook` | [Meta checks](#-meta--whatsapp-checks) 2 and 3 |
| `POST /webhook 403` | `WA_APP_SECRET` wrong → fix `.env` → restart server |
| Error 190 / token expired | New token → `.env` → restart server |
| `[Errno 10048]` / port 8000 in use | [Stop the old server](#️-stop-the-bot) |
| `running scripts is disabled` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| Voice notes fail | `winget install ffmpeg`, reopen the terminal, restart the server |

More in [README.md → Troubleshooting](README.md#11-troubleshooting).
