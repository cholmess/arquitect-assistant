"""Fixed isolated entry point; raw untrusted IFC cannot select its own profile."""
from ifc_products_worker import run_worker
from ifc_product_scope import AUTHORED_PROFILE

if __name__=="__main__":
    run_worker(AUTHORED_PROFILE)
