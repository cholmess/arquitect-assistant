"""Fixed, auditable IFC inventory profiles (not free-form class queries)."""
DEFAULT_PROFILE="products"
AUTHORED_PROFILE="authored_elements"
BASE_CLASSES=("IfcDoor","IfcWindow","IfcFurnishingElement","IfcDistributionElement","IfcTransportElement")
# Named, authored physical building-element families. IfcDistributionElement
# already includes segments, fittings, terminals and distribution controllers.
# Generic proxies, openings/voids, assemblies, annotations and spaces are not
# a safe substitute for explicitly classified physical element occurrences.
AUTHORED_ADDITIONS=("IfcWall","IfcCurtainWall","IfcSlab","IfcRoof","IfcBeam","IfcMember",
                    "IfcColumn","IfcPlate","IfcFooting","IfcCovering","IfcRailing",
                    "IfcStair","IfcStairFlight","IfcRamp","IfcRampFlight","IfcPile")
PROFILES={DEFAULT_PROFILE:BASE_CLASSES,AUTHORED_PROFILE:BASE_CLASSES+AUTHORED_ADDITIONS}


def classes_for(profile):
    if not isinstance(profile,str) or profile not in PROFILES:
        raise ValueError("Perfil IFC no admitido; elige productos o elementos clasificados (metadatos).")
    return PROFILES[profile]
