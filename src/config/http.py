HTML_MEDIA_TYPES = frozenset({"text/html", "application/xhtml+xml"})
ACCEPT_HEADER = ",".join(sorted(HTML_MEDIA_TYPES))
FOLLOW_REDIRECTS = True

RETRYABLE_ERROR_TYPES = frozenset({"timeout", "network_error"})
RETRYABLE_STATUS_CODES = frozenset({429})
FIRST_SERVER_ERROR_STATUS = 500
BACKOFF_MULTIPLIER = 2
MAX_BACKOFF_SECONDS = 30.0
