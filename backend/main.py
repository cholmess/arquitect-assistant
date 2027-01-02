from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import uvicorn
from app.core import brand
from app.api import cabida_density_rules, cabida_planar_rules
from app.api import upload, calculate, validate, reports, coordination, cad_revision, plan_compiler, drawing_set, specialty_set, plan_source, site_design, permit_file, cad_base, anchor_revision, issue_assembly, project_reissue, issue_gate, release_closure, release_ledger, ifc_products, ifc_product_delta, project_review, ifc_closure_verification, receipt_inspect, ifc_cross_guid, office_mapping_profile, office_format_triage
from app.core.config import settings
from app.core.upload_admission import DocumentAdmissionMiddleware
from app.core.validation_errors import request_validation_error
from app.core.local_browser_origin import DEV_ORIGINS, LocalBrowserOriginMiddleware
from app.core.public_site import PublicSiteMiddleware, public_host

app = FastAPI(
    title=f"{brand.NAME} API",
    description="Producción y control documental; laboratorio de cabidas preliminares sin validación urbanística.",
    version="1.0.0"
)

app.add_exception_handler(RequestValidationError, request_validation_error)

# Limitar cargas documentales antes de parsear multipart; CORS queda por fuera.
app.add_middleware(DocumentAdmissionMiddleware)

# CORS sólo para los orígenes exactos del frontend local.
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(DEV_ORIGINS),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Rechazar solicitudes de navegador foráneas antes de CORS y de parsear cuerpos.
# En un servidor publicado, en cambio, nada se procesa sin saber quién lo pide.
if public_host():
    from app.api.shared_office import office
    app.add_middleware(PublicSiteMiddleware, host=public_host(), who=lambda key: office().who(key))
else:
    app.add_middleware(LocalBrowserOriginMiddleware)

# Incluir routers
app.include_router(upload.router, prefix="/api/v1/upload", tags=["upload"])
app.include_router(calculate.router, prefix="/api/v1/calculate", tags=["calculate"])
app.include_router(cabida_density_rules.router, prefix="/api/v1/calculate", tags=["calculate"])
app.include_router(cabida_planar_rules.router, prefix="/api/v1/calculate", tags=["calculate"])
app.include_router(validate.router, prefix="/api/v1/validate", tags=["validate"])
app.include_router(reports.router, prefix="/api/v1/reports", tags=["reports"])
app.include_router(coordination.router, prefix="/api/v1/coordination", tags=["coordination"])
app.include_router(cad_revision.router, prefix="/api/v1/cad-revision", tags=["cad-revision"])
app.include_router(drawing_set.router, prefix="/api/v1/drawing-set", tags=["drawing-set"])
app.include_router(plan_source.router, prefix="/api/v1/plan-source", tags=["plan-source"])
app.include_router(site_design.router, prefix="/api/v1/site-design", tags=["site-design"])
app.include_router(permit_file.router, prefix="/api/v1/permit-file", tags=["permit-file"])
app.include_router(specialty_set.router, prefix="/api/v1/specialty-set", tags=["specialty-set"])
app.include_router(plan_compiler.router, prefix="/api/v1/plan-compiler", tags=["plan-compiler"])
app.include_router(cad_base.router, prefix="/api/v1/cad-base", tags=["cad-base"])
app.include_router(anchor_revision.router, prefix="/api/v1/anchor-revision", tags=["anchor-revision"])
app.include_router(issue_assembly.router, prefix="/api/v1/issue-assembly", tags=["issue-assembly"])
app.include_router(project_reissue.router, prefix="/api/v1/project-reissue", tags=["project-reissue"])
app.include_router(issue_gate.router, prefix="/api/v1/issue-gate", tags=["issue-gate"])
app.include_router(release_closure.router, prefix="/api/v1/release-closure", tags=["release-closure"])
app.include_router(office_mapping_profile.router, prefix="/api/v1/office-mapping-profile", tags=["office-mapping-profile"])
app.include_router(office_format_triage.router, prefix="/api/v1/office-format-triage", tags=["office-format-triage"])
app.include_router(release_ledger.router, prefix="/api/v1/release-ledger", tags=["release-ledger"])
app.include_router(receipt_inspect.router, prefix="/api/v1/receipt-inspect", tags=["receipt-inspect"])
app.include_router(ifc_products.router, prefix="/api/v1/ifc-products", tags=["ifc-products"])
app.include_router(ifc_product_delta.router, prefix="/api/v1/ifc-product-delta", tags=["ifc-product-delta"])
app.include_router(ifc_cross_guid.router, prefix="/api/v1/ifc-cross-guid", tags=["ifc-cross-guid"])
app.include_router(ifc_closure_verification.router, prefix="/api/v1/ifc-closure-verification", tags=["ifc-closure-verification"])
app.include_router(project_review.router, prefix="/api/v1/project-review", tags=["project-review"])
# Default unmounted. Operator must opt in explicitly and configure TLS/private credentials.
from app.api.server_workspace import mount_if_enabled as mount_optional_workspace
mount_optional_workspace(app)
# Independent opt-in metadata-only V2 namespace; disabled unless operator explicitly enables it.
from app.api.server_workspace_v2 import mount_if_enabled as mount_optional_workspace_v2
mount_optional_workspace_v2(app)
# Shared projects keep models on this server; off unless the operator names a folder.
from app.api.shared_office import mount as mount_shared_office
mount_shared_office(app)
# Experimental, stateless Plus scenario evaluator; explicit local opt-in only.
from app.api.plus_feasibility import mount_if_enabled as mount_optional_plus
mount_optional_plus(app)

@app.get("/")
async def root():
    return {"message": f"{brand.NAME} API - Producción y control documental"}

@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": "1.0.0"}

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="127.0.0.1",
        port=8000,
        reload=True
    )
