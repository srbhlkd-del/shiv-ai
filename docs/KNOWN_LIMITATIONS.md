# Known limitations (read before launch)

**Not built yet:** Android app, push notifications, staff two-factor login, admin-initiated account deletion, email notifications (support replies are shown in the app only).
**Cannot be verified by software:** Hindi/Marathi interface wording; quality of answers and voices in each of the 35 languages; whether a language is "fully supported". Do not advertise a language until a native speaker has tested it.

## AI honesty
- Only math written as equations/expressions is machine-checked, and only for the step relation (same solutions / same value). A wrong plan can still produce valid steps. Word problems, geometry, statistics and probability are explained by AI without verification.
- "VERIFIED" never means the AI's wording is correct. Short and long quiz answers are not graded by AI; learners mark themselves.
- The research assistant has no internet. It will not give sources; it lists search terms. Real references must be added by the user.
- Document answers are grounded in retrieved passages; if retrieval misses the relevant part, the answer may say "not found" even though it exists.

## Documents
- Scanned PDFs are rejected (no PDF-page OCR). Images use Tesseract OCR (errors possible; non-English needs language packs).
- Tables are extracted from Word, PowerPoint, Excel and CSV, not from PDFs. Charts are read only from PowerPoint chart data. Pictures and diagrams are not interpreted.
- Word files have sections but no page numbers. Page references exist for PDF, PowerPoint slides and Excel sheets.
- Processing is synchronous. Very long documents are sampled for summaries (the answer says so).
- Semantic search is skipped if no embedding provider works; keyword search is used instead and the upload response says so.

## Math
Real-valued only (complex results are rejected). `log(x)` is base 10, `ln(x)` natural; trigonometry in radians. ODEs return general solutions (no initial conditions). Matrices up to 4x4: determinant, inverse, transpose. No eigenvalues, no statistics engine.

## Platform
- Windows runs math without a time limit unless you use WSL/Docker.
- Voice depends on the browser and device; Safari and Firefox have limited speech recognition. Chrome may send microphone audio to Google.
- The profile role cache delays a suspension by up to 15 seconds across servers.
- Idempotency covers the AI routes only.

## Admin
- Settings and role changes reach other server processes within 15 seconds (cache). Provider health counters are per process and reset on restart.
- The audit log is not tamper-proof against direct database access.
- Announcements are plain text. The admin screens were tested with mocks, not in real browsers.

## Payments
- **Not verified against the live providers.** The webhook field mapping and the SDK calls follow the public documentation; they were tested only with synthetic events and fake gateways. Do the test-mode checklist in docs/BILLING.md first. A mismatch would show up as ignored or failed events in Admin > Subscriptions > webhook log, not as free plans (nothing activates without a recognised, verified event).
- Razorpay cannot undo a scheduled cancellation. Stripe refunds are recorded only when the charge belongs to an invoice.
- No tax calculation, coupons, free trials, PayPal, or more than one subscription per user. A user cannot move between providers or currencies with "change plan" (cancel and subscribe again).
- Premium "priority processing" is not implemented.
- Plan limits are cached for 30 seconds and settings for 15 seconds per server process.
- Provider and currency availability differs by country and business type: confirm before advertising prices.
