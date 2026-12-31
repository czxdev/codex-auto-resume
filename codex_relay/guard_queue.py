"""One persistent continuation order across local and SSH guard workers."""
from contextlib import contextmanager

from desktop_guard.store import _exclusive, running, statuses
from .util import atomic_write_json, read_json


class GuardQueue:
    def __init__(self, root):
        self.root = root
        self.path = root / 'queue' / 'order.json'

    def read(self):
        if not self.path.exists():
            return {'mode': 'parallel', 'started': False, 'order': []}
        return read_json(self.path)

    @contextmanager
    def edit(self):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self.path.with_suffix('.lock').open('a+b') as lock:
            _exclusive(lock, wait=True)
            state = self.read()
            yield state
            atomic_write_json(self.path, state)

    def join(self, key):
        with self.edit() as state:
            if state['mode'] == 'parallel':
                return False
            if key not in state['order']:
                state['order'].append(key)
            return True

    def ready(self, key):
        state = self.read()
        return state['started'] and state['order'][:1] == [key]

    def finish(self, key):
        with self.edit() as state:
            state['order'].remove(key)
            if not state['order']:
                state['started'] = False

    def change(self, action, previous, index=None, target=None):
        with self.edit() as state:
            if previous != state:
                raise ValueError('队列已变化，请刷新后重试')
            order = state['order']
            if action in ('parallel', 'queue'):
                if order or any(m['processAlive'] for m in statuses(self.root)):
                    raise ValueError('切换模式前，请先停止所有监控并清空队列')
                state['mode'] = action
            elif action == 'start' and order:
                state['started'] = True
            elif action == 'move' and 0 <= index < len(order) and 0 <= target < len(order):
                if state['started'] and min(index, target) == 0:
                    raise ValueError('队列启动后，第一项不能移动')
                order.insert(target, order.pop(index))
            elif action == 'remove' and 0 <= index < len(order):
                host, thread = order[index]
                if running(self.root, thread, host):
                    raise ValueError('请先停止监控，再将会话移出队列')
                order.pop(index)
                if index == 0:
                    state['started'] = False
            else:
                raise ValueError('无法更新队列，请刷新后重试')
        return state
