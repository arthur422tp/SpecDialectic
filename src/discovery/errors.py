"""Errors with messages intended for the user interface."""


class UserInputError(ValueError):
    """An explicitly authored validation message safe to return to a client."""
