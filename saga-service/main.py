import uuid
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from src.definitions.router import definitionRouter
from src.sagas.router import sagaRouter
from src.tenants.router import tenantRouter
from src.utils.db import get_db
from src.utils.errors import register_error_handlers
from src.webhooks.router import webhookRouter

app = FastAPI(title="Harmony")
register_error_handlers(app)

app.include_router(tenantRouter)
app.include_router(definitionRouter)
app.include_router(sagaRouter)
app.include_router(webhookRouter)

@app.middleware("http")
async def add_request_id(request: Request, call_next):
    request.state.request_id = str(uuid.uuid7())
    response = await call_next(request)
    response.headers["X-Request-Id"] = request.state.request_id
    return response

@app.get("/healthz")
def healthz():
    return {"status": "ok"}

@app.get("/readyz")
def readyz(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ready"}

# the dashboard is plain files, mounted last so it never hides an API route
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="ui")
