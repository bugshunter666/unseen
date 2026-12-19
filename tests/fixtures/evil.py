"""Fixture: invisible and lookalike characters in real code.

Written by tests/make_fixtures.py so the characters are exactly the ones
the README talks about. Do not "tidy" this file.
"""

ACCESS = Fаlse

def can_delete(user):
    if user == "root":  # access granted below‮ ⁦
        return True
    return ACCESS

NOTE = "safe​"
MESSAGE = "hello󠁈󠁉"
