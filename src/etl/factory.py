from src.data_extraction.bina.extractor import SuperBareketExtractor
from src.data_extraction.cerberus.extractor import (
    KeshetTeamimExtractor,
    OsherAdExtractor,
    RamiLevyExtractor,
    TivTaamExtractor,
    YochananofExtractor,
)
from src.data_extraction.chain_extractor import ChainExtractor
from src.data_extraction.laibcatalog.extractor import (
    MahsaneiHashukExtractor,
    VictoryExtractor,
)
from src.data_extraction.parsers.price_full import PriceFullParser
from src.data_extraction.parsers.promo_full import PromoFullParser
from src.data_extraction.parsers.stores import StoresParser
from src.data_extraction.pricepage.extractor import HatziHinamExtractor
from src.data_extraction.publishprice.extractor import CarrefourExtractor
from src.data_extraction.shufersal.extractor import ShufersalExtractor
from src.database_loader.price_full_loader import PriceFullLoader
from src.database_loader.promotions_loader import PromoFullLoader
from src.database_loader.stores_loader import StoresLoader
from src.etl.enums import Chain, ExtractType
from src.etl.options import PipelineOptions
from src.etl.pipeline import Pipeline
from src.etl.protocols import Extractor, Loader, Parser, PipelineObserver

_EXTRACTORS: dict[Chain, type[ChainExtractor]] = {
    Chain.SHUFERSAL: ShufersalExtractor,
    Chain.RAMI_LEVY: RamiLevyExtractor,
    Chain.VICTORY: VictoryExtractor,
    Chain.YOCHANANOF: YochananofExtractor,
    Chain.OSHER_AD: OsherAdExtractor,
    Chain.TIV_TAAM: TivTaamExtractor,
    Chain.KESHET_TEAMIM: KeshetTeamimExtractor,
    Chain.MAHSANEI_HASHUK: MahsaneiHashukExtractor,
    Chain.CARREFOUR: CarrefourExtractor,
    Chain.SUPER_BAREKET: SuperBareketExtractor,
    Chain.HATZI_HINAM: HatziHinamExtractor,
}


class PipelineFactory:
    @staticmethod
    def create(
        chain: Chain,
        extract_type: ExtractType,
        options: PipelineOptions,
        observer: PipelineObserver | None = None,
    ) -> Pipeline:
        extractor = _build_extractor(chain, extract_type, options)
        parser = _build_parser(extract_type)
        loader = _build_loader(extract_type)
        return Pipeline(
            extractor,
            parser,
            loader,
            files_per_batch=options.files_per_batch,
            observer=observer,
        )


def _build_extractor(
    chain: Chain,
    extract_type: ExtractType,
    options: PipelineOptions,
) -> Extractor:
    try:
        extractor_cls = _EXTRACTORS[chain]
    except KeyError as error:
        raise ValueError(f"Unsupported chain: {chain}") from error
    return extractor_cls(extract_type, options)


def _build_parser(extract_type: ExtractType) -> Parser:
    if extract_type is ExtractType.PRICES_FULL:
        return PriceFullParser()
    if extract_type is ExtractType.STORES:
        return StoresParser()
    if extract_type is ExtractType.PROMO_FULL:
        return PromoFullParser()
    raise ValueError(f"Unsupported extract type: {extract_type}")


def _build_loader(extract_type: ExtractType) -> Loader:
    if extract_type is ExtractType.PRICES_FULL:
        return PriceFullLoader()
    if extract_type is ExtractType.STORES:
        return StoresLoader()
    if extract_type is ExtractType.PROMO_FULL:
        return PromoFullLoader()
    raise ValueError(f"Unsupported extract type: {extract_type}")
