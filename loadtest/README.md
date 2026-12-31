# Marketplace load testing

Run against disposable staging data owned by the test team. Provision verified test accounts, issue test-only session cookies, and allocate enough offer budget and inventory for the requested claim rate. Create a local JSON array of objects with cookie, offerId and runId fields. Cookie values must include the authenticated access cookie. Assign each claim iteration a distinct account and use a new runId for every run. Keep the file outside the repository and rotate credentials after testing.

Run from the repository root with k6 installed.

```powershell
$env:IX_LOAD_ORIGIN = "http://127.0.0.1:8000"
$env:IX_LOAD_SESSIONS = "<absolute path to test session file>"
$env:IX_LOAD_MODE = "browse"
k6 run loadtest/marketplace.js
```

Browse mode defaults to 300 reads per second and a p95 threshold of 300 ms. Claim mode defaults to 2,000 attempts per minute. Set IX_LOAD_RATE, IX_LOAD_DURATION, IX_LOAD_VUS and IX_LOAD_MAX_VUS to tune a run. Record API latency and errors alongside DB lock waits, active pool connections, and worker lag. Compare the number of successful reservations with the opening capacity and remaining budget after the run. The database race test is independent of k6.

This harness has no performance result attached. The first release lacks a full-size dataset, mixed write and match scenarios, and a representative deployment benchmark. Use load outcomes with a documented environment and dataset before making capacity claims.
