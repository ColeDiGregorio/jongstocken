"""Errors services raise for the caller to show. Each has a short code and a message
(RULES.md: errors are JSON with `code` and `message`). The api layer maps the kind to an
HTTP status; services know nothing about HTTP."""


class ServiceError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class NotFoundError(ServiceError):
    """The thing asked for doesn't exist (404)."""


class NotAllowedError(ServiceError):
    """The caller may not do this (403)."""


class ConflictError(ServiceError):
    """Not possible in the current state: locked, taken (409)."""


class InvalidInputError(ServiceError):
    """The input itself is refused: not an allowed ticker (422)."""


class UnavailableError(ServiceError):
    """An outside data source is off, busy or failing, and nothing is cached (503)."""
