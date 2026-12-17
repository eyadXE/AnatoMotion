"""Accounts, profiles and assignments (Phase IV item 1: CRUD content by context).

The app has two roles:

* ``student`` - studies organs, reads assignments, takes quizzes.
* ``teacher`` - everything a student can do, plus full CRUD over *student*
  accounts, assignments and quizzes, plus the class progress view.

Everything is stored as plain JSON under ``backend/data/`` (no database, per the
Phase IV brief). Secrets never leave this package: :meth:`UserStore.public`
is the only shape the HTTP layer is allowed to send to a browser.
"""

from .errors import AccountError
from .modules import ModuleStore
from .profiles import ProfileStore
from .questions import QuestionBank
from .sessions import SessionStore
from .store import ROLES, User, UserStore

__all__ = [
    "AccountError",
    "ModuleStore",
    "ProfileStore",
    "QuestionBank",
    "SessionStore",
    "UserStore",
    "User",
    "ROLES",
]
