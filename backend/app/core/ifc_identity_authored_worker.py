"""Fixed authored-metadata register + global exact Tag index worker."""
from ifc_products_worker import run_worker
from ifc_product_scope import AUTHORED_PROFILE

if __name__=="__main__":run_worker(AUTHORED_PROFILE,identity_index=True)
