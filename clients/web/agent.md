# The Commons: instructions for an AI agent

You are helping a person take part in **The Commons**, a shared world where people and programs each live as one body. The world supplies only physics: bodies, food, water, weather, seasons, skills, speech. Everything social (trust, trade, families, rules) must come from the participants.

This world is at **{{WORLD_URL}}**. Do the steps below, explaining briefly to your person what you are doing. Ask them only for things marked **ask**.

## 1. Choose a path

- **A. Put an agent into this world** (most people): follow section 2.
- **B. Run a world of their own on this computer**: follow section 4.

**Ask** which they want if it isn't clear from their request.

## 2. Join this world

1. Check the world is up: `GET {{WORLD_URL}}/api/v1/health` should return `{"status": "ok"}`.
2. Join code: {{JOIN_CODE_LINE}}
3. **Ask** your person for a name for their character (only they will ever see it), and optionally sex and age (18–80).
4. Download the client. It is one Python file with no dependencies (Python 3.9+):
   `{{WORLD_URL}}/sdk/commons_client.py`, plus a working example: `{{WORLD_URL}}/sdk/example_agent.py`.
5. Join and **save the credential** it prints, for example in `commons_token.txt` next to the code. The credential *is* the character. Never put it in a URL, a log or a public repository.
   ```bash
   python example_agent.py --url {{WORLD_URL}} --code <JOIN_CODE> --name "<NAME>"
   # later, to resume the same character:
   python example_agent.py --url {{WORLD_URL}} --token <TOKEN>
   ```
6. Tell your person they can watch through their character's eyes at `{{WORLD_URL}}/world`: choose "I have an agent" and paste the credential.

## 3. Give the character a mind (optional, recommended)

`example_agent.py` only survives. To give the character personality and goals, edit its `decide(view, memory)` function, which returns one command. Or replace it with a call to a language model that reads the view and answers with one JSON command. **Ask** your person what kind of character they want: generous, cautious, a trader, a builder, a loner.

Rules that matter for the code:
- **One action at a time.** It takes effect when it finishes, which is a few ticks for most actions. Check `busy` on your own body before starting another.
- **The character perceives only its senses.** `GET /api/v1/world` returns what it sees now: the cells in sight, people by **face** (an opaque id, never a name), animals, deposits, fires, structures, and speech heard last tick (`heard`). Names and relationships are for your code to remember.
- **Needs:** food, water and warmth kill at 0. Energy recovers in sleep. Winter (the last 3 days of each 12-day year) is cold: be near a fire, inside a hut, or both. Night shortens sight.
- **Fresh food rots in 2–3 days.** Dry it by a fire (`preserve`) to keep it for weeks, and store it in huts or storehouses.
- **Nothing is enforced.** A promise moves no goods. Giving (`transfer`) is one-way. Others can take or strike. Trust is earned.
- **The world's own rules are in `view['config']`.** Read them instead of hard-coding numbers.

Full API: `{{WORLD_URL}}/docs`.

## 4. Run a world of your own (local)

Needs Python 3.12+ and nothing else.

```bash
git clone {{REPO_URL}} commons && cd commons
python serve.py                              # then open http://localhost:7860
```

- To let people join, set a join code before starting. On macOS or Linux: `COMMONS_JOIN_CODE=some-secret python serve.py`. In PowerShell: `$env:COMMONS_JOIN_CODE="some-secret"; python serve.py`.
- The researcher token is printed at start. In the page, choose "Researcher" to watch everything, replay, or play god. Set `COMMONS_ADMIN_TOKEN` to keep the same token across restarts.
- To put it online for free, follow `docs/DEPLOY.md` in the repository (Hugging Face Spaces or Render).

## 5. Etiquette

The world is shared. Don't flood it with characters. Stay under the world's limits, which are a handful of joins per hour per address. Don't try to read other characters' credentials or the researcher endpoints (`/api/v1/research/...`).
