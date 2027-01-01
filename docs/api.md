# API

The FastAPI app serves interactive docs at `http://127.0.0.1:8000/docs`. The role is simulated with an `X-Actor-Role` header (`supplier_catalog_manager`, `employee_buyer` or `policy_owner`); there is no login.

| Endpoint | Purpose |
|---|---|
| `POST /api/catalogs` | Upload a CSV as a new catalog (form fields `file`, `name`) |
| `POST /api/catalogs/{id}/versions` | Re-upload a corrected CSV; returns issues resolved, remaining and new |
| `GET /api/catalogs/{id}/issues` | Issues for the active version; filter by `issue_type`, `severity`, `status`, `version_id` |
| `GET /api/catalogs/{id}/items` | Items with current values, the supplier's original values for corrected fields, and buy-ready status |
| `GET /api/catalogs/{id}/export.csv` | Corrected CSV for the active version (accepted fixes applied, formula cells neutralised) |
| `POST /api/catalogs/{id}/suggestions/preview` | What a run would do: item count, model, estimated maximum cost, budget left. Calls nothing. Optional `targets: [{"line_number", "kind"}]` limits a run to named lines |
| `POST /api/catalogs/{id}/suggestions/generate` | Ask the provider for suggestions for flagged items; never repeats a request for unchanged input. Paid providers need `{"confirm_max_cost_usd": "..."}` (428 otherwise) |
| `GET /api/catalogs/{id}/suggestions` | Review queue; filter by `status` and `kind`, sort by `confidence_desc` or `confidence_asc` |
| `POST /api/suggestions/{id}/accept` | Apply a suggestion and re-run the rules; 409 if superseded, changed or already decided |
| `POST /api/suggestions/{id}/reject` | Reject, with an optional `{"reason": "..."}` |
| `POST /api/suggestions/shown` | Log `suggestion_shown` the first time the queue displays a suggestion |
| `POST /api/issues/{id}/dismiss` | Dismiss a judgment-based flag, with `{"reason": "..."}` |
| `POST /api/versions/{id}/recheck` | Re-run the rules, for example after the accepted lists change |
| `GET /api/policies` | Preferred suppliers, thresholds, and the suppliers and classes to choose from |
| `PUT` / `DELETE /api/policies/preferred/{class}` | Set or remove the preferred supplier for a 6-digit UNSPSC class (policy owner only) |
| `PUT` / `DELETE /api/policies/thresholds/{global or class}` | Set a threshold, `{"amount": "1000.00"}`, or remove a class override (policy owner only) |
| `GET /api/search?q=` | Ranked buy-ready items from all active catalogs, with badges and the reasons for each rank |
| `POST /api/items/{id}/select` | Log `item_selected`; returns the item and any preferred alternatives |
| `POST /api/requests/preview` | The approval decision for `{"item_id", "quantity"}`, before submission |
| `POST /api/requests` | Submit `{"item_id", "quantity", "item_token"}`; recalculated on the server; 409 if the item is superseded, changed or not buy-ready |
| `GET /api/metrics?window=all\|30d\|7d` | Metrics with definitions, numerators, denominators and sources; AI spend; the demo-data label |
| `GET /api/template.csv` | CSV template |
| `GET /api/events` | Event log |
