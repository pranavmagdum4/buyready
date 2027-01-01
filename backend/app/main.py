from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field, StrictInt

from app import __version__, buying, catalogs, metrics, suggestions
from app.config import RuleConfig, UploadLimits, default_rule_config
from app.db import Database
from app.ingest import SchemaError, template_csv
from app.providers import SuggestionProvider, provider_from_env

ROLES = {"supplier_catalog_manager", "employee_buyer", "policy_owner", "system"}


class DismissRequest(BaseModel):
    reason: str


class TargetItem(BaseModel):
    line_number: StrictInt = Field(ge=1)
    kind: str


class GenerateRequest(BaseModel):
    kinds: list[str] = Field(default_factory=lambda: list(suggestions.KINDS))
    # Optional: only these (line, kind) pairs, each of which must be flagged for that kind.
    targets: list[TargetItem] | None = Field(default=None, min_length=1, max_length=50)
    # Default: 10 items for paid providers, 100 for the free baseline.
    limit: int | None = Field(default=None, ge=1, le=500)
    # Paid providers only: the maximum cost the user saw and confirmed, as a decimal string.
    confirm_max_cost_usd: str | None = Field(default=None, max_length=20)


class RejectRequest(BaseModel):
    reason: str | None = None


class PreferredRequest(BaseModel):
    supplier_id: str = Field(max_length=100)


class ThresholdRequest(BaseModel):
    amount: str | int = Field(description='Decimal amount as a string, for example "1000.00"')


class SelectRequest(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    rank: int | None = None


class PurchaseRequest(BaseModel):
    """Only the item, the quantity and the token of the item the buyer saw. Any price, total or status
    the browser adds is ignored: the server recomputes everything."""
    item_id: StrictInt
    quantity: StrictInt
    item_token: str | None = Field(default=None, max_length=64)


class ShownRequest(BaseModel):
    suggestion_ids: list[int] = Field(max_length=1000)


def _role(header_value: str | None, default: str) -> str:
    role = (header_value or default).strip()
    if role not in ROLES:
        raise HTTPException(400, f"Unknown actor role '{role}'. Use one of: {', '.join(sorted(ROLES))}")
    return role


def create_app(db_path: str, rule_config: RuleConfig | None = None, limits: UploadLimits | None = None,
               provider_factory: Callable[[], SuggestionProvider] | None = None) -> FastAPI:
    app = FastAPI(
        title="BuyReady API",
        version=__version__,
        description="Catalog quality and guided buying assistant. The model suggests, code decides.",
    )
    app.state.db = Database(db_path)
    app.state.rule_config = rule_config or default_rule_config()
    app.state.limits = limits or UploadLimits()
    # The provider is built per request, so a missing key is reported on use, never at start-up.
    app.state.provider_factory = provider_factory or provider_from_env

    @app.exception_handler(SchemaError)
    def _schema_error(_: Request, exc: SchemaError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": {"code": exc.code, "message": exc.message}})

    @app.exception_handler(catalogs.NotFound)
    def _not_found(_: Request, exc: catalogs.NotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(catalogs.Conflict)
    def _conflict(_: Request, exc: catalogs.Conflict) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(catalogs.InvalidRequest)
    def _invalid(_: Request, exc: catalogs.InvalidRequest) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(suggestions.ProviderUnavailable)
    def _provider_unavailable(_: Request, exc: suggestions.ProviderUnavailable) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": f"Suggestion provider unavailable: {exc}"})

    @app.exception_handler(suggestions.ConfirmationRequired)
    def _confirm(_: Request, exc: suggestions.ConfirmationRequired) -> JSONResponse:
        return JSONResponse(status_code=428, content={"detail": {"message": str(exc), "preview": exc.preview}})

    @app.exception_handler(buying.Forbidden)
    def _forbidden(_: Request, exc: buying.Forbidden) -> JSONResponse:
        return JSONResponse(status_code=403, content={"detail": str(exc)})

    @app.exception_handler(buying.StaleItem)
    def _stale(_: Request, exc: buying.StaleItem) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": {"message": str(exc), "code": exc.code,
                                                                 "current": exc.current}})

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/api/template.csv", response_class=PlainTextResponse)
    def template() -> PlainTextResponse:
        return PlainTextResponse(template_csv(), media_type="text/csv",
                                 headers={"Content-Disposition": 'attachment; filename="buyready_template.csv"'})

    @app.post("/api/catalogs", status_code=201)
    async def upload_catalog(file: UploadFile = File(...), name: str = Form(""),
                             x_actor_role: str | None = Header(None)) -> dict:
        content = await file.read()
        return catalogs.create_catalog(app.state.db, name, file.filename or "", content, app.state.limits,
                                       app.state.rule_config, _role(x_actor_role, "supplier_catalog_manager"))

    @app.post("/api/catalogs/{catalog_id}/versions", status_code=201)
    async def upload_version(catalog_id: int, file: UploadFile = File(...),
                             x_actor_role: str | None = Header(None)) -> dict:
        content = await file.read()
        return catalogs.add_version(app.state.db, catalog_id, file.filename or "", content, app.state.limits,
                                    app.state.rule_config, _role(x_actor_role, "supplier_catalog_manager"))

    @app.get("/api/catalogs")
    def get_catalogs() -> list[dict]:
        return catalogs.list_catalogs(app.state.db)

    @app.get("/api/catalogs/{catalog_id}")
    def get_catalog(catalog_id: int) -> dict:
        return catalogs.get_catalog(app.state.db, catalog_id)

    @app.get("/api/catalogs/{catalog_id}/issues")
    def get_issues(catalog_id: int, version_id: int | None = None, issue_type: str | None = None,
                   severity: str | None = None, status: str | None = "open") -> list[dict]:
        return catalogs.list_issues(app.state.db, catalog_id, version_id, issue_type, severity,
                                    None if status == "all" else status)

    @app.get("/api/catalogs/{catalog_id}/items")
    def get_items(catalog_id: int, version_id: int | None = None) -> list[dict]:
        return catalogs.list_items(app.state.db, catalog_id, version_id)

    @app.post("/api/versions/{version_id}/recheck")
    def recheck(version_id: int, x_actor_role: str | None = Header(None)) -> dict:
        return catalogs.recheck(app.state.db, version_id, app.state.rule_config, _role(x_actor_role, "system"))

    @app.post("/api/issues/{issue_id}/dismiss")
    def dismiss(issue_id: int, body: DismissRequest, x_actor_role: str | None = Header(None)) -> dict:
        return catalogs.dismiss_issue(app.state.db, issue_id, body.reason, _role(x_actor_role, "policy_owner"))

    @app.get("/api/catalogs/{catalog_id}/export.csv")
    def export_csv(catalog_id: int, x_actor_role: str | None = Header(None)) -> Response:
        filename, text = catalogs.export_corrected_csv(app.state.db, catalog_id,
                                                       _role(x_actor_role, "supplier_catalog_manager"))
        return Response(text, media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    def _only(body: GenerateRequest) -> list[tuple[int, str]] | None:
        if body.targets is None:
            return None
        pairs = [(t.line_number, t.kind) for t in body.targets]
        if any(kind not in suggestions.KINDS for _, kind in pairs):
            raise HTTPException(400, f"Each target kind must be one of {list(suggestions.KINDS)}")
        if len(set(pairs)) != len(pairs):
            raise HTTPException(400, "The same line and kind is listed twice")
        return pairs

    def _kinds(body: GenerateRequest) -> tuple[str, ...]:
        if body.targets is not None:  # targets decide the kinds
            return tuple(k for k in suggestions.KINDS if any(t.kind == k for t in body.targets))
        unknown = set(body.kinds) - set(suggestions.KINDS)
        if unknown or not body.kinds:
            raise HTTPException(400, f"kinds must be a non-empty subset of {list(suggestions.KINDS)}")
        return tuple(k for k in suggestions.KINDS if k in body.kinds)

    @app.post("/api/catalogs/{catalog_id}/suggestions/preview")
    def preview_suggestions(catalog_id: int, body: GenerateRequest | None = None) -> dict:
        body = body or GenerateRequest()
        return suggestions.preview(app.state.db, app.state.provider_factory, catalog_id, app.state.rule_config,
                                   _kinds(body), body.limit, _only(body))

    @app.post("/api/catalogs/{catalog_id}/suggestions/generate")
    def generate_suggestions(catalog_id: int, body: GenerateRequest | None = None,
                             x_actor_role: str | None = Header(None)) -> dict:
        body = body or GenerateRequest()
        return suggestions.generate(app.state.db, app.state.provider_factory, catalog_id, app.state.rule_config,
                                    _role(x_actor_role, "policy_owner"), _kinds(body), body.limit,
                                    body.confirm_max_cost_usd, _only(body))

    @app.get("/api/catalogs/{catalog_id}/suggestions")
    def get_suggestions(catalog_id: int, status: str | None = "open", kind: str | None = None,
                        sort: str = "confidence_desc") -> dict:
        return suggestions.list_queue(app.state.db, catalog_id, app.state.rule_config, status, kind, sort)

    @app.post("/api/suggestions/shown")
    def suggestions_shown(body: ShownRequest, x_actor_role: str | None = Header(None)) -> dict:
        return suggestions.mark_shown(app.state.db, body.suggestion_ids, _role(x_actor_role, "policy_owner"))

    @app.post("/api/suggestions/{suggestion_id}/accept")
    def accept_suggestion(suggestion_id: int, x_actor_role: str | None = Header(None)) -> dict:
        return suggestions.accept(app.state.db, suggestion_id, app.state.rule_config,
                                  _role(x_actor_role, "policy_owner"))

    @app.post("/api/suggestions/{suggestion_id}/reject")
    def reject_suggestion(suggestion_id: int, body: RejectRequest | None = None,
                          x_actor_role: str | None = Header(None)) -> dict:
        return suggestions.reject(app.state.db, suggestion_id, (body or RejectRequest()).reason,
                                  _role(x_actor_role, "policy_owner"))

    # --- guided buying policy (F4) ---------------------------------------------------

    @app.get("/api/policies")
    def get_policies() -> dict:
        return buying.get_policy(app.state.db, app.state.rule_config)

    @app.put("/api/policies/preferred/{unspsc_class}")
    def put_preferred(unspsc_class: str, body: PreferredRequest, x_actor_role: str | None = Header(None)) -> dict:
        return buying.set_preferred(app.state.db, unspsc_class, body.supplier_id, _role(x_actor_role, "policy_owner"))

    @app.delete("/api/policies/preferred/{unspsc_class}")
    def delete_preferred(unspsc_class: str, x_actor_role: str | None = Header(None)) -> dict:
        return buying.remove_preferred(app.state.db, unspsc_class, _role(x_actor_role, "policy_owner"))

    @app.put("/api/policies/thresholds/{scope}")
    def put_threshold(scope: str, body: ThresholdRequest, x_actor_role: str | None = Header(None)) -> dict:
        return buying.set_threshold(app.state.db, scope, body.amount, _role(x_actor_role, "policy_owner"))

    @app.delete("/api/policies/thresholds/{scope}")
    def delete_threshold(scope: str, x_actor_role: str | None = Header(None)) -> dict:
        return buying.remove_threshold(app.state.db, scope, _role(x_actor_role, "policy_owner"))

    # --- buyer search and requests (F5) --------------------------------------------------

    @app.get("/api/search")
    def search(q: str = "", x_actor_role: str | None = Header(None)) -> dict:
        return buying.search(app.state.db, q, _role(x_actor_role, "employee_buyer"))

    @app.post("/api/items/{item_id}/select")
    def select_item(item_id: int, body: SelectRequest | None = None, x_actor_role: str | None = Header(None)) -> dict:
        body = body or SelectRequest()
        return buying.select(app.state.db, item_id, _role(x_actor_role, "employee_buyer"), body.query, body.rank)

    @app.post("/api/requests/preview")
    def preview_request(body: PurchaseRequest) -> dict:
        return buying.preview_request(app.state.db, body.item_id, body.quantity)

    @app.post("/api/requests", status_code=201)
    def submit_request(body: PurchaseRequest, x_actor_role: str | None = Header(None)) -> dict:
        return buying.submit_request(app.state.db, body.item_id, body.quantity, body.item_token,
                                     _role(x_actor_role, "employee_buyer"))

    @app.get("/api/requests")
    def get_requests() -> list[dict]:
        return buying.list_requests(app.state.db)

    # --- metrics (F6) --------------------------------------------------------------

    @app.get("/api/metrics")
    def get_metrics(window: str = "all") -> dict:
        return metrics.compute(app.state.db, window)

    @app.get("/api/events")
    def get_events(event_type: str | None = None) -> list[dict]:
        return catalogs.list_events(app.state.db, event_type)

    return app


load_dotenv(Path(__file__).resolve().parents[2] / ".env")
app = create_app(os.getenv("DATABASE_PATH", "buyready.db"))
