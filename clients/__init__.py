"""Optional user interfaces for The Commons. None of this is part of the engine.

Each client is a folder of static files that talks to a running engine over its
HTTP API. Start one only when you want to look:

    python -m clients web         # the web UI: watch, replay, play god, or play a person
    python -m clients console     # the debugging console (admit agents, act by hand)

Options: --engine http://127.0.0.1:8000 (where the engine runs), --port 8080.
"""
