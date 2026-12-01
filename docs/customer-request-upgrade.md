# Customer requests and employee actions

Saving an estimate, callback, booking request, flexible request or repair review now queues a fixed transactional acknowledgement in the same database transaction. It includes the saved estimate and explains that a request is not a confirmed booking. GoCardless is not required.

Delivery uses the existing Google Workspace connection and GOOGLE_WORKSPACE_EMAIL. CUSTOMER_REQUEST_EMAIL_ENABLED defaults to true; GLOBAL_EMERGENCY_STOP pauses delivery. Existing WORKSPACE_BOOKING_DELIVERY_ENABLED still independently controls booking confirmations. No new migration is required. Verify the mailbox connection in the Workspace dashboard before relying on production delivery.

Unavailable credentials leave messages queued with a five-minute delay. Duplicate requests reuse their outbox record. An interrupted or ambiguous email send requires owner review rather than an automatic repeat. Check Gmail Sent before using the action centre's reviewed retry. Calendar delivery retains its provider-idempotent retry behavior. Test records do not send acknowledgements.

Owner Telegram tools can search saved customer requests, read request details and appointments, update follow-ups, prepare exact customer replies for approval, and review recorded job costs. Employees can save sales follow-up, marketing action and weather-aware job planning packs. These packs are proposals, not autonomous campaigns or reserved appointments. Customer replies show the complete recipient, subject and body in Approvals; approval queues the saved message and delivery rechecks customer permission.

The dashboard action centre surfaces follow-ups, upcoming visits and email failures. Field visits have start/complete controls for preparation/coating, customer calling, directions and existing photo-upload links. Proposed visit durations use recorded labour and crew size, with configured minimums. Customer search now runs on the server with pagination.

## Further upgrades identified

- Verify production quote-photo storage uses a persistent volume or move it to object storage; the default temporary path is not durable across deployments.
- Consolidate dashboard requests and paginate quotations/enquiries as well as customers.
- Support jobs spanning multiple working days and route-aware travel gaps.
- Extend employee decision reviews and outcome tracking; saved action packs alone do not establish independent business management.
- Promote the report-only Python dependency audit to a reviewed, enforceable baseline.

## Validation

Automated tests cover request types, duplicate suppression, transaction rollback, email connection failures and uncertain sends, approval gating, revoked permission, field visit prerequisites, duration sizing and customer search beyond the former 200-record limit. PostgreSQL quotation conversion runs in integration CI. Real customer emails are not sent by tests; a production mailbox delivery remains an operational verification step.
