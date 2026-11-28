from src.database_loader.connection import get_connection


def validate_staging() -> None:
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
                SELECT COUNT(*)
                FROM grocery.products_staging
                WHERE item_code IS NULL
                   OR store_id IS NULL
                   OR extraction_date IS NULL
                   OR item_price IS NULL;
                """
        )

        invalid_rows = cur.fetchone()[0]

        if invalid_rows > 0:
            raise ValueError(
                f"Staging validation failed: {invalid_rows} invalid rows found."
            )

        print("Staging validation passed.")
