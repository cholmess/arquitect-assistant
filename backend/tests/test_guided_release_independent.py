"""Cross-guide exact scope and pending declaration tests on invented foodservice."""
import sys
from pathlib import Path

import pytest
from app.core import release_ledger as ledger,office_format_triage as triage
from app.core.release_closure import sha

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
from demo_foodservice_substitution import generate_inputs,run


@pytest.fixture(scope='module')
def prepared(tmp_path_factory):
    root=tmp_path_factory.mktemp('guided-independent-foodservice')
    inputs=root/'inputs';output=root/'output'
    generate_inputs(inputs);run(inputs,output)
    return inputs,output


def test_exact_source_locator_echo_and_header_scope(prepared):
    d,_=prepared
    for name,locator in [('consultant-equipment.xlsx',{'worksheet':'Equipment','header_row':2}),
                         ('dealer-quote-export.csv',{'delimiter':';'}),
                         ('specifier-table.docx',{'table_index':1,'header_row':1})]:
        raw=(d/name).read_bytes()
        info=triage.inspect(name,raw)
        assert info['selected_locator'] is None
        selected=triage.inspect(name,raw,{'locator':locator})
        assert selected['source_sha256']==sha(raw) and selected['selected_locator']==locator
        assert selected['selected_header_or_tags']['cells'] and not selected['approval_inferred']
    a=triage.inspect('consultant-equipment.xlsx',(d/'consultant-equipment.xlsx').read_bytes(),{'locator':{'worksheet':'Equipment','header_row':1}})
    b=triage.inspect('consultant-equipment.xlsx',(d/'consultant-equipment.xlsx').read_bytes(),{'locator':{'worksheet':'Equipment','header_row':2}})
    assert a['source_sha256']==b['source_sha256'] and a['selected_locator']!=b['selected_locator']
    assert a['selected_header_or_tags']!=b['selected_header_or_tags']


def test_pending_row_cannot_be_silently_overwritten_by_link_or_repeat(prepared):
    d,out=prepared
    c=(out/'closure.zip').read_bytes();g=(out/'metadata-gate.json').read_bytes();r=(d/'sheet-register.csv').read_bytes()
    good=(d/'change-links.csv').read_bytes()
    original=ledger.build(c,g,r,good)['manifest']
    assert original['status']=='human_drawing_review_required' and not original['professional_approval']
    pending=b'SYNTH-FS-A,model_token,,\n'
    # Both orderings (template-first, link-first) and repeated placeholder
    # are contradictory. Neither should collapse to a linked ledger.
    header,rest=good.split(b'\n',1)
    for raw in (good+pending,header+b'\n'+pending+rest,good+pending*1001):
        with pytest.raises(ValueError,match='pendiente|1000'):ledger.build(c,g,r,raw)
    template=ledger.template(c)['mapping_template_csv'].encode()
    pending_only=ledger.build(c,g,r,template)['manifest']
    assert pending_only['status']=='blocked' and pending_only['counts']['sheet_links']==0
    assert any(x['reason']=='missing_sheet_mapping' for x in pending_only['blockers'])
    with pytest.raises(ValueError,match='pendiente duplicado'):ledger.build(c,g,r,template+pending)


def test_physical_declaration_limit_counts_pending_before_filter(monkeypatch):
    changes={('A','model'):None,('B','model'):None}
    monkeypatch.setattr(ledger,'MAX_EDGES',2)
    header=b'canonical_id,field,sheet_id,sheet_revision\n'
    with pytest.raises(ValueError,match='1000'):
        ledger.mapping_rows(header+b'A,model,S1,R1\nA,model,S2,R1\nB,model,,\n',changes)
    assert len(ledger.mapping_rows(header+b'A,model,S1,R1\nB,model,,\n',changes))==1
