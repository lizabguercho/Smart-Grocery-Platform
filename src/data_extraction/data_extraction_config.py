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
STORES_FULL_FILENAME_PREFIX = "storesfull"  # Hatzi Hinam names its Stores file StoresFull...
PROMO_FULL_FILE_GLOB = "*PromoFull*"
PROMO_FULL_FILE_LABEL = "PromoFull"
PROMO_FULL_FILENAME_PREFIX = "promofull"
GZIP_EXTENSION = ".gz"
XML_EXTENSION = ".xml"
# Snapshot file names come in two shapes:
# - long:  PriceFull<chain>-<sub-chain>-<store>-<YYYYMMDD>-<HHMMSS>.gz (Stores: no store part).
#   Victory's Stores packs the time into the date part (<YYYYMMDDHHMMSS>-<HHMMSS>).
# - short: PriceFull<chain>-<store>-<YYYYMMDDHHMM>.gz (Keshet Teamim, old Yochananof files).
# The *_MIN_PARTS values are for the long shape.
PRICE_FULL_FILENAME_MIN_PARTS = 5
STORES_FILENAME_MIN_PARTS = 4
PROMO_FULL_FILENAME_MIN_PARTS = 5
SHORT_SNAPSHOT_FILENAME_MIN_PARTS = 3
SHORT_SNAPSHOT_STAMP_DIGITS = 12  # YYYYMMDDHHMM
SNAPSHOT_DATE_DIGITS = 8  # YYYYMMDD
SHORT_SNAPSHOT_MISSING_SECONDS = "00"
DOWNLOAD_CHUNK_SIZE_BYTES = 8192
# A flat promotion (items directly under <Promotion>, no <Groups>) is stored as this one group.
FLAT_PROMOTION_GROUP_ID = "1"

# Shufersal HTTP
SHUFERSAL_PAGE_TIMEOUT_SECONDS = 30
SHUFERSAL_DOWNLOAD_TIMEOUT_SECONDS = 60
SHUFERSAL_DEFAULT_STORE_ID = 0
SHUFERSAL_PARAM_CATEGORY_ID = "catID"
SHUFERSAL_PARAM_STORE_ID = "storeId"
SHUFERSAL_PARAM_PAGE = "page"
HTML_PARSER = "html.parser"

# Cerberus "published prices" portal (Rami Levy, Yochananof, Osher Ad, Tiv Taam,
# Keshet Teamim). Its FTP server (url.retail.publishedprices.co.il) only allows active
# mode, which cannot work from a Docker container, so the same files are fetched from
# the portal's HTTPS interface. Each chain signs in with its own public username and
# an empty password.
CERBERUS_PORTAL_BASE_URL = "https://url.publishedprices.co.il"
CERBERUS_PORTAL_LOGIN_PAGE_PATH = "/login"
CERBERUS_PORTAL_LOGIN_PATH = "/login/user"
CERBERUS_PORTAL_FILES_PAGE_PATH = "/file"
CERBERUS_PORTAL_LIST_PATH = "/file/json/dir"
CERBERUS_PORTAL_DOWNLOAD_PATH = "/file/d/{name}"
CERBERUS_PORTAL_PASSWORD = ""
CERBERUS_PORTAL_TIMEOUT_SECONDS = 60
CERBERUS_PORTAL_LIST_PAGE_SIZE = 100_000  # the listing is paged; one page holds every file
CERBERUS_PORTAL_DOWNLOAD_CHUNK_BYTES = 1024 * 1024

RAMI_LEVY_CHAIN_ID = "7290058140886"
RAMI_LEVY_PORTAL_USERNAME = "RamiLevi"
RAMI_LEVY_UNSUPPORTED_STORE_ID = "039"
YOCHANANOF_CHAIN_ID = "7290803800003"
YOCHANANOF_PORTAL_USERNAME = "yohananof"
OSHER_AD_CHAIN_ID = "7290103152017"
OSHER_AD_PORTAL_USERNAME = "osherad"
TIV_TAAM_CHAIN_ID = "7290873255550"
TIV_TAAM_PORTAL_USERNAME = "TivTaam"
KESHET_TEAMIM_CHAIN_ID = "7290785400000"
KESHET_TEAMIM_PORTAL_USERNAME = "Keshet"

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

# Carrefour publishes on its own price site (a "PublishPrice" page). The file list of
# today's folder is written into the page's script; older folders cannot be listed.
CARREFOUR_CHAIN_ID = "7290055700007"
CARREFOUR_PRICES_URL = "https://prices.carrefour.co.il/"
PUBLISHPRICE_PATH_PATTERN = r"const path = '(\d+)'"
PUBLISHPRICE_FILES_PATTERN = r"const files = (\[.*?\]);?\s*\n"
PUBLISHPRICE_FILE_NAME_KEY = "name"
PUBLISHPRICE_TIMEOUT_SECONDS = 60
PUBLISHPRICE_DOWNLOAD_TIMEOUT_SECONDS = 120

# Bina Projects (Super Bareket; also King Store, Maayan 2000, Zol VeBegadol, ...): one
# sub-domain per chain. The listing is JSON, at most 1,000 rows, so it is asked per file
# type and per date; a download first returns the file's real address (SPath).
SUPER_BAREKET_CHAIN_ID = "7290875100001"
SUPER_BAREKET_BINA_URL = "https://superbareket.binaprojects.com/"
BINA_LISTING_PAGE = "MainIO_Hok.aspx"
BINA_DOWNLOAD_PAGE = "Download.aspx"
BINA_CHAIN_PARAM = "_"
BINA_NETWORK_PARAM = "wReshet"
BINA_ALL_NETWORKS = "הכל"
BINA_FILE_TYPE_PARAM = "WFileType"
BINA_DATE_PARAM = "WDate"
BINA_STORE_PARAM = "WStore"
BINA_DOWNLOAD_NAME_PARAM = "FileNm"
BINA_FILE_NAME_KEY = "FileNm"
BINA_DOWNLOAD_PATH_KEY = "SPath"
BINA_DATE_FORMAT = "%d/%m/%Y"
# Dates asked for, around today's UTC date (the Israeli date is today's or tomorrow's).
BINA_LISTING_DAY_OFFSETS = (-1, 0, 1)
BINA_STORES_FILE_TYPE = 1
BINA_PRICE_FULL_FILE_TYPE = 4
BINA_PROMO_FULL_FILE_TYPE = 5
BINA_TIMEOUT_SECONDS = 60
BINA_DOWNLOAD_TIMEOUT_SECONDS = 120

# Hatzi Hinam publishes on its online shop's price page: an HTML table filtered by date
# and file type, split into pages; each row links to the file on Azure storage.
HATZI_HINAM_CHAIN_ID = "7290700100008"
HATZI_HINAM_PRICES_URL = "https://shop.hazi-hinam.co.il/Prices"
PRICE_PAGE_DATE_PARAM = "d"
PRICE_PAGE_TYPE_PARAM = "t"
PRICE_PAGE_FILTER_PARAM = "f"
PRICE_PAGE_FILTER_NONE = "null"
PRICE_PAGE_PAGE_PARAM = "p"
PRICE_PAGE_DATE_FORMAT = "%Y-%m-%d"
PRICE_PAGE_PRICES_TYPE = 1  # Price and PriceFull
PRICE_PAGE_PROMOS_TYPE = 2  # Promo and PromoFull
PRICE_PAGE_STORES_TYPE = 3
PRICE_PAGE_LINK_XPATH = "//table/tbody/tr/td[6]/a/@href"
PRICE_PAGE_LAST_PAGE_XPATH = (
    "(//li[contains(concat(' ', normalize-space(@class), ' '), ' pagination-item ')])"
    "[last()]/a/@href"
)
PRICE_PAGE_NUMBER_PATTERN = r"[?&]p=(\d+)"
PRICE_PAGE_MAX_PAGES = 50  # safety stop; a day had 1-2 pages per type
PRICE_PAGE_LISTING_DAY_OFFSETS = (-1, 0, 1)  # around today's UTC date
PRICE_PAGE_TIMEOUT_SECONDS = 60
PRICE_PAGE_DOWNLOAD_TIMEOUT_SECONDS = 120

# laibcatalog HTTP API (Matrix platform): Victory and Mahsanei HaShuk. The chain is
# chosen with the `edi` parameter (its chain id), which is also the download folder.
LAIBCATALOG_BASE_URL = "https://laibcatalog.co.il"
LAIBCATALOG_FILES_API_PATH = "/webapi/api/getfiles"
LAIBCATALOG_DOWNLOAD_PATH_PREFIX = "/webapi"
LAIBCATALOG_API_TIMEOUT_SECONDS = 60
LAIBCATALOG_DOWNLOAD_TIMEOUT_SECONDS = 120
LAIBCATALOG_EDI_PARAM = "edi"
LAIBCATALOG_FILE_TYPE_KEY = "fileType"
LAIBCATALOG_FILE_DATE_KEY = "fileDate"
LAIBCATALOG_FILE_NAME_KEY = "fileName"
LAIBCATALOG_BRANCH_NUMBER_KEY = "branchNumber"
LAIBCATALOG_PRICE_FULL_FILE_TYPE = "pricefull"
LAIBCATALOG_STORES_FILE_TYPE = "stores"
LAIBCATALOG_PROMO_FULL_FILE_TYPE = "promofull"

VICTORY_CHAIN_ID = "7290696200003"
MAHSANEI_HASHUK_CHAIN_ID = "7290661400001"
