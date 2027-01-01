from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field

from app import __version__, catalogs, suggestions
from app.config import RuleConfig, UploadLimits, default_rule_config
from app.db import Database
from app.ingest import SchemaError, template_csv
from app.providers import SuggestionProvider, provider_from_env

ROLES = {"supplier_catalog_manager", "employee_buyer", "policy_owner", "system"}


class DismissRequest(BaseModel):
    reason: str


class GenerateRequest(BaseModel):
    kinds: list[str] = Field(default_factory=lambda: list(suggestions.KINDS))
    limit: int = Field(default=suggestions.DEFAULT_LIMIT, ge=1, le=500)


class RejectRequest(BaseModel):
    reason: str | None = None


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

    @app.post("/api/catalogs/{catalog_id}/suggestions/generate")
    def generate_suggestions(catalog_id: int, body: GenerateRequest | None = None,
                             x_actor_role: str | None = Header(None)) -> dict:
        body = body or GenerateRequest()
        unknown = set(body.kinds) - set(suggestions.KINDS)
        if unknown or not body.kinds:
            raise HTTPException(400, f"kinds must be a non-empty subset of {list(suggestions.KINDS)}")
        kinds = tuple(k for k in suggestions.KINDS if k in body.kinds)
        return suggestions.generate(app.state.db, app.state.provider_factory, catalog_id, app.state.rule_config,
                                    _role(x_actor_role, "policy_owner"), kinds, body.limit)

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

    @app.get("/api/events")
    def get_events(event_type: str | None = None) -> list[dict]:
        return catalogs.list_events(app.state.db, event_type)

    return app


load_dotenv(Path(__file__).resolve().parents[2] / ".env")
app = create_app(os.getenv("DATABASE_PATH", "buyready.db"))
