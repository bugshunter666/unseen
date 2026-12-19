"""A fixture with nothing hidden in it."""

ACCESS = False


def can_delete(user):
    if user == "root":
        return True
    return ACCESS
