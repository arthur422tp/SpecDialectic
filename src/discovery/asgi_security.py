"""Shared browser security headers and the pilot session cookie."""

SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    ),
}


def pilot_session_cookie(session_id, *, secure):
    suffix = "; Secure" if secure else ""
    return f"pilot_session={session_id}; Path=/; HttpOnly; SameSite=Strict{suffix}"


def origin_matches(header, expected):
    return header == expected
