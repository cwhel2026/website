# Operational upgrades — 1 December 2026

## Google Workspace

The configured default mailbox remains bookings@surfacecoat.co.uk. System health now shows the configured address, saved authorization and acknowledgement switch. Its owner-only connection check refreshes the existing token and verifies Google's email identity. It sends no email and cannot prove Gmail delivery. The connect button starts the existing OAuth flow when configuration is complete; no extra scopes or credentials are introduced.

Production credentials and a real customer delivery were not accessible from this development session. Use System health → Business email → Check connection, then inspect the acknowledgement outbox after an actual request. The prior queue handles customer acknowledgements independently of GoCardless.

## Durable photos

Migration 0035 adds a deferred binary column to quote_photos. New uploads store the compressed, metadata-stripped JPEG in PostgreSQL in the same transaction as the photo record. Downloads and AI assessment read that data; list queries don't fetch the bytes. Deleting one duplicate photo cannot break another customer's copy. Retention removes database bytes with the photo row.

Legacy disk photos remain readable and are copied into the database on successful download/assessment, with a checksum check. Already-missing files cannot be recovered by this change. No claim is made that old production files have been migrated. Retention cleanup removes unreferenced legacy files after commit and a 24-hour grace period, on the filesystem available to the worker. Keep existing photo volumes mounted while migrating legacy files. Database backups must include the new bytes; monitor storage as uploads grow.

## Multi-day planning

The diary and Alex's job-plan work can propose a complete ordered sequence of preparation and coating visits. Plans use saved labour/crew estimates, working hours, the live forecast, diary conflicts, a geographic travel allowance, drying time and a conservative seven-day deadline from the first washing visit. An incomplete plan returns no bookable partial sequence. It is a proposal only; automatic multi-visit reservation and road-route optimization remain future work.

Field completion now identifies one appointment, rejects future visits and keeps other visits open. Preparation completes only after every preparation visit is complete, with the coating target starting from the first completed washing visit.

## Dashboard and employee outcomes

Seven database-backed home-page requests are combined into one bounded response; finance, marketing and watchdog remain independent, reducing the main refresh from ten requests to four. Recent lists return five records and outstanding invoices are filtered before limiting. Failed sections are explicitly reported.

Owners can review completed employee work with an outcome, explanation and supporting reference. Reviews are audited and returned to the employee through work-status tools. They are clearly owner-reported evidence, not independently verified profit or proof that the AI caused an outcome. This enables review of past decisions; it is not autonomous self-training.

## Validation

Local backend suite: 411 passed, 21 skipped (PostgreSQL tests run in CI). Production web build passed. Tests cover multi-day labour allocation, blocked diaries, simulated-weather rejection, per-visit completion, owner outcome visibility and mailbox mismatch. CI also verifies database-backed photo downloads after local directory removal and duplicate deletion, aggregate dashboard sections, schema migrations and auditor restrictions.
