from enum import Enum
from pathlib import Path

from src.etl.enums import Chain


class ShufersalPriceCategory(Enum):
    ALL = 0
    PRICES = 1
    PRICES_FULL = 2
    PROMOS = 3
    PROMOS_FULL = 4
    STORES = 5


SHUFERSAL_CHAIN_ID = "7290027600007"

# URL constants for the Shufersal data extraction
SHUFERSAL_BASE_URL = "https://prices.shufersal.co.il"
SHUFERSAL_CATEGORY_URL = f"{SHUFERSAL_BASE_URL}/FileObject/UpdateCategory"

# Download settings
PRICE_FULL_RAW_DATA_DIR = Path("data/raw/price_full")
STORES_RAW_BASE_DIR = Path("data/raw/stores")
PROMO_FULL_RAW_BASE_DIR = Path("data/raw/promo_full")
SHUFERSAL_PRICE_FULL_RAW_DATA_DIR = PRICE_FULL_RAW_DATA_DIR / Chain.SHUFERSAL.value
SHUFERSAL_STORES_RAW_DATA_DIR = STORES_RAW_BASE_DIR / Chain.SHUFERSAL.value
SHUFERSAL_PROMO_FULL_RAW_DATA_DIR = PROMO_FULL_RAW_BASE_DIR / Chain.SHUFERSAL.value
SKIP_EXISTING_DOWNLOADS = True
PRICE_FULL_FILE_GLOB = "*PriceFull*"
PRICE_FULL_FILE_LABEL = "PriceFull"
PRICE_FULL_FILENAME_PREFIX = "pricefull"
STORES_FILE_GLOB = "*Stores*"
STORES_FILE_LABEL = "Stores"
STORES_FILENAME_PREFIX = "stores"
PROMO_FULL_FILE_GLOB = "*PromoFull*"
PROMO_FULL_FILE_LABEL = "PromoFull"
PROMO_FULL_FILENAME_PREFIX = "promofull"
GZIP_EXTENSION = ".gz"
XML_EXTENSION = ".xml"
PRICE_FULL_FILENAME_MIN_PARTS = 5
STORES_FILENAME_MIN_PARTS = 4
PROMO_FULL_FILENAME_MIN_PARTS = 5
DOWNLOAD_CHUNK_SIZE_BYTES = 8192

# Shufersal HTTP
SHUFERSAL_PAGE_TIMEOUT_SECONDS = 30
SHUFERSAL_DOWNLOAD_TIMEOUT_SECONDS = 60
SHUFERSAL_DEFAULT_STORE_ID = 0
SHUFERSAL_PARAM_CATEGORY_ID = "catID"
SHUFERSAL_PARAM_STORE_ID = "storeId"
SHUFERSAL_PARAM_PAGE = "page"
HTML_PARSER = "html.parser"

# Rami Levy identification / FTP source (Cerberus published prices)
RAMI_LEVY_CHAIN_ID = "7290058140886"
RAMI_LEVY_UNSUPPORTED_STORE_ID = "039"
RAMI_LEVY_PRICE_FULL_RAW_DATA_DIR = PRICE_FULL_RAW_DATA_DIR / Chain.RAMI_LEVY.value
RAMI_LEVY_STORES_RAW_DATA_DIR = STORES_RAW_BASE_DIR / Chain.RAMI_LEVY.value
RAMI_LEVY_PROMO_FULL_RAW_DATA_DIR = PROMO_FULL_RAW_BASE_DIR / Chain.RAMI_LEVY.value
# Rami Levy publishes through the Cerberus "published prices" portal. Its FTP server
# (url.retail.publishedprices.co.il) only allows active mode, which cannot work from a
# Docker container, so the same files are fetched from the portal's HTTPS interface.
RAMI_LEVY_PORTAL_BASE_URL = "https://url.publishedprices.co.il"
RAMI_LEVY_PORTAL_LOGIN_PAGE_PATH = "/login"
RAMI_LEVY_PORTAL_LOGIN_PATH = "/login/user"
RAMI_LEVY_PORTAL_FILES_PAGE_PATH = "/file"
RAMI_LEVY_PORTAL_LIST_PATH = "/file/json/dir"
RAMI_LEVY_PORTAL_DOWNLOAD_PATH = "/file/d/{name}"
RAMI_LEVY_PORTAL_USERNAME = "RamiLevi"
RAMI_LEVY_PORTAL_PASSWORD = ""
RAMI_LEVY_PORTAL_TIMEOUT_SECONDS = 60
RAMI_LEVY_PORTAL_LIST_PAGE_SIZE = 100_000  # the listing is paged; one page holds every file
RAMI_LEVY_PORTAL_DOWNLOAD_CHUNK_BYTES = 1024 * 1024

# Saved category classifier (trained from the labels in the database, never in the image:
# the labels come from SuperCompare). On the home server this folder is a Docker volume.
CATEGORY_MODEL_DIR = Path("data/models/category_classifier")

# Open Food Facts / Open Beauty Facts: open product databases (ODbL), matched by barcode.
# Their official exports are single files meant for download, one request each.
OPEN_FOOD_FACTS_RAW_DATA_DIR = Path("data/raw/open_food_facts")
OPEN_FOOD_FACTS_EXPORT_URLS = {
    "openfoodfacts": "https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz",
    "openbeautyfacts": "https://static.openbeautyfacts.org/data/en.openbeautyfacts.org.products.csv.gz",
}
OPEN_FOOD_FACTS_USER_AGENT = "smart-grocery-platform/0.1 (personal price-comparison project)"
OPEN_FOOD_FACTS_TIMEOUT_SECONDS = 120
OPEN_FOOD_FACTS_DOWNLOAD_CHUNK_BYTES = 1024 * 1024

# Victory identification / HTTP API source (laibcatalog)
VICTORY_PRICE_FULL_RAW_DATA_DIR = PRICE_FULL_RAW_DATA_DIR / Chain.VICTORY.value
VICTORY_STORES_RAW_DATA_DIR = STORES_RAW_BASE_DIR / Chain.VICTORY.value
VICTORY_PROMO_FULL_RAW_DATA_DIR = PROMO_FULL_RAW_BASE_DIR / Chain.VICTORY.value
VICTORY_BASE_URL = "https://laibcatalog.co.il"
VICTORY_CHAIN_ID = "7290696200003"
VICTORY_FILES_API_PATH = "/webapi/api/getfiles"
VICTORY_DOWNLOAD_PATH_PREFIX = "/webapi"
VICTORY_API_TIMEOUT_SECONDS = 60
VICTORY_DOWNLOAD_TIMEOUT_SECONDS = 120
VICTORY_EDI_PARAM = "edi"
VICTORY_FILE_TYPE_KEY = "fileType"
VICTORY_FILE_DATE_KEY = "fileDate"
VICTORY_FILE_NAME_KEY = "fileName"
VICTORY_BRANCH_NUMBER_KEY = "branchNumber"
VICTORY_PRICE_FULL_FILE_TYPE = "pricefull"
VICTORY_STORES_FILE_TYPE = "stores"
VICTORY_PROMO_FULL_FILE_TYPE = "promofull"
