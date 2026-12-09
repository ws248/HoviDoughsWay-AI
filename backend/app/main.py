from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.routes.auth import router as auth_router
from app.api.routes.autopilot import router as autopilot_router
from app.api.routes.database import router as database_router
from app.api.routes.scanner import router as scanner_router
from app.api.routes.workflows import router as workflows_router
from app.api.routes.connectors import router as connectors_router

app = FastAPI(
    title="HoviDoughsWay AI Revenue OS API",
    version="0.1.1",
    description="Autopilot control plane + revenue workflows + connectors",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
def health():
    return {"status": "ok", "service": "hovidoughsway-ai-revenue-os", "version": "0.1.1"}

app.include_router(autopilot_router)
app.include_router(auth_router)
app.include_router(database_router)
app.include_router(scanner_router)
app.include_router(workflows_router)
app.include_router(connectors_router)

from app.api.routes.inquiries import router as inquiries_router
app.include_router(inquiries_router)
