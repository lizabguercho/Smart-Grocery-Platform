from enum import Enum


class Chain(str, Enum):
    SHUFERSAL = "shufersal"
    RAMI_LEVY = "rami_levy"
    VICTORY = "victory"
    YOCHANANOF = "yochananof"
    OSHER_AD = "osher_ad"
    TIV_TAAM = "tiv_taam"
    KESHET_TEAMIM = "keshet_teamim"
    MAHSANEI_HASHUK = "mahsanei_hashuk"
    CARREFOUR = "carrefour"
    SUPER_BAREKET = "super_bareket"
    HATZI_HINAM = "hatzi_hinam"


class ExtractType(str, Enum):
    PRICES_FULL = "prices_full"
    STORES = "stores"
    PROMO_FULL = "promo_full"
