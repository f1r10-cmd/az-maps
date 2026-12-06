# Local test handoff — archive pilot

Run the offline demo and test suite first. No API token or private data is needed.

    git clone -b feature/data-pipeline https://github.com/f1r10-cmd/az-maps.git
    cd az-maps
    uv sync --extra dev --extra parquet
    uv run pytest -q
    uv run python -m azmaps.demo --output data/demo-01

Expected demo: status passed, done 2, unique objects 1, synthetic_only true. The demo writes export.jsonl, quality.jsonl, coverage.json and result.json. Never treat its synthetic coordinates as Azerbaijan data. For an approved real public-place manifest, follow README and docs/acceptance.md; use a separately verified boundary, verify source terms and actual image content before import, and keep credentials/data out of GitHub.

This pilot is ready for an offline smoke test once CI is green. It is not a nationwide all-address collector. No unrestricted bulk collection or automatic removal of source-rights/privacy review gates is provided. Native live Mapillary, Panoramax, KartaView and dataset-wide discovery have not been implemented. Real coverage and production throughput remain unknown.

## Existing real pilot: country-subset batch

Use the existing reviewed.jsonl and boundary.geojson, and the data/sources-test.json created during the successful 57-test pilot. Run with a new output directory:

    uv sync --extra dev --extra parquet
    uv run pytest -q
    RUN_ID=$(date +%s)
    uv run python -m azmaps.batch --config data/sources-test.json --boundary boundary.geojson --country-subset --root "data/subset-$RUN_ID" --output "delivery-subset-$RUN_ID"

The real pilot should report one record, one image and zero outside-boundary rows. This only tests the existing approved file; additional approved source exports must be supplied to process more images.
