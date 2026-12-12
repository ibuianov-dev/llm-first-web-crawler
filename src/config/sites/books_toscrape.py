HOSTNAME = "books.toscrape.com"
EXTRACTION_METHOD = f"site:{HOSTNAME}"

PRODUCT_PAGE_SELECTOR = "article.product_page"
LISTING_CARD_SELECTOR = "article.product_pod"
LISTING_CONTAINER_SELECTOR = "div.page_inner section"

TITLE_SELECTOR = ".product_main h1"
PRICE_SELECTOR = ".price_color"
AVAILABILITY_SELECTOR = ".availability"
RATING_SELECTOR = ".product_main .star-rating"
DESCRIPTION_HEADING_SELECTOR = "#product_description"
IMAGE_SELECTOR = "#product_gallery img"
BREADCRUMB_LINK_SELECTOR = "ul.breadcrumb li a"
PRODUCT_INFO_ROW_SELECTOR = "table tr"

PRODUCT_INFO_UPC = "UPC"
PRODUCT_INFO_PRICE_INCL_TAX = "Price (incl. tax)"
PRODUCT_INFO_AVAILABILITY = "Availability"
PRODUCT_INFO_REVIEW_COUNT = "Number of reviews"

MIN_BREADCRUMBS_WITH_CATEGORY = 3
# About 220 books carry one of these instead of a real category.
PLACEHOLDER_CATEGORIES = frozenset({"Default", "Add a comment"})
IN_STOCK_PREFIX = "in stock"
DESCRIPTION_MORE_LINK_PATTERN = r"\s*\.\.\.more$"

RATING_CLASS_WORDS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}
CURRENCY_SYMBOLS = {"£": "GBP", "$": "USD", "€": "EUR"}
