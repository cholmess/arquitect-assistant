import ezdxf
import pytest

from app.core.native_model_evidence import expected_model_sha256,actual_model_sha256
from app.core.plan_compiler import generate_dxf
from app.core.cad_base import read_document

SOURCE='a'*64
ELEMENTS=[{"discipline":"arquitectura","type":"IfcWall","guid":"Wall","source_sha256":SOURCE,"step_id":1,
           "segments":[[(0,0),(5,0)],[(5,0),(5,.2)],[(5,.2),(0,.2)],[(0,.2),(0,0)]]}]
LABELS=[{"guid":"Room","name":"R1","label":"Bodega","source_sha256":SOURCE,"step_id":2,"anchor_m":[2.5,.1],"text_height_m":.1}]


def drawing():
    return read_document(generate_dxf(ELEMENTS,(0,0,5,.2),"N1","arquitectura",50,labels=LABELS))


def test_generated_lines_and_room_labels_reproduce_source_multiset():
    d=drawing();expected=expected_model_sha256(ELEMENTS,LABELS)
    assert actual_model_sha256(d,{'a.ifc':SOURCE})==expected
    # Source hash and STEP id are provenance, not content. Old bytes may retain
    # older exact IFC source mapping if geometry remains unchanged across editions.
    for e in d.modelspace():
        tags=e.get_xdata('ARQUITECT');e.set_xdata('ARQUITECT',[(1000,'b'*64),(1000,tags[1].value),(1071,99)])
    assert actual_model_sha256(d,{'a.ifc':'b'*64})==expected
    with pytest.raises(ValueError,match='procedencia|Procedencia'):actual_model_sha256(d,{'a.ifc':SOURCE})


@pytest.mark.parametrize("mutate",[
    lambda d:setattr(d.modelspace().query("TEXT")[0].dxf,"text","OTHER"),
    lambda d:setattr(d.modelspace().query("TEXT")[0].dxf,"height",.15),
    lambda d:d.modelspace().delete_entity(d.modelspace().query("TEXT")[0]),
    lambda d:setattr(d.modelspace().query("LINE")[0].dxf,"start",(0,.01)),
])
def test_model_content_mutations_change_independent_digest(mutate):
    d=drawing();mutate(d)
    assert actual_model_sha256(d,{'a.ifc':SOURCE})!=expected_model_sha256(ELEMENTS,LABELS)


def test_model_layer_hide_and_unsupported_entity_fail_closed():
    d=drawing();d.layers.get("arquitectura_IFCWALL").off()
    with pytest.raises(ValueError,match="Apariencia"):actual_model_sha256(d,{'a.ifc':SOURCE})
    d=drawing();d.modelspace().add_circle((0,0),.5)
    with pytest.raises(ValueError,match="ajena"):actual_model_sha256(d,{'a.ifc':SOURCE})
