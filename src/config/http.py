HTML_MEDIA_TYPES = frozenset({"text/html", "application/xhtml+xml"})
ACCEPT_HEADER = ",".join(sorted(HTML_MEDIA_TYPES))
MAX_REDIRECTS = 10
HTML_SNIFF_BYTES = 1024

RETRYABLE_ERROR_TYPES = frozenset({"timeout", "network_error"})
RETRYABLE_STATUS_CODES = frozenset({429})
FIRST_SERVER_ERROR_STATUS = 500
BACKOFF_MULTIPLIER = 2
# Also the longest Retry-After honored; a server asking for more gets the URL given up.
MAX_BACKOFF_SECONDS = 30.0
