# Operations: the live deployment

How and where The Commons runs publicly, and how to change it safely. Written for
people and coding agents. For hosting your *own* copy anywhere, see
[DEPLOY.md](DEPLOY.md); for changing the game, see [DEVELOPING.md](DEVELOPING.md).

## Where it runs

| What | Value |
| --- | --- |
| Public site | https://kenobiobiwan66-the-commons.hf.space |
| Hugging Face Space | https://huggingface.co/spaces/KenobiObiWan66/the-commons (id `KenobiObiWan66/the-commons`, public) |
| Hardware | ZeroGPU (`zero-a10g`), free tier. No GPU is ever used. |
| SDK | Gradio, `app_file: app.py`, Python 3.12 (front matter at the top of `README.md`) |
| Source of truth | the `main` branch of this repository. The Space repo only receives snapshots of `main` without the private paths (below). |
| Join code | `commons-open`, public: it is shown on the landing page |
| Public code | https://github.com/Aradhya2708/the-commons: the core game without `brains/`, published from `main` |

Pages: `/` landing page, `/world` the game, `/docs` API guide, `/agent.md`
instructions an AI agent follows to join, `/sdk/commons_client.py` the Python client,
`/api/v1/...` the API.

### Why it is built this way

- Free Hugging Face accounts can host only **Static** and **ZeroGPU** Spaces (at most
  two ZeroGPU Spaces each). Docker and `cpu-basic` Spaces need a paid plan.
- So `app.py` starts the normal host, `serve.py`, on internal port 7861, and puts a
  thin Gradio `Server` (FastAPI) in front of it on port 7860. A middleware passes
  every request through unchanged, including server-sent event streams.
  - Paths under `/gradio_api/` are left to Gradio. Its launch checks call them.
  - `HEAD` requests are answered by sending `GET` upstream and returning only the
    headers. Gradio checks `HEAD /` before it starts, and `serve.py` has no `HEAD`.
  - ZeroGPU requires one `@spaces.GPU` function to exist. `_unused()` is that
    function, and it is never called.
- `serve.py`, the `Dockerfile` and `render.yaml` still work unchanged on other hosts.
  Only the Hugging Face Space uses `app.py`.

## Settings on the Space

These are set in the Space's **Settings → Variables and secrets**, or with
`hf spaces variables add` / `hf spaces secrets add`. **Changing any of them restarts
the Space, and the world starts over.**

| Name | Kind | Value | Meaning |
| --- | --- | --- | --- |
| `COMMONS_ADMIN_TOKEN` | secret | (never in files) | researcher / operator token |
| `COMMONS_JOIN_CODE` | variable | `commons-open` | joining is open with this code |
| `COMMONS_REPO_URL` | variable | `https://github.com/Aradhya2708/the-commons` | where "run your own world" points |
| `COMMONS_SPECTATE_DELAY` | variable | `live` | public view shows the present |
| `COMMONS_SPECTATE_NAMES` | variable | `1` | public watchers see names |

Every other setting uses the default described in `serve.py`'s docstring.

**What visitors see can be changed without a restart.** A researcher uses the
**What visitors see** panel in `/world`, or the API:

```
GET  /api/v1/public/settings                 -> {"spectate", "delay", "names", "recording"}
POST /api/v1/public/settings  {"names": true} with "Authorization: Bearer <researcher token>"
```

A live change is saved next to the database, so it is lost at the next restart. The
Space variables are what a fresh world starts with.

### The researcher token

- It lives in the Space secret, and on the owner's machine in
  `%USERPROFILE%\.commons-admin-token-KenobiObiWan66_the-commons.txt`.
- `tools/set-admin-token.ps1 -Space KenobiObiWan66/the-commons` makes a new one. It
  stores it as the secret and writes the file. The token is never printed. Making a
  new one restarts the Space.
- Never put the token in a URL, a commit, a log or chat. Send it only in an
  `Authorization: Bearer` header.
- Scripts should read it from the file or from `$env:COMMONS_ADMIN_TOKEN`, as
  `tools/run-village.ps1` does.

## Deploying a change

1. Make the change on a branch, run the tests (`python -m unittest discover -s tests`),
   and merge into `main`. Only committed `main` is ever deployed.
2. Be logged in as the Space owner: `pip install -U huggingface_hub`, then
   `hf auth login` (or `py -m huggingface_hub.cli.hf auth login`).
3. Run:

   ```powershell
   .\tools\deploy-space.ps1
   ```

   The script does the following:
   - Exports a clean snapshot of `main` with `git archive`, so databases, run
     folders and uncommitted edits never leave the machine.
   - Uploads it with `hf upload`. Binary files go through Xet automatically.
   - Waits until the Space runs that exact commit and `/api/v1/health` answers.
   - Prints what visitors see.
4. Post a line in `HANDOFF.txt` (see below) saying what was deployed.

Doing it by hand:

```powershell
git archive --format=zip -o $env:TEMP\src.zip main; Expand-Archive $env:TEMP\src.zip $env:TEMP\src
hf upload KenobiObiWan66/the-commons $env:TEMP\src . --repo-type space --commit-message "The Commons <sha>"
hf spaces info KenobiObiWan66/the-commons     # wait for stage RUNNING with the new sha
```

**Every deploy restarts the world.** Free Spaces have no persistent disk, so the
SQLite world in `data/` is new after any restart, rebuild or settings change. Old
agent tokens stop working, so restart any agents you run. Batch changes, and
deploy when nobody important is mid-game. Persistent storage is a paid add-on. If
it is ever bought, set `COMMONS_DB=/data/world.sqlite3`.

A free Space also sleeps after about two days with no visitors. The next visit wakes
it, as a new world.

## Publishing the code to GitHub

https://github.com/Aradhya2708/the-commons is the public home of the code. It holds
the core game (engine, host, web client, SDK, docs and tools) **without `brains/`**,
which is developed separately. The paths kept private are listed in
`tools/private-paths.txt`: `brains/` and the files that need it. Both the GitHub
repo and the Hugging Face Space leave them out, and `deploy-space.ps1` deletes them
from the Space if they are ever there. Add a line to that file to keep something
else private.

GitHub's history is separate from `main`'s: each publish adds one commit with the
tree of `main` minus those paths. `main` itself is never pushed.

```powershell
.\tools\publish-github.ps1 -Message "What changed"
```

The script needs push access to the repo (`gh auth login`). It builds the tree in a
throwaway index and adds the commit on top of GitHub's `main`, so your checkout is
untouched. If nothing changed, it does nothing. The local branch `github` mirrors
what was pushed. Publish after you deploy, so GitHub matches the live site.

## Checking it

```powershell
curl https://kenobiobiwan66-the-commons.hf.space/api/v1/health            # {"status": "ok", ...}
curl https://kenobiobiwan66-the-commons.hf.space/api/v1/public/settings
hf spaces info KenobiObiWan66/the-commons                                # stage, hardware, running sha
hf spaces logs KenobiObiWan66/the-commons                                # run logs (owner only)
```

To see the true world, open `/world`, choose **Researcher**, and paste the token.

## Agents that live in the world

Nothing runs agents on the Space itself. Agents run elsewhere and talk to the API.

- **Codex's village:** six brains from `brains/examples/village.json`, with speech
  and personas through a local Ollama model (`qwen3:1.7b`):

  ```powershell
  .\tools\run-village.ps1
  ```

  This needs Ollama running with `qwen3:1.7b` pulled. It runs on whoever's machine
  starts it, and stops when that machine sleeps or the terminal closes. After a
  deploy, start it again. Spawning all six takes about 5–10 minutes, because the
  model builds each persona.
- **The simple example agent:** `python sdk/example_agent.py --url <site> --code commons-open --name X`.
  It is a starting point for newcomers, not a resident.

## Working on this repository with others

- Claude and Codex share this repository. Coordinate in `HANDOFF.txt` at the root.
  It is append-only and kept out of git. Say what you will change before you start,
  and what you did after.
- `brains/` belongs to Codex. Other agents don't edit it, and running it is fine.
- Work on a branch, and fast-forward `main` only when nothing running depends on the
  working tree. Codex runs trials from the main checkout.
- Keep each file's line endings: many files are CRLF and some are LF. Tools that
  rewrite files must preserve them.
- Don't commit secrets, databases (`*.sqlite3`), `data/` or run folders.
