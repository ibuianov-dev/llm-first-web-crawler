import string

ALLOWED_SCHEMES = ("http", "https")
DEFAULT_PORTS = {"http": 80, "https": 443}
TRACKING_PARAM_PREFIXES = ("utm_",)
TRACKING_PARAMS = frozenset({"fbclid", "gclid", "mc_cid", "mc_eid"})
SESSION_PARAMS = frozenset({"jsessionid", "phpsessid", "aspsessionid", "sessionid"})
SESSION_PATH_PARAMETER_PATTERN = r";jsessionid=[^/]*"
INDEX_FILENAMES = ("index.html", "index.htm")

PERCENT_ESCAPE_PATTERN = r"%[0-9A-Fa-f]{2}"
UNRESERVED_CHARACTERS = frozenset(string.ascii_letters + string.digits + "-._~")
PATH_SAFE_CHARACTERS = "/:@!$&'()*+,;=%"
HOST_ENCODING = "idna"

NON_HTML_EXTENSIONS = frozenset(
    {
        ".css",
        ".js",
        ".json",
        ".xml",
        ".rss",
        ".atom",
        ".txt",
        ".csv",
        ".jpg",
        ".jpeg",
        ".png",
        ".gif",
        ".webp",
        ".svg",
        ".ico",
        ".bmp",
        ".pdf",
        ".doc",
        ".docx",
        ".xls",
        ".xlsx",
        ".ppt",
        ".pptx",
        ".zip",
        ".gz",
        ".tar",
        ".rar",
        ".7z",
        ".mp3",
        ".mp4",
        ".wav",
        ".avi",
        ".mov",
        ".webm",
        ".woff",
        ".woff2",
        ".ttf",
        ".eot",
    }
)
NON_CONTENT_PATH_SEGMENTS = frozenset(
    {
        "login",
        "logout",
        "signin",
        "sign-in",
        "signup",
        "sign-up",
        "register",
        "account",
        "accounts",
        "profile",
        "password",
        "cart",
        "basket",
        "checkout",
        "search",
    }
)
SEARCH_QUERY_PARAMS = frozenset({"q", "query", "search", "s"})
