from fastapi import FastAPI

from app import __version__

app = FastAPI(
    title="BuyReady API",
    version=__version__,
    description="Catalog quality and guided buying assistant. The model suggests, code decides.",
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}
