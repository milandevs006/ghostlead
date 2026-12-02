# MONOLITH verification and acceptance

The feature branch builds on GhostLead v0.3.0. Tests used a disposable database and the production Next.js build. The UI replay uses seven archived loopback Lab observations with their measured durations and timestamps. Browser time is fixed relative to the capture so the seven-day filter remains reproducible. Synthetic lead and website records used for CRUD tests stay in the temporary test database.

| Verification | Actual result |
| --- | --- |
| Complete Python regression suite | 157 passed. Starlette emitted one upstream anyio deprecation warning. Covers workspace APIs, imports, Lab, DNS verification, discovery, scheduling, evidence, performance analysis and network safety. |
| Frontend | ESLint and TypeScript no-emit checks passed. Next.js 16.4.6 built the production application. |
| Analytics model | Existing checks passed for empty data, period boundaries, website isolation, event matching, latency, heatmap and failure distribution. |
| Responsive layout | 13 modules rendered at 1440 × 970 and 390 × 844. No document-level horizontal overflow. Wide tables scroll in their own regions. |
| Accessibility | axe-core 4.14.1 ran on owner setup and 26 module/viewport combinations. Zero reported violations in all 27 scans. The engine marked some contrast and ARIA checks as requiring human review. |
| Keyboard and motion | Tested Ctrl+K, no-match focus containment, Enter to navigate, Escape and focus return, safe initial focus in deletion confirmation, mobile navigation, and the reduced-motion layout. |
| Authentication and records | Owner setup, sign-out/sign-in, password reveal, website creation, search, detail drawer, cancelled deletion and confirmed deletion passed. |
| Journey persistence | Created a stage, saved revision 1, dragged the node, saved revision 2 and reloaded from FastAPI. Its ID persisted and its new position matched the stored graph. |
| Monitoring | Sorted by latency, inspected the archived 2,003 ms observation, filtered the latest failures and opened incident evidence. |
| Imports, leads and exports | JSON preview left the table empty. Confirmation inserted the two test lead events. The exact identifier reconciled, the evidence drawer opened, and the reports view produced a CSV download. Existing backend tests cover CSV, XLSX, JSON and rollback. |
| Repeat-render visual check | The monitor inventory screenshot was byte-identical before and after leaving the page and returning with the same records. |
| Browser errors | Zero uncaught JavaScript page errors in the recorded Chromium run. |

[Raw browser results](browser-results.json) · [Actual screenshots and visual comparison](../assets/v0.3.0-monolith/STATIC.md) · [Run the same checks in Windows](Windows.md)

## Acceptance checklist for the workspace owner

- [ ] Review the white/navy/steel-blue shell, desktop inventory and mobile navigation.
- [ ] Open a backup copy of your workspace. Confirm its registered sites, account, journeys and existing DNS/verification history.
- [ ] Compare a familiar website and date range against your existing analytics results and export.
- [ ] Review imports, confirmation text, the difference between missing values and zero, and the origin of monitoring evidence.
- [ ] Perform your screen-reader and browser checks, including Firefox, Safari or iOS where relevant.
- [ ] Accept the feature branch before merging or resuming engine development.

The recorded UI runs used Chromium on Linux, emulated viewports and a test database. Windows-native execution, physical mobile-device testing, assistive-technology user testing and use of private customer data were outside that run. The automated checks do not certify WCAG 2.2 AA conformance. No external HTTP check, live ownership challenge or public DNS audit was used as test evidence.
