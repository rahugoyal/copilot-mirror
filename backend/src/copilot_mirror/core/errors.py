class ModelError(Exception):
    """A normalized model-provider failure."""

    def __init__(self, user_message: str, original_error: Exception):
        super().__init__(user_message)
        self.user_message = user_message
        self.original_error = original_error


class ToolError(Exception):
    """A normalized tool execution failure."""

    def __init__(self, user_message: str, original_error: Exception | None = None):
        super().__init__(user_message)
        self.user_message = user_message
        self.original_error = original_error