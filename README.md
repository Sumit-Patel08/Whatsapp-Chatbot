# Krishi Sakhi: WhatsApp AI helper for women farmers

A WhatsApp chatbot that understands **text, voice notes and crop photos** in **Gujarati, Hindi and English**, and replies in the farmer's own language (voice questions get voice answers).

This guide takes you from zero to a working bot on your own laptop, and then online. Follow the steps **in order**. Every step ends with a **✅ Check** so you know it worked before moving on.

> Already set up? See **[COMMANDS.md](COMMANDS.md)** for the daily start/stop commands and every check in one place.

## Contents

1. [How it works](#1-how-it-works)
2. [Before you start](#2-before-you-start)
3. [Install the tools](#3-install-the-tools)
4. [Get the code](#4-get-the-code)
5. [Get your keys (Meta, Gemini, Redis)](#5-get-your-keys)
6. [Create the `.env` file](#6-create-the-env-file)
7. [Run the bot on your laptop](#7-run-the-bot-on-your-laptop)
8. [Connect WhatsApp to your laptop](#8-connect-whatsapp-to-your-laptop)
9. [Test it from your phone](#9-test-it-from-your-phone)
10. [Check your setup (when something doesn't work)](#10-check-your-setup)
11. [Troubleshooting](#11-troubleshooting)
12. [Deploy online](#12-deploy-online)
13. [Go-live checklist](#13-go-live-checklist)
14. [Costs](#14-costs-approximate)
15. [Project structure](#15-project-structure)

---

## 1. How it works

```
Farmer's WhatsApp
      │  (text / voice note / photo)
      ▼
Meta WhatsApp Cloud API ──POST──► YOUR BACKEND  /webhook   (FastAPI)
                                     │
                                     ├─ download voice/photo from Meta
                                     ├─ voice → text ............ Google Gemini
                                     ├─ think + answer .......... Google Gemini
                                     ├─ text → voice ............ Google Gemini TTS + ffmpeg
                                     ├─ memory, limits, logs .... Redis
                                     │
Meta WhatsApp Cloud API ◄──POST── send reply (text or voice note)
      │
      ▼
Farmer's WhatsApp
```

- **Meta** forwards every message sent to the bot number to your **webhook URL**.
- Your **backend** (this code) does all the work and sends the reply back through Meta.
- While testing, the backend runs on your laptop and **ngrok** gives it a public HTTPS link that Meta can reach.
- No n8n or other workflow tool is needed.

---

## 2. Before you start

### What you will need

| Thing | Cost | Time |
|---|---|---|
| A laptop (Windows, Mac or Linux) | – | – |
| A Facebook account (for Meta developer tools) | free | 5 min |
| A Google account (for the Gemini API key) | free to start | 5 min |
| An ngrok account | free | 5 min |
| Your phone with WhatsApp (to test) | – | – |

Total setup time: about **1–2 hours** the first time.

### Setting up your own bot, or joining a friend's?

- **Your own bot (recommended for learning):** do every step below with your own accounts and keys.
- **Joining a friend's existing Meta app:** the owner must:
  1. Add you in **developers.facebook.com → their app → App roles → Roles → Add People** (as Developer).
  2. Add your phone number to the **"To"** list in **WhatsApp → API Setup**.
  3. Send you the `.env` values **privately** (never in a group chat or on GitHub).

> ⚠️ **One Meta app = one webhook URL.** If two friends share one Meta app, messages only go to the laptop whose ngrok URL is saved in Meta at that moment. If you both want to test at the same time, each of you needs your own Meta app.

---

## 3. Install the tools

| Tool | Why | Windows | Mac | Linux |
|---|---|---|---|---|
| **Python 3.11+** | runs the bot | python.org/downloads (tick **"Add python.exe to PATH"**) | `brew install python` | `sudo apt install python3 python3-venv` |
| **Git** | download the code | git-scm.com | `brew install git` | `sudo apt install git` |
| **ffmpeg** | voice notes | `winget install ffmpeg` | `brew install ffmpeg` | `sudo apt install ffmpeg` |
| **Docker Desktop** | runs Redis locally | docker.com/products/docker-desktop | same | `sudo apt install docker.io` |
| **ngrok** | public link for your laptop | ngrok.com/download | `brew install ngrok` | ngrok.com/download |

After installing ngrok, sign in at **dashboard.ngrok.com**, copy your authtoken, and run:

```bash
ngrok config add-authtoken YOUR_NGROK_AUTHTOKEN
```

**Close and reopen your terminal** after installing everything, so the new commands are found.

✅ **Check:** each of these prints a version number:

```bash
python --version
```
```bash
git --version
```
```bash
ffmpeg -version
```
```bash
docker --version
```
```bash
ngrok version
```

> Without ffmpeg, text and photos still work, but **voice notes fail**.

---

## 4. Get the code

```bash
git clone https://github.com/Sumit-Patel08/Whatsapp-Chatbot.git
```
```bash
cd Whatsapp-Chatbot
```

Create a virtual environment and install the packages:

**Windows (PowerShell)**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
> If PowerShell says *"running scripts is disabled"*, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then try again.

**Mac / Linux**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

You'll see `(.venv)` at the start of your terminal line. **Activate it again every time you open a new terminal** for this project.

✅ **Check:** the tests pass. They use fake Meta, Gemini and Redis, so no keys are needed yet.

```bash
pytest -q
```

---

## 5. Get your keys

You need these values. Write each one down as you get it:

| Value | From |
|---|---|
| `WA_ACCESS_TOKEN` | Meta (5.1) |
| `WA_PHONE_NUMBER_ID` | Meta (5.1) |
| `WA_BUSINESS_ACCOUNT_ID` | Meta (5.1) |
| `WA_APP_SECRET` | Meta (5.1) |
| `WA_VERIFY_TOKEN` | you invent it (5.1) |
| `GEMINI_API_KEY` | Google (5.2) |
| `REDIS_URL` | Docker or Upstash (5.3) |

### 5.1 Meta (WhatsApp)

**Step A: Create a developer app**
1. Go to **developers.facebook.com** and log in. If asked, register as a developer (verify phone/email).
2. **My Apps → Create App**.
3. Choose the **"Connect with customers through WhatsApp"** use case (or **Other → Business** if you don't see it), give it a name, and create or select a business portfolio.
4. If WhatsApp isn't added yet: **Add product → WhatsApp → Set up**.

**Step B: Use Meta's free test number**
1. Open **WhatsApp → API Setup**.
2. Meta gives you a **test phone number** (like `+1 555 …`).
3. Under **"To"**, add **your own WhatsApp number** and enter the code sent to it. You can add up to 5 numbers. **Only these numbers can talk to the test bot.**
4. Copy from this page:
   - **Phone number ID**: this is `WA_PHONE_NUMBER_ID`. It's a long ID, **not** the phone number itself.
   - **WhatsApp Business Account ID**: this is `WA_BUSINESS_ACCOUNT_ID`.
5. Click **Send message** on that page. You should get a "Hello World" template message on your phone.
6. **Reply "hi" to that message from your phone.** This opens the 24-hour chat window, and the bot can only reply inside it.

**Step C: Access token**
- **Quick test (expires in 24 hours):** on **API Setup**, click **Generate access token** and copy the whole thing.
- **Permanent token (do this before friends or farmers use it):**
  1. Go to **business.facebook.com → Settings → Users → System users → Add**. Name it `krishi-bot` and set the role to **Admin**.
  2. **Assign assets**: your app → Full control; your WhatsApp account → Full control.
  3. **Generate token**: select your app, set expiry to **Never**, and tick `whatsapp_business_messaging` and `whatsapp_business_management`.
  4. Copy it right away. It's shown only once.

This is `WA_ACCESS_TOKEN`. **A real token starts with `EAA` and is very long (200+ characters).** If yours doesn't, it was copied wrong.

**Step D: App secret**
- **App settings → Basic → App secret → Show**. This is `WA_APP_SECRET`.

**Step E: Verify token**
- Invent any random string, e.g. `ks-verify-8f3a91c2d7`. This is `WA_VERIFY_TOKEN`. You'll type the same value into Meta in step 8.

**Later, for real farmers:** see [Go-live checklist](#13-go-live-checklist). It covers business verification, a real phone number, a payment method, a privacy policy, and switching the app to Live.

### 5.2 Google Gemini (the AI brain and voice)

1. Go to **aistudio.google.com** and sign in.
2. **Get API key → Create API key** (choose or create a Google Cloud project).
3. Copy it. This is `GEMINI_API_KEY`. The same key is used for answers **and** voice.
4. Check model names at **ai.google.dev/gemini-api/docs/models** and update `GEMINI_MODEL`, `GEMINI_STT_MODEL` and `GEMINI_TTS_MODEL` in `.env` if the defaults have been retired.
5. Optional: in **AI Studio → Generate speech**, try Gujarati/Hindi sentences and pick a female voice (`Sulafat`, `Kore`, `Aoede`, `Leda`, …). This is `GEMINI_TTS_VOICE`.

> The free tier is fine for testing. Before real farmers use the bot, **enable billing** (higher limits, different data terms) and set a **budget alert** in console.cloud.google.com → Billing.

### 5.3 Redis (chat memory, daily limits, logs)

**For your laptop, use Docker (recommended).** Open **Docker Desktop** and wait until it says *running*, then run this once:

```bash
docker run -d --name krishi-redis -p 6379:6379 --restart unless-stopped redis:7-alpine
```

Your value: `REDIS_URL=redis://localhost:6379/0`

After a reboot, just open Docker Desktop. The container starts by itself. If it doesn't, run `docker start krishi-redis`.

✅ **Check:**
```bash
docker exec krishi-redis redis-cli ping
```
It should print `PONG`.

**For deployment (online), use Upstash:** go to upstash.com → Create database → Redis, choose the Mumbai region, and copy the `rediss://…` URL.

> ⚠️ Many college, office and some home Wi-Fi networks **block port 6379**, so Upstash times out from your laptop. That's why local Docker Redis is recommended for testing. Upstash works fine from Railway or Cloud Run.

---

## 6. Create the `.env` file

Copy the template:

**Windows**
```powershell
copy .env.example .env
```
**Mac / Linux**
```bash
cp .env.example .env
```

Open `.env` in any editor (VS Code, Notepad) and fill it in:

```env
APP_ENV=development
LOG_LEVEL=INFO
ADMIN_API_KEY=make-up-a-long-random-string

WA_ACCESS_TOKEN=EAA...
WA_PHONE_NUMBER_ID=1234567890123456
WA_BUSINESS_ACCOUNT_ID=1234567890123456
WA_APP_SECRET=abc123...
WA_VERIFY_TOKEN=ks-verify-8f3a91c2d7
GRAPH_API_VERSION=v23.0

GEMINI_API_KEY=...
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_THINKING_LEVEL=low
GEMINI_STT_MODEL=gemini-3.5-flash-lite
GEMINI_TTS_MODEL=gemini-3.1-flash-tts-preview
GEMINI_TTS_VOICE=Sulafat

REDIS_URL=redis://localhost:6379/0
DATABASE_URL=

DEFAULT_LANGUAGE=gu-IN
DAILY_MESSAGE_LIMIT=50
MAX_VOICE_SECONDS=120
VOICE_REPLY_ALSO_TEXT=false

SENTRY_DSN=
```

Rules:
- **No spaces around `=`** and **no quotes** around values.
- **Never commit `.env`** to GitHub. It's already in `.gitignore`.
- **Every time you change `.env`, stop the server (Ctrl+C) and start it again.** The server does not pick up `.env` changes by itself, even with `--reload`.

| Setting | What it does |
|---|---|
| `DEFAULT_LANGUAGE` | language used before a farmer picks one: `gu-IN`, `hi-IN` or `en-IN` |
| `DAILY_MESSAGE_LIMIT` | messages per farmer per day (India time) |
| `MAX_VOICE_SECONDS` | longer voice notes get a polite "please keep it shorter" reply |
| `VOICE_REPLY_ALSO_TEXT` | `true` = send text as well as voice (costs 2 WhatsApp messages) |
| `ADMIN_API_KEY` | password for `/admin/chats` |

---

## 7. Run the bot on your laptop

You need **Redis running** (Docker Desktop open) and **two terminals**.

**Terminal 1: the bot server** (in the project folder, with `.venv` activated)
```bash
uvicorn app.main:app --reload --port 8000
```

✅ **Check:** open http://localhost:8000/health in your browser. You should see `{"ok":true}`.
If you see `"redis":"unreachable"`, Redis isn't running. Go back to [5.3](#53-redis-chat-memory-daily-limits-logs).

**Terminal 2: ngrok**
```bash
ngrok http 8000
```

Copy the **Forwarding** address, e.g. `https://something-random.ngrok-free.dev`.

> Free ngrok accounts get **one fixed domain**. Find it in **dashboard.ngrok.com → Domains** and start ngrok with `ngrok http 8000 --url=https://your-domain.ngrok-free.dev`. Then the URL never changes and you don't have to update Meta every time.

✅ **Check:** open `https://YOUR-NGROK-URL/health` in your browser. You should see `{"ok":true}`. If ngrok shows a warning page first, click **Visit Site**.

**Keep both terminals open** while testing.

---

## 8. Connect WhatsApp to your laptop

### 8.1 Set the webhook
1. Go to developers.facebook.com → your app → **WhatsApp → Configuration**.
2. Under **Webhook**, click **Edit** and enter:
   - **Callback URL:** `https://YOUR-NGROK-URL/webhook` (don't forget `/webhook`)
   - **Verify token:** exactly your `WA_VERIFY_TOKEN`
3. Click **Verify and save**.

✅ **Check:** the ngrok terminal shows `GET /webhook 200 OK`.

### 8.2 Subscribe to messages
Still on **WhatsApp → Configuration**, under **Webhook fields**, click **Manage** and turn on **`messages`**.

### 8.3 Link your app to your WhatsApp Business Account (easy to miss!)

Meta sometimes does **not** link your app to your WhatsApp Business Account automatically. When that happens, the webhook verifies fine but **no messages ever arrive**. Run this once to be sure (it's safe to run again).

Replace `WABA_ID` and `TOKEN` with your `WA_BUSINESS_ACCOUNT_ID` and `WA_ACCESS_TOKEN`:

**Windows** (use `curl.exe`, not `curl`)
```powershell
curl.exe -X POST "https://graph.facebook.com/v23.0/WABA_ID/subscribed_apps" -H "Authorization: Bearer TOKEN"
```
**Mac / Linux**
```bash
curl -X POST "https://graph.facebook.com/v23.0/WABA_ID/subscribed_apps" -H "Authorization: Bearer TOKEN"
```

✅ **Check:** it prints `{"success":true}`.

---

## 9. Test it from your phone

Send these to the bot's number, from a phone that is in the **"To"** list:

| Send | Expected |
|---|---|
| `hello` | 3 language buttons |
| tap **ગુજરાતી** | Gujarati welcome message |
| `કપાસમાં સફેદ માખી આવી છે, શું કરું?` | Gujarati text answer |
| a Hindi voice note | Hindi voice-note answer |
| a photo of a leaf | description + advice |
| `ભાષા` | language buttons again |

✅ **Check:** each message shows `POST /webhook 200 OK` in the ngrok terminal, and the bot replies within a few seconds.

**See the conversations:** open http://localhost:8000/admin/chats with the header `X-Admin-Key: <your ADMIN_API_KEY>`. For example:

```bash
curl.exe http://localhost:8000/admin/chats -H "X-Admin-Key: YOUR_ADMIN_API_KEY"
```
(Mac/Linux: use `curl` instead of `curl.exe`.)

🎉 If you get replies, you're done with local setup!

---

## 10. Check your setup

When the bot doesn't reply, run these checks **in order**. The first one that fails is your problem.
Replace `TOKEN`, `PHONE_ID`, `WABA_ID`, `APP_ID` and `APP_SECRET` with your values. On Windows, use `curl.exe`.

**1. Is the server healthy?**
```bash
curl http://localhost:8000/health
```
Expect `{"ok":true}`.

**2. Is the access token valid?**
```bash
curl "https://graph.facebook.com/v23.0/PHONE_ID?fields=display_phone_number,verified_name" -H "Authorization: Bearer TOKEN"
```
Expect your bot's phone number. `Invalid OAuth access token` (error 190) means the token is wrong or expired.

**3. Is your app linked to the WhatsApp account?**
```bash
curl "https://graph.facebook.com/v23.0/WABA_ID/subscribed_apps" -H "Authorization: Bearer TOKEN"
```
**Your app's name must be in the list.** If it isn't, do [8.3](#83-link-your-app-to-your-whatsapp-business-account-easy-to-miss).

**4. Is the webhook URL right, and is `messages` subscribed?**
Your `APP_ID` is at the top of your app dashboard.
```bash
curl "https://graph.facebook.com/v23.0/APP_ID/subscriptions" -H "Authorization: Bearer APP_ID|APP_SECRET"
```
Expect `callback_url` = your current ngrok URL + `/webhook`, and `messages` in `fields`.

**5. Does Meta send anything?**
Send a message from your phone and watch the ngrok terminal (or http://127.0.0.1:4040):
- **No `POST /webhook` at all:** the problem is on Meta's side (checks 3–4, or your phone isn't in the "To" list).
- **`POST /webhook 403`:** `WA_APP_SECRET` is wrong.
- **`POST /webhook 200` but no reply:** read the errors in the server terminal (Terminal 1).

---

## 11. Troubleshooting

| Problem | Cause / fix |
|---|---|
| Meta says **"callback URL could not be validated"** | Server or ngrok not running; URL missing `/webhook`; `WA_VERIFY_TOKEN` differs from what you typed in Meta; you changed `.env` without restarting the server |
| ngrok shows only `GET /webhook`, **never `POST`** | App not linked to the WhatsApp account ([8.3](#83-link-your-app-to-your-whatsapp-business-account-easy-to-miss)); `messages` field not subscribed ([8.2](#82-subscribe-to-messages)); your phone isn't in the "To" list |
| `POST /webhook 403` | `WA_APP_SECRET` is wrong |
| `/health` shows `"redis":"unreachable"` | Docker Desktop not open, or container stopped: `docker start krishi-redis` |
| Upstash Redis **times out** from your laptop | Your network blocks port 6379. Use local Docker Redis ([5.3](#53-redis-chat-memory-daily-limits-logs)) |
| Error **190 / 401** "Invalid OAuth access token" | Token wrong, expired (24-hour token) or copied incompletely. It must start with `EAA` |
| Error **131030** "recipient not in allowed list" | Add your phone to the "To" list in API Setup |
| Error **131047** / no reply after a day | 24-hour window closed: send a new message from your phone first |
| Changed `.env` but nothing changed | Stop the server (Ctrl+C) and start it again |
| ngrok URL changed | Update the Callback URL in Meta (8.1), or use your fixed free ngrok domain |
| **Two replies** to each message | Another app (e.g. an n8n workflow) is also linked to the same WhatsApp account and replying. Check with [check 3](#10-check-your-setup) and turn the other one off |
| Voice questions get "sorry, something went wrong" | ffmpeg not installed (`ffmpeg -version`), or `GEMINI_STT_MODEL` name wrong |
| Voice questions get a text answer | Gemini TTS failed (model, voice or language); look for `voice reply failed` in the logs |
| Voice reply shows as a file, not a voice note | Audio must be OGG/Opus mono; check ffmpeg is a full build |
| Bot always replies "માફ કરજો, અત્યારે થોડી તકલીફ છે…" and the log shows Gemini **401 `ACCESS_TOKEN_TYPE_UNSUPPORTED`** | `GEMINI_API_KEY` is not a Gemini API key. Create one at aistudio.google.com → **Get API key**. It starts with `AIza` and is 39 characters long. Then restart the server |
| Gemini **404 model not found** | Model name retired: check ai.google.dev/gemini-api/docs/models |
| Gemini **429** | Free-tier limits: enable billing |
| PowerShell: *"running scripts is disabled"* | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| PowerShell: `curl` gives strange errors | Use `curl.exe`. In PowerShell 5, `curl` is a different command |
| Replies stop after a while on Cloud Run | Deploy with `--min-instances 1 --no-cpu-throttling` |

---

## 12. Deploy online

Your laptop can't stay on 24/7, so for real use put the bot on a server.

### Option A: Railway (easiest)
1. Push the code to a **private** GitHub repo. Check that `.env` is **not** included.
2. railway.app → **New Project → Deploy from GitHub repo** → pick the repo. Railway finds the `Dockerfile` automatically (it also installs ffmpeg).
3. Redis: **+ New → Database → Redis**, then use its URL as `REDIS_URL`, or use Upstash.
4. Your service → **Variables → Raw Editor**: paste your `.env` contents and change `APP_ENV=production`.
5. **Settings → Networking → Generate Domain** gives you `https://your-bot.up.railway.app`.
6. Open `https://your-bot.up.railway.app/health` and check you see `{"ok":true}`.
7. In Meta, go to **WhatsApp → Configuration** and change the Callback URL to `https://your-bot.up.railway.app/webhook`, then **Verify and save**.

### Option B: Google Cloud Run (data stays in India)
```bash
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
gcloud run deploy krishi-sakhi --source . --region asia-south1 --allow-unauthenticated --min-instances 1 --no-cpu-throttling --memory 1Gi
```
- Add the variables in **Cloud Run → your service → Edit & deploy new revision → Variables & Secrets**. Put keys in **Secret Manager**.
- `--min-instances 1` and `--no-cpu-throttling` are **required**, because replies are generated in the background after Meta gets its answer.
- Use Upstash or Memorystore for Redis.
- Use the service URL + `/webhook` as the Meta Callback URL.

### After deploying
- Stop using ngrok, and make sure Meta points to the deployed URL.
- Send a test message from your phone.
- Set budget alerts in Google Cloud, Railway and Meta.

---

## 13. Go-live checklist

Before real farmers use the bot:

- [ ] **Meta business verification**: business.facebook.com → Settings → Security Centre → Start verification. Upload GST, registration, NGO/trust certificate or a utility bill. This takes 1 day to 2 weeks, so **start early**.
- [ ] **Real phone number** added in **WhatsApp → API Setup → Add phone number**:
  - It must not be on normal WhatsApp.
  - The display name must relate to your organisation.
  - Save the 6-digit PIN.
  - Update `WA_PHONE_NUMBER_ID` to the **new** number's ID.
- [ ] **Payment method** added in WhatsApp Manager → Payment settings.
- [ ] **Permanent System User token** in use (not the 24-hour token).
- [ ] **Privacy Policy URL** added in App settings → Basic; app switched from **Development** to **Live**.
- [ ] Webhook points to the **deployed URL** (not ngrok), `messages` subscribed, app linked to the WhatsApp account (8.3).
- [ ] Gemini billing enabled; budget alerts set.
- [ ] An agronomist has reviewed 30–50 real answers in Gujarati and Hindi.
- [ ] Voice tested with real village recordings (noise, accents, mixed languages).
- [ ] Farmers told what is stored and why.
- [ ] Farmers onboarded: save the number as "Krishi Sakhi", send "નમસ્તે" once, and a short demo of voice and photo.
- [ ] `ADMIN_API_KEY` changed from the default; `.env` not on GitHub.

---

## 14. Costs (approximate)

For 50 farmers × up to 50 messages/day, which is about 75,000 messages/month at full use:

| Item | Rough monthly cost |
|---|---|
| WhatsApp replies (from 1 Oct 2026, ~₹0.115 each after 1,000 free) | ₹8,500 (one reply per question) to ₹17,000 (voice + text) |
| Gemini Flash (answers) | depends on model and answer length; set a budget alert |
| Gemini voice (audio in + TTS audio out) | depends on how much farmers use voice |
| Railway / Cloud Run + Redis | ₹1,000 – ₹4,000 |

Testing with the Meta test number and the Gemini free tier costs nothing. Prices change often, so check each provider's pricing page before budgeting.

---

## 15. Project structure

```
Whatsapp-Chatbot/
  app/
    main.py        FastAPI app: /webhook, /health, background task entry
    config.py      reads .env
    handlers.py    message flow: text / voice / photo / language buttons
    whatsapp.py    talks to Meta: send, buttons, audio, media, signature check
    speech.py      Gemini voice ↔ text + ffmpeg
    brain.py       Gemini + system prompt
    lang.py        language detection + fixed messages (gu / hi / en)
    store.py       Redis: duplicates, daily limit, language, memory, logs
    admin.py       /admin/chats
    retry.py       retry helper
  tests/
    conftest.py    fakes (Meta, Gemini, Redis) + payload builders
    test_flow.py   end-to-end flow tests
  KRISHIMITRA_SYSTEM_PROMPT.md   detailed system prompt document
  Dockerfile       Python 3.12 + ffmpeg (used by Railway / Cloud Run)
  .env.example     template for your .env
  requirements.txt
  pytest.ini
  README.md
```

### Next improvements
1. **Knowledge base**: verified crop guides and KVK advisories (Postgres + pgvector) so answers are grounded in them.
2. **Farmer profile**: store village, crops and land size, and add them to the prompt.
3. **Weather and mandi prices**: Gemini function calls to a weather API and data.gov.in (Agmarknet).
4. **Proactive alerts**: weather or pest alerts using approved WhatsApp utility templates.
5. **Admin dashboard**: Streamlit or Retool to review chats and flag wrong answers.
