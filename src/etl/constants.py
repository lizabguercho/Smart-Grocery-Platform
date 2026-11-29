STORES_NOT_IMPLEMENTED_MESSAGE = "Stores extraction is not implemented yet."

DEFAULT_MAX_FILES = 3
DEFAULT_MAX_PAGES = 2
# Files parsed and loaded together. A Shufersal PriceFull file averages ~6.5k rows at ~1.4 KB
# each as Python objects (measured 2026-11-28); a batch of 10 peaked at ~380 MB in total,
# however many stores a chain has.
DEFAULT_FILES_PER_BATCH = 10

EXTRACT_STEP_MESSAGE = "1. Extracting..."
PARSE_STEP_MESSAGE = "2. Parsing..."
LOAD_STEP_MESSAGE = "3. Loading..."

EXTRACTED_FILES_MESSAGE = "Extracted {count} file(s)."
PARSED_RECORDS_MESSAGE = "Parsed {count} record(s)."
BATCH_MESSAGE = "Batch {index}/{total}: {count} file(s), {first} .. {last}"
BATCH_FAILED_MESSAGE = "Batch {index}/{total} failed ({error_type}: {error}); continuing with the next batch."
PIPELINE_DONE_MESSAGE = "Loaded {records} record(s) from {files} file(s) in {batches} batch(es)."
PIPELINE_FAILED_MESSAGE = "{failed} of {batches} batch(es) failed: {details}"
INVALID_BATCH_SIZE_MESSAGE = "files_per_batch must be at least 1, got {value}."
USING_FILES_MESSAGE = "Using {count} files."
FOUND_LINKS_MESSAGE = "Found {count} links."
FOUND_LOCAL_FILES_MESSAGE = "Found {count} local files."
SKIPPING_DOWNLOAD_MESSAGE = "Skipping download. Using local files only..."
MISSING_LOCAL_FILES_MESSAGE = (
    "No {file_label} files found in {raw_dir}. "
    "Run with download enabled first, or place files there manually."
)
SNAPSHOT_SELECTION_MESSAGE = (
    "Latest date {latest_date}: selected {count} store snapshot(s)."
)
NO_FILES_PUBLISHED_MESSAGE = (
    "{chain}: the site lists no {file_label} files yet. It lists only today's "
    "files and may publish them later in the morning; nothing was loaded."
)
