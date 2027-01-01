# ZIP 7 — current status (honest)

This archive is ZIP 1-6 integrated, plus the part of ZIP 7 that is finished and verified. **ZIP 7 is NOT complete.** Mid-way the build sandbox was reset and part of the ZIP 7 work was lost; it is being rebuilt.

## Finished and verified in this archive
| Item | Evidence |
|---|---|
| Security dependency upgrades: flask-cors 4 -> 6 (6 advisories), react-router 6 -> 7 (high), vite/vitest upgraded | web: `npm audit` = "found 0 vulnerabilities"; python: only Pillow CVE-2026-137940 remains (affects ImageMath only, which SHIV AI never uses; no patched release exists) |
| Fuzz testing of all 92 endpoints, uploads, headers and signed webhooks | found and fixed 13 webhook crash sites (wrong data types in provider events) and one endless-retry bug; tests in backend/tests/test_fuzz.py |
| Webhook hardening: every provider field is type-checked; malformed events are ignored, never a 500 | 103 billing tests + hostile-event regression tests |
| Supabase: 001 is now re-runnable, new 005 corrective migration, verify.sql, ALL_IN_ONE.sql, schema_status() | run on a real PostgreSQL 16 in 4 scenarios: empty project, users created before migrations (PGRST205 case), re-run x3 (0 duplicate indexes, 0 insecure policies), existing project with data (data preserved); all 105 security assertions still pass |
| Test totals | backend: 615 passed, 4 skipped in 28.31s | web: Tests 54 passed (54) | lint: All checks passed! |

## NOT done yet (being rebuilt / still to build)
1. Setup diagnostics (`check_setup.py`), admin System health page, monthly token limits, storage quota, AI cost estimates, context budget, output token cap.
2. Email notifications (payment, support reply, admin alert) and document download.
3. Math fixes found by the golden tests: results printed with ln/e syntax, two-sided limits reported as "does not exist", expand/factor without asking for a variable; 90 golden math tests.
4. Image OCR in an isolated process (image-bomb protection).
5. Website fixes: safe localStorage, clear screen for a malformed Supabase URL, production API-URL check, System health page, legal pages (Refund, Subscription terms, Data retention, AI limits).
6. **Mobile app (Expo / React Native)** — not started in this archive.
7. Reports: security audit, bug-fix, dependency, AI quality and cost, privacy/legal, backup/recovery; one-command quality gate.

## Cannot be done in the build environment (BLOCKED)
- Building an Android APK (no access to Google's Android SDK servers). An Expo project and a JS bundle check can be provided; the APK must be built on your PC or with EAS.
- Real Supabase, Stripe, Razorpay, OpenAI/Gemini calls; push notifications; Google Play Billing (required by Google for in-app digital subscriptions: the app must not sell subscriptions with Stripe/Razorpay inside the app without a policy review).

## If your Supabase shows "PGRST205 / profiles not found"
1. Supabase Dashboard -> the SAME project whose URL is in your .env -> SQL editor.
2. Paste and run `supabase/ALL_IN_ONE.sql` (safe to run more than once; deletes nothing).
3. Paste and run `supabase/verify.sql`. Every row should say OK (an "admin accounts: NONE" row is normal until you promote yourself).
4. If tables exist but the error remains, run: `notify pgrst, 'reload schema';`
5. Backend must use that project's URL and the **service_role** key (not the anon key). The website uses the anon key of the same project.
