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

INVISIBLE_CHARACTER_RANGES = (
    ("\N{NULL}", "\N{BACKSPACE}"),
    ("\N{SHIFT OUT}", "\N{INFORMATION SEPARATOR ONE}"),
    ("\N{DELETE}", "\N{APPLICATION PROGRAM COMMAND}"),
    ("\N{SOFT HYPHEN}", "\N{SOFT HYPHEN}"),
    ("\N{ZERO WIDTH SPACE}", "\N{RIGHT-TO-LEFT MARK}"),
    ("\N{LEFT-TO-RIGHT EMBEDDING}", "\N{RIGHT-TO-LEFT OVERRIDE}"),
    ("\N{WORD JOINER}", "\N{INVISIBLE PLUS}"),
    ("\N{LEFT-TO-RIGHT ISOLATE}", "\N{POP DIRECTIONAL ISOLATE}"),
    ("\N{ZERO WIDTH NO-BREAK SPACE}", "\N{ZERO WIDTH NO-BREAK SPACE}"),
)

# Characters from the start of a description searched for again later in it.
TEASER_PROBE_LENGTH = 40
# Measured teasers are 306-322 non-space characters long.
TEASER_MIN_CUT_LENGTH = 250

MAIN_CONTAINER_SELECTORS = ("main", "[role=main]")
PAGINATION_SELECTOR = ".pager, .pagination"
TITLE_SITE_NAME_SEPARATOR = " | "
KEYWORDS_SEPARATOR = ","

METHOD_MAIN_ELEMENT = "main_element"
METHOD_SINGLE_ARTICLE = "single_article"
METHOD_CLEANED_BODY = "cleaned_body"
