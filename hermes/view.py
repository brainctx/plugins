"""What goes above the text get_started lays out itself."""

CAP_BYTES = 12000


def get_started_call(domain: str, agent: str) -> str:
    return f"get_started({{ domain: '{domain}', agent: '{agent}' }})"


def header(domain: str, agent: str) -> str:
    return (f"brainctx memory for space '{domain}': this is the result of {get_started_call(domain, agent)}, "
            "already called for you at session start, so do not call it again this session unless you need fresh state. "
            "The rules below are binding; follow them before acting.")


def room(domain: str, agent: str) -> int:
    """The bytes left for get_started's text under the header and its newline."""
    return CAP_BYTES - len(header(domain, agent).encode("utf-8")) - 1
