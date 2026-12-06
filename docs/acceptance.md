# Acceptance gates

This is a candidate-stage archive. Data acquisition is not complete.

- Unit tests must pass on Python 3.12–3.14; GitHub Actions CI must be observed.
- Obtain and verify an Azerbaijan polygon separately. Check country scope, attribution and provenance.
- Wikimedia inventory pilot (public landmarks only): 
  `export AZ_MAPS_CONTACT=you@example.org`
  `uv run python -m azmaps.commons maiden-tower --output data/candidates.jsonl`
  User live pilot confirmed 50 candidate metadata records, 49 recognized license labels, 10 reported camera locations, 50 image dimensions, 50 reported capture dates, and about 187 MiB total source size. These are metadata, not downloaded or approved images.
- Candidate inventory is not an approved manifest. Review source rights, license, public-place content and visible personal identifiers, verify actual camera coordinate and uncertainty before import. Page coordinates are not assumed to be camera coordinates. Do not copy candidate flags as true without review.
- Other provider exports can be normalized by the data owner into the reviewed JSONL schema described in README. Automated provider adapters are not included. Verify each provider's API/storage terms before acquisition, even if individual media have open licenses.
- Test the full CLI with synthetic fixtures before using any real media; test crash/restart, export, audit, rejected records, disk budget and duplicate metadata.
- No AI model, private-address search or tracking features.
- Keep secrets, image data and the local catalog out of the public GitHub repository.

## Outstanding
Dedicated KartaView, OSV-5M, Panoramax and Mapillary approved-export adapters; source coverage and actual counts; original archive policy; production-scale tests; automated visual redaction. No release or nationwide scan is approved yet.

## Verified foundation

The prior commit f609c51 passed all three Python CI jobs, including synthetic CLI and Parquet tests. Generic normalized local CSV/JSONL import, disk reserve, archive lock and region aggregate reports are implemented. The dedicated provider-native adapters and actual nationwide coverage are still absent. The intended collection scope is authorized public-place imagery, not private residences or person tracking. Remote manifest entries require reviewed-byte SHA-256.

The next commit adds mocked download failure/backoff tests and source-byte provenance; these tests do not validate a live image download. An individually reviewed public-landmark sample is still required for live acquisition acceptance.

## Catalog and delivery acceptance

The Panoramax single reviewed local STAC adapter passed the Python 3.12–3.14 CI matrix. Portable package verification and individual review workflow passed the preceding matrix. Batch ingestion and database consistency checks now have synthetic 10,000-record coverage. Actual provider-native file acceptance, authorized live media downloads, and countrywide image counts remain unverified. The release scope is reviewed, authorized public-place imagery, not unrestricted address imagery acquisition.

## Mapillary local adapter

The 10,000 synthetic catalog-record test and all preceding tests passed Python 3.12–3.14 CI at 22748d2. The Mapillary adapter handles one authorized individually reviewed local export; it is not a live API or geographic crawler. KartaView and OSV-5M still use normalized manifests. Real media acceptance and actual coverage remain unverified.

## Recovery acceptance

At 7eb2fcf the mocked remote cooldown, restart and checksum acceptance tests passed all three Python CI jobs. The expanded offline demo adds persistent generated source fixtures, deliberate corruption, database reopen, repair and portable package checks. Live acquisition and provider coverage are not established by these tests. No nationwide unrestricted address imagery collector is included.

User live pilot: one Wikimedia JPEG (ID 94734420) downloaded and decoded, 16376 x 3628, 15965679 bytes, 10.07 seconds. This verifies live transport and local decode only. The source exceeded the old 40 MP archive ceiling; it is within the new 64 MP ceiling. Individual review, actual archive ingestion, audit and memory measurement remain outstanding.

## Actual local pilot acceptance

The operator reported successful boundary download (geoBoundaries AZE ADM0, CC BY 4.0), import and collection of one 59.41 MP Wikimedia JPEG, SQLite consistency, image audit and verified portable delivery (1 image, 13,141,783 derivative bytes). The reported coordinate evidence was Commons metadata only, not independent camera-position verification. This demonstrates local archive processing, not nationwide coverage or bulk source rights. The public monument inventory adds explicit categories; live results for the added categories remain untested.

The operator reported the expanded Commons inventory completed all seven direct categories, with 693 unique candidate records. CI for a2ab171 passed all three Python versions. Candidate metadata alone does not establish image rights or verified coordinates. The multi-export batch combines already reviewed local files; its synthetic acceptance covers cross-provider deduplication and rejected unreviewed input.

The user confirmed 57 local tests passed and the multi-export batch processed the previously reviewed single Wikimedia file. KartaView local photo normalization and aggregate Panoramax GeoParquet counts are added, with synthetic tests only. Live provider retrieval and complete country coverage remain unverified.

The KartaView and Panoramax count extension passed all three Python CI jobs at 803cb75. Direct approved Panoramax media from two explicit hosts is now enabled with the existing remote byte-hash, resource and backoff checks. Live Panoramax delivery and countrywide coverage are not verified.

The operator's real country-subset pilot completed with one image, no failures and no corruption. CI at dfc41c4 passed all supported Python versions. The remote batch extension now supports previously reviewed direct media manifests and has a mocked two-provider download, resume, deduplication, and rejection test. No new live provider downloads or full country coverage have been established.

At c1151c3 the reviewed remote batch CI completed successfully. The country-scoped cultural catalog adds a bounded automatic discovery path using Wikidata's public monument/museum/archaeological-site image references. It is a mocked-test candidate inventory; live query response and coverage have not been established. No unrestricted nationwide street or private-address collection is delivered.

User reported 167 heritage candidate records, no unresolved references, no truncation. CI at 1ed8a6e passed all supported versions. New Mapillary specific-image API resolution, token isolation, media download and error tests are mocked; the user's token and actual CDN access have not been validated. Countrywide unreviewed collection is not supported.
