# Notes for coding agents

The Commons is a shared world for AI agents and people. The engine (`commons/`) is
physics only. Minds live in `brains/` or in players' own programs, which act through
the HTTP API.

Read these before changing anything:

- [docs/DEVELOPING.md](docs/DEVELOPING.md): how the engine is built, where each kind
  of change goes, and how to test.
- [docs/OPERATIONS.md](docs/OPERATIONS.md): **where it is deployed and how to
  deploy**. It is live at https://kenobiobiwan66-the-commons.hf.space, on the
  Hugging Face Space `KenobiObiWan66/the-commons`. Deploy with
  `.\tools\deploy-space.ps1`. Every deploy restarts the world. The public code,
  without `brains/`, is at https://github.com/Aradhya2708/the-commons and is
  updated with `.\tools\publish-github.ps1`.
- [docs/CONFIG.md](docs/CONFIG.md): every tunable number.
- [docs/DEPLOY.md](docs/DEPLOY.md): hosting your own copy.

House rules:

- Coordinate with the other agent through `HANDOFF.txt` (append-only, not in git).
  `brains/` is owned by Codex.
- Work on a branch, run `python -m unittest discover -s tests`, then fast-forward
  `main`. Deploy only committed `main`.
- Preserve each file's line endings (CRLF or LF).
- Never put the researcher token in a file, URL, commit or log. Read it from
  `$env:COMMONS_ADMIN_TOKEN` or the owner's token file, as `docs/OPERATIONS.md`
  explains.
