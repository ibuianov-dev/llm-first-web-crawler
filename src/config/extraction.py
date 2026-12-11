HTML_PARSER = "lxml"

NOISE_TAGS = (
    "script",
    "style",
    "noscript",
    "template",
    "svg",
    "canvas",
    "iframe",
    "nav",
    "header",
    "footer",
    "aside",
    "form",
    "button",
    "input",
    "select",
    "textarea",
)

BOILERPLATE_CLASS_PREFIXES = (
    "breadcrumb",
    "pager",
    "pagination",
    "sidebar",
    "cookie",
    "banner",
    "advert",
    "promo",
    "newsletter",
    "share",
    "social",
    "related",
)

BLOCK_TAGS = (
    "address",
    "article",
    "blockquote",
    "dd",
    "div",
    "dl",
    "dt",
    "figcaption",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "hr",
    "li",
    "main",
    "ol",
    "p",
    "pre",
    "section",
    "table",
    "tr",
    "ul",
)
TABLE_CELL_TAGS = ("td", "th")

ZERO_WIDTH_CHARS = (
    "\N{ZERO WIDTH SPACE}"
    "\N{ZERO WIDTH NON-JOINER}"
    "\N{ZERO WIDTH JOINER}"
    "\N{ZERO WIDTH NO-BREAK SPACE}"
)

TEASER_PROBE_LENGTH = 40

MAIN_CONTAINER_SELECTORS = ("main", "[role=main]")
PAGINATION_SELECTOR = ".pager, .pagination"
TITLE_SITE_NAME_SEPARATOR = " | "
KEYWORDS_SEPARATOR = ","

METHOD_MAIN_ELEMENT = "main_element"
METHOD_SINGLE_ARTICLE = "single_article"
METHOD_CLEANED_BODY = "cleaned_body"
