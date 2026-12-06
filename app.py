"""Hugging Face Spaces entry point (Gradio SDK on ZeroGPU, the free tier).

Free Hugging Face accounts can no longer host Docker or CPU Spaces, only
ZeroGPU Gradio Spaces. So this file starts the ordinary host (serve.py) on an
internal port and puts a thin Gradio server in front of it that passes every
request through unchanged, streaming included. No GPU is ever used: ZeroGPU
only requires one GPU function to exist, so there is an empty one.

Anywhere else, run `python serve.py` (or the Dockerfile) instead.
"""
import os
import threading
import time
import urllib.request
from pathlib import Path

import spaces                       # must come first on ZeroGPU
import httpx
from fastapi import Request
from fastapi.responses import Response, StreamingResponse
from gradio import Server
from starlette.background import BackgroundTask

INTERNAL = 7861
os.environ['PORT'] = str(INTERNAL)
os.environ['HOST'] = '127.0.0.1'
os.environ.setdefault('COMMONS_DB', str(Path(__file__).parent / 'data' / 'world.sqlite3'))

import serve                        # noqa: E402  (reads the settings above)

threading.Thread(target=serve.main, name='commons', daemon=True).start()
for _ in range(100):                # wait until the world answers
    try:
        urllib.request.urlopen(f'http://127.0.0.1:{INTERNAL}/api/v1/health', timeout=1)
        break
    except OSError:
        time.sleep(0.2)


@spaces.GPU(duration=1)
def _unused():
    """Never called: ZeroGPU needs one GPU function to exist."""
    return None


HOP = {'connection', 'keep-alive', 'transfer-encoding', 'te', 'trailer', 'upgrade',
       'proxy-authorization', 'proxy-authenticate', 'content-length'}
app = Server(title='The Commons', docs_url=None, redoc_url=None, openapi_url=None)
client = httpx.AsyncClient(base_url=f'http://127.0.0.1:{INTERNAL}', timeout=None)


@app.middleware('http')
async def passthrough(request: Request, call_next):
    if request.url.path.startswith('/gradio_api'):          # Gradio's own plumbing
        return await call_next(request)
    headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP}
    if 'x-forwarded-for' not in headers and request.client:
        headers['x-forwarded-for'] = request.client.host
    url = request.url.path + (f'?{request.url.query}' if request.url.query else '')
    head = request.method == 'HEAD'                          # serve.py answers GET; HEAD gets its headers
    upstream = await client.send(client.build_request('GET' if head else request.method, url, headers=headers,
                                                      content=await request.body()), stream=True)
    reply = {k: v for k, v in upstream.headers.items() if k.lower() not in HOP}
    if head:
        await upstream.aclose()
        return Response(status_code=upstream.status_code, headers=reply)
    return StreamingResponse(upstream.aiter_raw(), status_code=upstream.status_code, headers=reply,
                             background=BackgroundTask(upstream.aclose))


demo = app                          # the Spaces runtime looks for `demo`
if __name__ == '__main__':
    demo.launch(ssr_mode=False)
