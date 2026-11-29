# GhostLead Precision architecture

The release baseline is GhostLead v0.3.0, commit `fc0cff32e9e07cb4bcc391e3f462816e2d4458d6`. The redesigned workspace uses the existing Next.js App Router client, same-origin FastAPI rewrites and owner session. It loads its initial data from the workspace API. The separate loopback Lab keeps its own commands and storage.

| Area | Implementation and data contract |
| --- | --- |
| Navigation and authentication | `frontend/src/app/workspace-shell.tsx` defines the five groups and 13 destinations. Desktop uses the collapsible rail. Mobile navigation uses a modal with focus return. The last module is retained for this browser tab. `authentication.tsx` uses the existing setup and login handlers and password constraints. Sign-out clears the saved module. |
| Shared controls | `frontend/src/design-system/precision` contains the React components, JSON tokens and CSS. Global styles load tokens before component rules. The app uses local Geist Sans and Mono, the official shield and wordmark, visible keyboard focus, tabular numbers and reduced-motion overrides. Menu, tooltip and tab primitives reuse the installed Radix packages. |
| Overview and analytics | Overview scopes observations by the chosen reporting period. Workspace-level counts and latest failures have separate labels. Null durations and absent rate denominators render as unavailable. Analytics retains `analytics-model.ts`, ECharts, UTC date filters, nearest-rank percentiles and CSV export. |
| Websites and verification | The existing authenticated record endpoints still create and delete records. The new read-only `GET /api/verification-summary` lists local proof status and relevant expiry by website ID. It uses a single outer join and the existing verification rule. It returns no challenge token, performs no network I/O and makes no database writes. The verification module retains its consent, challenge, retry, expiry and revocation endpoints. |
| Journeys | React Flow retains the same node IDs, edge endpoints, layout coordinates and revision-aware save API. The stage inspector, canvas, minimap and save feedback share the light appearance. Graphs load from SQLite when a site is selected. |
| Monitoring, incidents and leads | The newest result per monitor uses the existing descending timestamp and ID order. The inventory can prioritise failures or slow responses. Selecting a monitor with a result opens its evidence. Incidents derive from current latest failures. Leads reconcile an exact identifier within one website and show the two timestamps. |
| Technical intelligence | DNS reads and explicit lookups keep the existing history and cooldown. The explorer filters by type and searches names and values. A safety preflight and ownership verification each have separate controls and evidence. External HTTP monitoring remains disabled. |
| Imports and reports | The server still performs full validation at preview and commit, including duplicate detection and rollback. UI reports preserve the existing supported formats, input limits, CSV escaping and export calculations. |
| Browser verification | `tests/ui/workspace_review.py` starts its own API and frontend on free loopback ports using a fresh temporary SQLite database. Its only recorded monitoring input is `tests/ui/loopback-replay.json`. Synthetic CRUD and reconciliation records exist only within that test. |

## Dependencies and attribution

The Python requirements, frontend manifest and npm lockfile match the baseline. Existing licenses ship with their respective installed packages. The locally bundled Geist font files carry their SIL Open Font License in `frontend/public/fonts/OFL.txt`. The React component source is the approved GhostLead Precision kit. OpenStatus, Tremor, Plausible and Checkly informed the design. The product uses the GhostLead brand and source components. [Bundled notices](Third-party.txt)

## Deployment boundary

This branch targets a single-owner workspace on loopback. The separately implemented Stage 3.7 engine already exists in the verified v0.3.0 baseline and targets the local Lab. The redesign adds no scheduling, external monitoring execution or migrations. Formal release acceptance and any later engine work remain separate decisions.
