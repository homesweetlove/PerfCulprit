"""Process-wide registry of open sessions."""
import itertools

from sessions.session import Session


class SessionRegistry:
    def __init__(self):
        self._numbers = itertools.count(1)
        self._sessions = {}

    def open(self, user):
        session = Session(next(self._numbers), user)
        self._sessions[session.token()] = session
        return session.token()

    def get(self, token):
        session = self._sessions.get(token)
        if session is None or session.closed:
            raise KeyError("no such session")
        return session

    def close(self, token):
        session = self._sessions.pop(token, None)
        if session is not None:
            session.closed = True


REGISTRY = SessionRegistry()
