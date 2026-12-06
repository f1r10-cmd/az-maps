# AZ Maps — data engineering

A local archive for licensed, privacy-reviewed public-place imagery from Azerbaijan. No AI or geolocation inference. The archive is not intended for targeting private residences or individuals. Collect only material that is authorized for local storage and reuse; public availability alone does not grant bulk extraction rights.

## Status

Initial archive implementation, not a complete country dataset. SQLite WAL, reviewed manifest import, bounded parallel Wikimedia download, local file import, exact duplicate detection after normalization, EXIF removal, restartable item queue, JSONL and optional Parquet export, integrity audit. No live API credentials are required for fixture tests. No automatic visual privacy redaction: review must precede import. Do not mark material reviewed without actual verification.

## Install and test

```bash
git clone -b feature/data-pipeline https://github.com/f1r10-cmd/az-maps.git
cd az-maps
uv sync --extra dev
uv run pytest -q
uv run az-maps --help
```

For Parquet: `uv sync --extra dev --extra parquet`.

## Data workflow

Supply a trusted Azerbaijan polygon in WGS84 GeoJSON (verify its scope and license), then create a JSONL manifest for approved public-place photographs. Each line contains provider, id, latitude, longitude, category, license, attribution, source_url, reviewed_by, public_place_reviewed, privacy_reviewed, rights_reviewed, and exactly one of file (relative to the manifest) or download_url (direct upload.wikimedia.org HTTPS URL only). Metadata fields describe the camera location when known; otherwise do not label subject coordinates as camera coordinates. Keep the coordinate source and uncertainty in additional metadata fields. Examples of allowed categories: public_landmark, public_park, public_square, public_road, public_building, landscape. No private-address or person targeting.

```bash
uv run az-maps init --boundary boundary.geojson
uv run az-maps import --boundary boundary.geojson reviewed.jsonl
export AZ_MAPS_CONTACT='your-contact-email'
uv run az-maps collect --limit 100 --workers 1
uv run az-maps stats
uv run az-maps audit
uv run az-maps export --output data/export.jsonl
```

The same collect command resumes pending and failed items. Only one collector process per archive. Retry deferred HTTP requests later; no token rotation or access bypass. Original source files remain unchanged; archive contains normalized JPEG derivatives with source attribution, transformation notice and exact content hashes. Retain all applicable share-alike notices on redistribution. Re-encoding changes the bytes; this is not a forensic original archive. No network required to audit or export a local archive.

## Source decisions

- Wikimedia: only individually reviewed openly licensed files, direct download. Respect API etiquette and attribution.
- Panoramax: import authorized local exports; verify instance-specific license and terms. STAC docs https://docs.panoramax.fr/backend/api/api/
- Mapillary: do not activate mass downloading until current API and bulk reuse conditions are verified. License details https://help.mapillary.com/hc/en-us/articles/115001770409-CC-BY-SA-license-for-open-data
- KartaView, OSV-5M, GeoReSeT: import authorized local exports after dataset and per-image provenance validation. Dedicated adapters and independent coverage validation remain open.
- No Google Street View scraping, private address catalog, or API restriction bypass.

## Acceptance gaps

Live provider retrieval, independent country boundary validation, metadata catalog inventory, automated privacy review, original-format retention, and dataset-scale performance testing are not complete. Countrywide image counts are unknown. This is a data pipeline foundation, not a production acceptance claim. Do not start a countrywide collection until source rights, privacy process and resource limits are verified.

## Additional commands

```bash
# Candidate list only, no automatic approval:
export AZ_MAPS_CONTACT='your-contact-email'
uv run python -m azmaps.commons maiden-tower --output data/candidates.jsonl
# Aggregate reviewed archived imagery by separately supplied region boundaries:
uv run python -m azmaps.coverage --regions regions.geojson --output data/coverage.json
```

Coverage is a count of approved, already archived records and unique images, not proof of total provider coverage. The polygon files are not included. Candidate metadata coordinates must be independently verified before import.

## Disk safety

On Linux, collection acquires an exclusive archive lock and stages at most one worker batch. The default 512 MiB free-space reserve can be increased with `collect --min-free-mib 2048`. A preflight check includes additional temporary-image headroom. It is not a hard filesystem quota; other processes can still consume disk space. A reserve stop leaves unstarted records pending. The archive intentionally stores EXIF-stripped derivatives; do not retain unreviewed originals inside it.

## Authorized local exports

For previously reviewed, authorized local files from Mapillary, Panoramax, KartaView, OSV-5M, GeoReSeT, Wikimedia or your own collection, the generic adapter accepts normalized CSV or JSONL fields as described above. It verifies source-root containment and rejects missing review decisions. It does not interpret native provider schemas or retrieve entire datasets.

```bash
uv run python -m azmaps.local_import --provider own --source-root ./approved-photos --boundary boundary.geojson --input reviewed.csv --output data/manifest.jsonl
uv run az-maps import --boundary boundary.geojson data/manifest.jsonl
uv run az-maps collect --min-free-mib 2048
```

## Reviewed-byte integrity and repair

Remote manifests require a lowercase 64-character `reviewed_sha256` of the exact source file already inspected by the reviewer. Local manifests may also supply this field. A changed file is rejected instead of silently ingesting different media. Review includes visible personal identifiers, public-place scope, coordinate provenance and reuse rights. EXIF removal alone is not anonymization.

```bash
uv run az-maps audit
uv run az-maps repair
uv run az-maps collect
```

Repair requeues corrupt or missing objects and keeps their reviewed provenance; it does not fetch files by itself. If the original reviewed source is gone or changed, the item remains failed and requires a new review. Repair does not restore unreviewed original files.

## Acquisition and quality selection are independent

All approved, technically decodable supported images can enter the archive regardless of brightness, contrast, small dimensions or aesthetic quality. No minimum resolution or quality score is imposed. Exact duplicates share a stored object while their distinct provider records are retained. Technical resource limits and review of rights, public-place scope and privacy still apply before acquisition. The offline quality report is optional and never deletes or changes catalog records.

```bash
uv run az-maps collect --limit 100
uv run az-maps quality --output data/quality.jsonl
```

The quality report contains dimensions, aspect ratio, luminance statistics and bytes per unique image, for subsequent analysis by a separate team. It is not an AI model or an automated approval system.

## Offline local acceptance demo

```bash
uv sync --extra dev --extra parquet
uv run pytest -q
uv run python -m azmaps.demo --output ./data/demo-01
```

The demo generates its own synthetic image and boundary, checks deduplication, audit, quality and regional aggregate export, and writes result.json. It does not download photographs or use real coordinates. Choose a new directory for each run. This is a local smoke test of the archive, not a validation of countrywide data acquisition.

## Wikimedia candidate coordinate provenance

The public-landmark inventory now records the camera-location coordinates reported by the Commons Location template (extmetadata GPSLatitude/GPSLongitude) separately from generic page coordinates. Both are candidate metadata, not verified ground truth; the final latitude and longitude remain unset until reviewed. Missing or invalid camera coordinates remain null. Source dimensions, size and reported capture date are recorded where available. The inventory does not infer the camera position from the landmark's coordinates.

## Download verification and source provenance

HTTP tests cover host restrictions, redirects, rate limits, content type and size. The downloader respects numeric and HTTP-date Retry-After headers, deferring long waits instead of increasing request pressure. Ingestion validates a bounded snapshot of the reviewed file before decoding, and records source SHA-256, original format and source byte size alongside the normalized derivative. Original bytes are not retained in the archive. No rights or privacy gates are bypassed.

## Portable delivery and one-image review

The offline package command exports reviewed image derivatives and metadata into a new directory outside the archive root. It audits source objects, copies each unique image once, verifies copied bytes, and writes an integrity manifest. Verification needs no database or network. The package is not a signed authenticity certificate; SHA-256 detects accidental changes relative to its manifest. Preserve source attribution and applicable licenses; do not publish private data.

```bash
uv run az-maps package --output ./delivery-01
uv run az-maps verify-package ./delivery-01
```

For a single public-landmark Commons candidate, `uv run python -m azmaps.review --help` describes the local review helper. Only use it after actually reviewing the exact local image, source rights, privacy and verified camera location; the helper does not verify those decisions itself. It binds the reviewed file to a SHA-256 hash and produces a manifest for the existing import/collect commands. No automatic approval is performed.

## Panoramax STAC local-item adapter

Panoramax exposes STAC metadata (https://docs.panoramax.fr/backend/dev/STAC_compatibility/); instance-specific license details must be verified (https://docs.panoramax.fr/backend/install/settings/). For one already authorized and individually reviewed public-place file, the local adapter reads a saved STAC Item and a matching review JSON object. The review object uses the normal manifest fields, including verified latitude/longitude, coordinate_evidence, reviewed_sha256, file (relative to source-root), source URL, attribution and review decisions. STAC geometry is retained separately as reported evidence, never silently approved. The local image hash is enforced during collection.

```bash
uv run python -m azmaps.stac_import --help
```

This adapter does not perform a geographic crawl or fetch remote STAC assets. Actual provider-native exports still need real-file acceptance tests.

## Catalog-scale import and health checks

Manifest import commits validated records in batches of at most 1,000 instead of one transaction per record. Already known provider IDs are counted as duplicates. The offline `az-maps check-db` command runs SQLite integrity and completed-record reference checks; use `audit` separately for image-byte checks. A synthetic 10,000-record test exercises catalog insertion, repeated import and queue selection without fetching or storing personal or geographic data. This is not a measured live provider throughput benchmark.

## Mapillary reviewed local export adapter

The Mapillary Python SDK documents original and computed GeoJSON geometry, camera type and capture time (https://mapillary.github.io/mapillary-python-sdk/docs/mapillary.config.api/mapillary.config.api.entities/). The local adapter reads a single saved image metadata object and matching individual review with a reviewed source hash, verified coordinates, evidence and source rights. Original and computed coordinates are recorded as distinct, unverified provider evidence. Camera type and panoramic status are retained as reported metadata. The adapter does not fetch media or store raw provider credentials or profile data. A synthetic integration test covers normalized import through verified offline package delivery.

```bash
uv run python -m azmaps.mapillary_import --help
```

## Persistent remote backoff and acceptance

If a reviewed remote download requests a long Retry-After interval or exhausts its 429/503 retry budget, collection stops rather than sending subsequent image requests. The archive stores the cooldown deadline locally and refuses remote work until it expires, including after a process restart. Reviewed remote work is serialized; local-only staging retains the existing worker option. A mocked HTTP integration test exercises cooldown, restart, actual JPEG decoding, hash mismatch rejection, deduplication, audit and portable delivery. This test does not contact Wikimedia or establish real-world download permission or throughput.

## Full offline recovery acceptance

The synthetic demo retains its generated source file in fixtures/ rather than a temporary directory, so repair remains possible after the run. It deliberately corrupts one synthetic stored object, confirms detection, requeues all linked records, reopens the database, restores from the reviewed source hash, verifies SQLite integrity and produces a verified portable delivery. The default is two records; --count 100 runs a larger synthetic test. CI runs this command on each supported Python version. These synthetic records share one tiny source image and must not be interpreted as live acquisition benchmarks.

## High-resolution public-place imagery

The reviewed-image decoder accepts at most 64 million pixels and 64 MiB of source bytes. The limit is checked before full decoding; decoding/normalization remains serial while download staging is bounded. Full resolution is retained in the normalized derivative, not original JPEG bytes. The pilot's 59.41 MP image fits this pixel budget, but full archive ingestion and peak-memory measurement of that image have not yet been performed. Do not disable decompression-bomb protection.

## One-shot handoff

For a dedicated reviewed manifest and verified boundary, use a single command to import, drain the approved queue in batches, audit, package and verify, then exit. It does not run a daemon or discover a nationwide dataset. Use a new archive root and output directory on the first invocation. Resume with exactly the same command and unchanged inputs after resolving a disk, download or validation failure. Do not run other archive commands concurrently. Packaging requires additional disk space for a copy of the approved derivatives.

```bash
uv run az-maps --root data/one-shot run --manifest reviewed.jsonl --boundary boundary.geojson --output delivery
```

The one-shot command requires real files at both input paths; they are not shipped with the repo and are not generated from unreviewed candidates. If you have not prepared them, run the self-contained offline demo instead. For an already downloaded single public-landmark photograph, use the review helper described above after actual review and supply a verified boundary. Never create a dummy country boundary or mark a candidate reviewed just to satisfy the command.

## Prepare actual pilot inputs

`uv run python -m azmaps.prepare_pilot --boundary-only` fetches the current geoBoundaries gbOpen Azerbaijan ADM0 file and saves its source metadata. Geometry and representative city containment checks are sanity checks, not certification of legal boundaries. Review the source scope before use. To prepare the manifest for an already downloaded public landmark photo, run `uv run python -m azmaps.prepare_pilot` after inspecting the exact local file and source. The helper uses data/live-pilot/candidate.json and data/live-pilot/source-image by default and requires actual review and coordinate evidence. It will not auto-approve the candidate or download more images.

## Finite public-monument inventory

`uv run python -m azmaps.commons all --max-pages 10 --output data/monuments.jsonl` inventories direct files in seven explicit Commons public-monument categories in Baku, Gobustan, Ganja, Sheki and Nakhchivan. Duplicate page IDs are written once; the summary identifies categories where pagination was capped. This is a metadata-only candidate inventory, not a countrywide street or residential crawl; nested categories and other sources are not included. It does not approve or download candidates. For authorized and reviewed provider exports, use the existing one-shot run command; it is noninteractive.

## Single batch for multiple authorized exports

For previously reviewed local provider exports, supply a JSON configuration array such as:

```json
[
  {"provider":"wikimedia","source_root":"data/live-pilot","input":"reviewed.jsonl"},
  {"provider":"mapillary","source_root":"approved-mapillary","input":"mapillary-reviewed.jsonl","format":"normalized"}
]
```

All paths are relative to the configuration. Normalized inputs are CSV or JSONL with the existing reviewed manifest fields, including the exact source SHA-256. For native Mapillary and Panoramax JSONL use format mapillary or panoramax with each line containing an item object and matching review object. The batch rejects conflicting duplicate IDs and any incomplete review, normalizes the authorized files, and then executes the one-shot pipeline without per-image prompts. It requires actual source exports; it does not discover or download a country's street imagery.

```bash
uv run python -m azmaps.batch --config sources.json --boundary boundary.geojson --root data/batch --output delivery-batch
```

## Provider export integration

KartaView's documented photo metadata uses id, lat and lng (https://kartaview.org/doc/photos and https://kartaview.org/doc/sequences). The batch accepts format kartaview for local JSONL item/review pairs; the reviewed local bytes and coordinates remain mandatory. No network requests are made by this adapter.

Panoramax documents a weekly STAC GeoParquet export at https://docs.panoramax.fr/federated-catalog/data_export/. For an existing authorized copy, the following command reports country-level aggregate row counts and license labels, without exporting image IDs or coordinates. It does not download media or establish actual unique coverage. Install the parquet extra first.

```bash
uv run python -m azmaps.panoramax_counts --input panoramax.parquet --boundary boundary.geojson
```

## Reviewed remote Panoramax media

For a reviewed manifest, the one-shot collector now accepts direct HTTPS media URLs hosted by the OSM-France and MapComplete Panoramax instances (listed at https://explore.panoramax.fr/en/instances with CC-BY-SA-4.0). Use provider panoramax, the actual source license and attribution, reviewed coordinates and reviewed SHA-256 of the exact public blurred asset. Only direct same-host media responses are accepted; redirects and external asset hosts remain unsupported. The original unblurred asset is not requested. This does not discover images geographically or bypass review. Other instances and providers use authorized local exports. The official Panoramax documentation distinguishes the instance media from federated metadata and requires open derivative data: https://docs.panoramax.fr/federated-catalog/ . The new remote branch has mocked tests, not a live Panoramax acceptance run.

## Country subset of an approved global export

Pass `--country-subset` to the batch command to extract all in-boundary reviewed records from an authorized global export. Valid outside-country rows are skipped before opening the media file; invalid coordinates and missing rights/privacy review for in-country rows are still errors. No image-quality scoring or date filtering is performed. The input must already be an authorized public-place export with review and source hashes, not a raw countrywide address crawl. OSV-5M documentation expressly cautions against surveillance and OSINT applications; verify use terms before any import. See https://openaccess.thecvf.com/content/CVPR2024/supplemental/Astruc_OpenStreetView-5M_The_Many_CVPR_2024_supplemental.pdf .

## Mixed local and approved remote source batches

The batch configuration supports format remote for explicitly reviewed Wikimedia and supported Panoramax media manifests. The source_root setting is not needed for remote entries. The normalized manifest rows must contain the actual media URL, exact reviewed SHA-256, license, attribution, public-place and privacy reviews, and coordinates. The country-subset flag also applies to these records. Host and license checks run before creating the combined manifest. Collection downloads the approved assets automatically, serially, without per-image prompts, and retains persistent backoff and checksum validation. No automatic approval, geographic discovery of unreviewed street imagery or private-address crawl is provided.

Example configuration entry: {"provider":"panoramax","input":"approved-panoramax.jsonl","format":"remote"}. Use the existing batch command with --country-subset. The input file must be supplied, not generated by fabricating review or hash values.

## Country-scoped cultural landmark catalog

`uv run python -m azmaps.heritage --output data/heritage.jsonl` queries Wikidata for Azerbaijan's directly classified monuments, museums and archaeological sites with an existing P18 image. It then resolves Commons metadata in groups of 20. It is limited to 5,000 catalog bindings, reports truncation and unresolved references, and writes candidate metadata only. This is not a street/address inventory, exhaustive Commons crawl, or automatic approval. The source is https://www.wikidata.org/wiki/Help:Data_access and https://www.mediawiki.org/wiki/API:Imageinfo . The program retains review gates and does not infer camera coordinates from the subject. Set AZ_MAPS_CONTACT as before.

## Mapillary token and live reviewed media

Copy config/env.example to .env, fill MAPILLARY_TOKEN and AZ_MAPS_CONTACT, then use uv run --env-file .env. The token is sent only in the authorization header of the official Graph API; the media request has no token header. Check a specific authorized image using:

    uv run --env-file .env python -m azmaps.mapillary_api --image-id IMAGE_ID

For a previously reviewed CC-BY-SA-4.0 Mapillary 2048-pixel rendition, a remote manifest record uses its numeric image id and exact https://graph.mapillary.com/IMAGE_ID as download_url, with the exact reviewed rendition hash and normal review fields. A batch config entry uses provider mapillary, format remote and the input manifest file. The collector resolves the temporary thumbnail URL at download time, accepts only HTTPS fbcdn.net subdomains, checks the hash and respects rate-limit stops. Other CDN domains, missing thumbnail fields and changed bytes fail explicitly. No geographic bulk enumeration or automatic approval is implemented. Official docs: https://mapillary.github.io/mapillary-python-sdk/docs/mapillary.config.api/mapillary.config.api.entities/ and https://www.mapillary.com/terms . The live token has not been tested.

## Azerbaijan-wide Mapillary coverage survey

`uv run --env-file .env python -m azmaps.country_coverage --boundary boundary.geojson --output data/mapillary-coverage.json` checks the official sequence tiles at fixed zoom 9 across all polygon components, including exclaves where present. It records coarse tile statistics only, clips sequence lines against the supplied boundary, stops on authentication/rate-limit failures and never stores the raw tiles or image IDs. Sequence fragments are not unique photos or a measure of percentage of roads photographed. No media are downloaded. See https://mapillary.github.io/mapillary-python-sdk/docs/mapillary.config.api/mapillary.config.api.vector_tiles/ . Live token validation is pending. Review current Mapillary terms for any subsequent bulk data acquisition.

## Live Mapillary public cultural-site acquisition

After confirming your intended usage and download volume under https://www.mapillary.com/terms, run:

    uv run --env-file .env python -m azmaps.public_site_collect --boundary boundary.geojson --root data/mapillary-public-sites --confirm-terms

This queries Azerbaijan's directly classified public cultural-site catalog, searches up to 20 images within 30 m of each site, downloads provider-published 2048px JPEGs with attribution and checksums, and resumes using completed-site checkpoints. Media and metadata are separate from the reviewed archive; no automatic review claims or private-address targeting. No image quality scoring. Search cap, catalog omissions, and provider errors mean this is not exhaustive street coverage. Live API search/download is not yet verified; tests use mocked responses. See https://help.mapillary.com/hc/en-us/articles/115001770409-CC-BY-SA-license-for-open-data and https://help.mapillary.com/hc/en-us/articles/115001770349-Privacy .
