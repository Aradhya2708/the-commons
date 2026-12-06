"""Start a local experiment with an automatically generated researcher token.

    python run.py                      engine only (headless): the normal way
    python run.py --ui web             engine plus the web UI (watch, play, god) on port 8080
    python run.py --ui console         engine plus the debugging console
    python run.py --no-record          do not store frames for replay

A UI can also be started later, or stopped, without touching the engine:
    python -m clients web
"""
import os
import secrets
import sys
from commons.app import server

if __name__ == '__main__':
    p = server.parser()
    p.add_argument('--ui', choices=['web', 'console'], help='also serve a user interface')
    p.add_argument('--ui-port', type=int, default=8080)
    args = p.parse_args()
    os.environ.setdefault('COMMONS_ADMIN_TOKEN', secrets.token_urlsafe(24))
    running = server.start(args)
    engine = f'http://{args.host}:{args.port}'
    if args.ui:
        import clients.__main__ as clients
        clients.start(args.ui, engine, args.host, args.ui_port)
    print('\nResearcher token (paste into a UI, or send as "Authorization: Bearer <token>"):', flush=True)
    print(os.environ['COMMONS_ADMIN_TOKEN'], flush=True)
    print('\nKeep this terminal open. Press Ctrl+C to stop.\n', flush=True)
    server.serve(*running)
