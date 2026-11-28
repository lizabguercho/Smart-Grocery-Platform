from __future__ import annotations

import gzip
import xml.etree.ElementTree as ET
from pathlib import Path

from src.data_extraction.data_extraction_config import (
    FLAT_PROMOTION_GROUP_ID,
    GZIP_EXTENSION,
    RAMI_LEVY_CHAIN_ID,
)
from src.data_extraction.models import (
    CHAIN_ID_TAGS,
    STORE_ID_TAGS,
    SUB_CHAIN_ID_TAGS,
    Promotion,
    PromotionGroup,
    PromotionItem,
    first_text,
)
from src.data_extraction.snapshots import (
    is_unsupported_rami_levy_promo_filename,
    is_unsupported_rami_levy_store_id,
    parse_promo_full_filename,
    snapshot_date_iso,
)


def extract_date_from_promo_full_filename(file_path: Path) -> str:
    return snapshot_date_iso(file_path.name, parse_promo_full_filename)


def _is_unsupported_rami_levy_store(
    chain_id: str | None,
    store_id: str | None,
) -> bool:
    if chain_id is None or chain_id.strip() != RAMI_LEVY_CHAIN_ID:
        return False
    return is_unsupported_rami_levy_store_id(store_id)


def _open_promo_full_tree(file_path: Path) -> ET.ElementTree:
    if file_path.name.lower().endswith(GZIP_EXTENSION):
        with gzip.open(file_path, "rt", encoding="utf-8-sig") as xml_file:
            return ET.parse(xml_file)

    with file_path.open("rt", encoding="utf-8-sig") as xml_file:
        return ET.parse(xml_file)


def parse_promo_full_file(file_path: Path) -> list[Promotion]:
    if is_unsupported_rami_levy_promo_filename(file_path.name):
        print(
            f"Skipping unsupported Rami Levy store 039 file: {file_path.name}",
            flush=True,
        )
        return []

    tree = _open_promo_full_tree(file_path)
    root = tree.getroot()

    # Root metadata is shared by every promotion in this file.
    chain_id = first_text(root, CHAIN_ID_TAGS)
    sub_chain_id = first_text(root, SUB_CHAIN_ID_TAGS)
    store_id = first_text(root, STORE_ID_TAGS)
    bikoret_no = root.findtext("BikoretNo")

    if _is_unsupported_rami_levy_store(chain_id, store_id):
        print(
            f"Skipping unsupported Rami Levy store 039 file: {file_path.name}",
            flush=True,
        )
        return []

    extraction_date = extract_date_from_promo_full_filename(file_path)
    promotions_element = root.find("Promotions")
    if promotions_element is None:
        return []

    promotions: list[Promotion] = []

    # Level 1: each Promotion under Promotions.
    for promotion_element in promotions_element.findall("Promotion"):
        groups: list[PromotionGroup] = []
        groups_element = promotion_element.find("Groups")

        # Flat schema (Keshet Teamim's short-named files): items sit directly
        # under the promotion; they become one group.
        flat_items_element = promotion_element.find("PromotionItems")
        if groups_element is None and flat_items_element is not None:
            groups.append(
                PromotionGroup(
                    group_id=FLAT_PROMOTION_GROUP_ID,
                    min_purchase_amount=None,
                    discount_type=None,
                    items=[
                        PromotionItem.from_flat_xml(item_element, promotion_element)
                        for item_element in flat_items_element.findall("Item")
                    ],
                )
            )

        # Level 2: each Group under Groups.
        if groups_element is not None:
            for group_element in groups_element.findall("Group"):
                items: list[PromotionItem] = []
                promotion_items_element = group_element.find("PromotionItems")

                # Level 3: each PromotionItem under PromotionItems.
                if promotion_items_element is not None:
                    for item_element in promotion_items_element.findall(
                        "PromotionItem"
                    ):
                        items.append(PromotionItem.from_xml(item_element))

                groups.append(PromotionGroup.from_xml(group_element, items))

        promotions.append(
            Promotion.from_xml(
                promotion_element,
                chain_id=chain_id,
                sub_chain_id=sub_chain_id,
                store_id=store_id,
                bikoret_no=bikoret_no,
                source_file=file_path.name,
                extraction_date=extraction_date,
                groups=groups,
            )
        )

    return promotions


def parse_promo_full_files(downloaded_files: list[Path]) -> list[Promotion]:
    promotions: list[Promotion] = []
    skipped_files = 0

    for file_path in downloaded_files:
        try:
            parsed = parse_promo_full_file(file_path)
        except (gzip.BadGzipFile, ET.ParseError, OSError, ValueError) as error:
            skipped_files += 1
            print(f"Skipping unreadable file {file_path.name}: {error}", flush=True)
            continue

        if not parsed:
            skipped_files += 1
            print(
                f"Skipping file with no promotions: {file_path.name}",
                flush=True,
            )
            continue

        promotions.extend(parsed)

    if skipped_files:
        print(f"Skipped {skipped_files} file(s) due to parse errors.", flush=True)

    return promotions
