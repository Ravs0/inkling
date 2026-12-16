# Inkling on the web

Your customers open a link and use Inkling. Nothing to install, no repository, nothing on their computer.

One server does everything:

- **The editor** (the page at your web address): type a contract and it tidies itself as you go. The instant fixes run in
  the browser; when a sentence ends, the server reads it with the full engine (dictionary, sentence parser, Harper
  grammar rules and the neural grammar model) and sends back the corrections.
- **Upload a contract**: a Word file (.docx), a PDF or a text file comes back corrected, with a summary of what
  changed and what to check before signing. PDFs are corrected in place, in their own fonts.
- **Redraft in legal language**, the deep review, drafting a contract from a conversation, and merging two drafts:
  these use Claude, through your Anthropic API key, which stays on the server.
- **Licence keys**: each customer signs in once with a key you give them. A demo mode lets anyone with the link try it.
- The desktop app's AI service (`/v1/ask`) is part of the same server, so the desktop app can point at it too.

## Put it online (about 20 minutes, once)

You need two accounts:

1. **Anthropic** (console.anthropic.com): create an API key under *API keys*. It starts with `sk-ant-`. Without it
   everything works except the Claude features, and the page says so.
2. **A host**: Render (easiest, all in the browser) or Fly.io (cheaper, uses a terminal). Pick one.

### Option A: Render

1. Create an account at render.com and connect your GitHub account.
2. Click **New +** then **Blueprint**, and pick this repository. Render reads `render.yaml` and sets up a web service
   called *inkling* with a 1 GB disk for the licence keys.
3. It asks for two settings:
   - `ANTHROPIC_API_KEY`: paste the key from step 1.
   - `ADMIN_PASSWORD`: make up a long password. You use it to create licence keys.
4. Click **Apply**. The first build is slow (it compiles the grammar engine and downloads and converts the grammar
   model); later deploys reuse most of it.
5. Open the address Render shows (like `https://inkling.onrender.com`). That is the link for customers.

The plan in `render.yaml` is *Standard* (2 GB of memory; see Render's pricing page): the server uses about 800 MB
once the grammar models are loaded, so the 512 MB plans are not enough. A persistent disk needs a paid plan.

### Option B: Fly.io

Install the `fly` command (fly.io/docs/flyctl/install), then from the repository folder:

```
fly auth signup                                  (or: fly auth login)
fly launch --copy-config --no-deploy             (keep the settings in fly.toml; change the app name if asked)
fly volumes create inkling_data --size 1 --region bom
fly secrets set ANTHROPIC_API_KEY=sk-ant-... ADMIN_PASSWORD=choose-a-long-password
fly deploy
```

The app runs in Mumbai (`bom`) with 2 GB of memory. Your link is `https://<app name>.fly.dev`.

### Your own domain

Both hosts let you add a domain like `app.inkling.in` under the service's *Settings > Custom domains*; they set up
HTTPS for you.

## The settings

| Setting | What it does |
| --- | --- |
| `ANTHROPIC_API_KEY` | Turns on the Claude features. Keep it secret; it is only ever on the server. |
| `DEMO_MODE` | `1`: anyone with the link can use Inkling without a key (good for investors and demo videos). Each visitor gets 25 Claude requests a day, and all demo visitors together 300 (`DEMO_AI_DAILY`). `0`: licence keys only. |
| `ADMIN_PASSWORD` | Turns on the `/admin` page where you create and revoke licence keys. Leave it empty to switch the page off. |
| `INKLING_DB` | Where licence keys are stored. The default, `/data/licences.db`, is on the persistent disk; leave it. |

## Licence keys

Open `https://<your address>/admin`, enter your admin password, type the customer's name and click **Create key**.
Send the key (it looks like `INK-3F9A1C-...`) to the customer: it is shown once, and only a fingerprint of it is
stored. The customer opens your link, pastes the key once, and stays signed in on that browser for 90 days.

Each key has a daily allowance of Claude requests (300 by default); the editor's corrections, uploads and legal
checks are not counted. **Revoke** signs the customer out at once.

The same keys work in the desktop app. If you prefer the command line (for example `fly ssh console`):

```
cd /app/server && python admin.py add "Priya Nair, Nair & Associates" --daily 300
python admin.py list
python admin.py revoke INK-...
```

## Run it on your own computer

From the repository folder, with Python 3.12 and the desktop requirements installed (see `desktop/requirements.txt`,
including the Harper module in `desktop/native/harper_py` and the model from `desktop/tools/fetch_gec_model.py`):

```
pip install -r cloud/requirements.txt
cd cloud
DEMO_MODE=1 ADMIN_PASSWORD=test uvicorn app:app --port 8080
```

Open http://localhost:8080. Add `ANTHROPIC_API_KEY=sk-ant-...` in front to try the Claude features.

With Docker instead (from the repository folder):

```
docker build -f cloud/Dockerfile -t inkling .
docker run -p 8080:8080 -v inkling-data:/data -e DEMO_MODE=1 -e ADMIN_PASSWORD=test inkling
```

## Tests

```
pip install -r cloud/requirements-dev.txt
cd cloud
python -m pytest -q tests          # the API: proofreading, Word and PDF round trips, licences, demo mode, Claude stand-in
node tests/e2e.js shots/           # a real browser: sign in, type, redraft, upload, download; screenshots in shots/
```

Neither uses your Anthropic key: Claude is replaced by a stand-in (`tests/fake_claude.py` for the browser run).

## Good to know

- After a deploy or restart the grammar models take about 10–20 seconds to load. The page works straight away with
  the instant rules and shows "Full engine warming up" until they are ready.
- Contracts are processed in memory and in a temporary folder; corrected files are deleted after 30 minutes. Nothing
  is logged except the number of Claude requests and tokens per licence per day.
- Demo limits are kept in memory, so they reset when the server restarts.
- One server handles many people typing at once (sentences from different people share the model's work). If you
  outgrow it, give the service more CPUs before adding a second machine: the licence database is a file on one disk.
