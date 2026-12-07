"""What a stopped run says about itself, in words a caller can match.

A run that ends because the provider needs attention (a key, a model, a
permission, a connection) or because one block would not come back whole
has not failed in the way a crash has: everything confirmed is saved and the
run can be taken up again. The loaders print one stable line saying which of
the two it was, and the GUI queue reads that line instead of guessing from a
traceback or an exit status.
"""

# The two states, and the line the GUI shows for each.
STATUS_PAUSED = "paused"
STATUS_INCOMPLETE = "incomplete"
STATUS_LABELS = {
    STATUS_PAUSED: "Pausado: reconecte ou ajuste o provedor",
    STATUS_INCOMPLETE: "Trecho incompleto",
}
# What is printed: machine-first, so a caller matches it without the label.
STATUS_PREFIX = "BBM_STATUS:"


def status_line(kind):
    return f"{STATUS_PREFIX} {kind} - {STATUS_LABELS[kind]}"


def parse_status_line(line):
    """`paused` / `incomplete` for a status line, else None."""
    text = (line or "").strip()
    if not text.startswith(STATUS_PREFIX):
        return None
    word = text[len(STATUS_PREFIX) :].strip().split(" ", 1)[0]
    return word if word in STATUS_LABELS else None


def _provider_errors():
    try:
        import openai

        return (
            openai.AuthenticationError,
            openai.PermissionDeniedError,
            openai.NotFoundError,
            openai.RateLimitError,
            openai.APIConnectionError,
            openai.APITimeoutError,
            openai.InternalServerError,
        )
    except Exception:  # openai is a dependency, but a status must never raise
        return ()


def classify_exception(error):
    """`paused`, `incomplete` or None for what stopped a translation run.

    Looks down the `__cause__` chain: the Markdown loader wraps whatever the
    translator raised in a generic exception.
    """
    from book_maker.translator.base_translator import IncompleteTranslation

    provider = _provider_errors()
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        if isinstance(error, IncompleteTranslation):
            return STATUS_INCOMPLETE
        if provider and isinstance(error, provider):
            return STATUS_PAUSED
        error = error.__cause__ or error.__context__
    return None
