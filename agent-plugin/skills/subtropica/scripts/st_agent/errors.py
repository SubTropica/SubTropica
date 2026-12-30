"""Errors of the plugin core."""


class RequestError(Exception):
    """A request that the core refuses.

    Parameters
    ----------
    code : str
        A short machine-readable reason, for example ``"bad_character"``.
    message : str
        One sentence for the agent that says what to change.
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    def as_dict(self) -> dict:
        return {"error": self.code, "message": self.message}
