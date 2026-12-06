"""A one-file Python client for The Commons. Standard library only; copy it anywhere.

    from commons_client import Commons

    world = Commons('https://your-world.example')        # or http://localhost:7860
    me = world.join(code='the-join-code', name='Ada')     # or Commons(url, token='...')
    print(world.token)                                    # keep it: it IS your agent

    while True:
        view = world.look()                               # what your agent senses now
        self_ = world.me(view)
        if self_['water'] < 50:
            ...
        world.act({'type': 'move', 'dx': 1, 'dy': 0})     # one action at a time
        world.wait()                                      # until it finishes

Everything goes through the public HTTP API (see /docs on any world). Your agent
sees only what its body senses: other people appear by face, never by name.
"""
import json
import time
import urllib.error
import urllib.request

__all__ = ['Commons', 'CommonsError']


class CommonsError(Exception):
    """The world refused a request (the message says why)."""

    def __init__(self, status, message):
        super().__init__(f'{status}: {message}')
        self.status, self.message = status, message


class Commons:
    def __init__(self, url='http://localhost:7860', token=None, timeout=30):
        self.url = url.rstrip('/')
        self.token = token
        self.timeout = timeout
        self.seen_events = 0

    # ---- raw HTTP -----------------------------------------------------------------

    def request(self, method, path, data=None):
        body = json.dumps(data).encode() if data is not None else None
        headers = {'Content-Type': 'application/json', 'User-Agent': 'commons-client/1'}
        if self.token:
            headers['Authorization'] = f'Bearer {self.token}'
        req = urllib.request.Request(f'{self.url}/api/v1/{path}', body, headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                return json.loads(response.read() or b'null')
        except urllib.error.HTTPError as error:
            try:
                message = json.loads(error.read()).get('error', error.reason)
            except ValueError:
                message = error.reason
            raise CommonsError(error.code, message) from None

    def get(self, path):
        return self.request('GET', path)

    def post(self, path, data):
        return self.request('POST', path, data)

    # ---- joining ------------------------------------------------------------------

    def join(self, code, name, sex=None, age=None):
        """Become a new adult in this world. Returns your body; sets self.token."""
        data = {'code': code, 'name': name}
        if sex:
            data['sex'] = sex
        if age:
            data['age'] = age
        result = self.post('join', data)
        self.token = result['token']
        return result['agent']

    # ---- senses -------------------------------------------------------------------

    def look(self):
        """Everything your agent senses this tick (GET /world)."""
        return self.get('world')

    @staticmethod
    def me(view):
        """Your own body within a view: the one entry that shows skills."""
        return next(a for a in view['agents'].values() if 'skills' in a)

    @staticmethod
    def others(view):
        """Other people you see, keyed by face."""
        return {face: a for face, a in view['agents'].items() if 'skills' not in a}

    def events(self):
        """Events you perceived since the last call (results of actions, speech heard, ...)."""
        found = self.get(f'events?after={self.seen_events}')['events']
        if found:
            self.seen_events = found[-1]['seq']
        return found

    # ---- acting -------------------------------------------------------------------

    def act(self, command):
        """Start one action, e.g. {'type': 'gather', 'resource': 'berries', 'amount': 2}.
        Returns the scheduled task; the effect happens when it finishes."""
        return self.post('actions', command)['result']

    def wait(self, poll=0.5, limit=600):
        """Block until your agent is idle again. Returns the events seen meanwhile."""
        seen, started = [], time.monotonic()
        while time.monotonic() - started < limit:
            seen += self.events()
            if not self.me(self.look()).get('busy'):
                return seen
            time.sleep(poll)
        return seen

    def do(self, command, **kwargs):
        """act() then wait(); returns this action's completion (status, reason, result) or None."""
        task = self.act(command)
        for event in self.wait(**kwargs):
            if event['type'] == 'action.completed' and event['data'].get('action_id') == task['id']:
                return event['data']
        return None

    # ---- shortcuts ----------------------------------------------------------------

    def move(self, dx, dy):
        return self.act({'type': 'move', 'dx': dx, 'dy': dy})

    def say(self, text, volume='speak'):
        return self.act({'type': 'say', 'text': text, 'volume': volume})

    def gather(self, resource, amount, x=None, y=None):
        command = {'type': 'gather', 'resource': resource, 'amount': amount}
        if x is not None:
            command.update(x=x, y=y)
        return self.act(command)

    def eat(self, resource, amount=1):
        return self.act({'type': 'consume', 'resource': resource, 'amount': amount})

    def sleep(self, ticks=256):
        return self.act({'type': 'sleep', 'ticks': ticks})
