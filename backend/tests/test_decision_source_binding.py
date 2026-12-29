import copy,json,subprocess,sys,zipfile
from pathlib import Path
import pytest
from app.core import decision_source_binding as op, release_closure as closure, office_literal_reverify as replay
ROOT=Path(__file__).resolve().parents[2]
NAME='decision-documental.txt'

def raw(x):return replay.canonical(x)

def fixture():
    with zipfile.ZipFile(ROOT/'frontend/public/examples/office-from-scratch/lumen-prueba-oficina.zip') as z:s=z.read(NAME)
    assert closure.sha(s)=='29d0d7524e41e1a926c73a1b76d4b84eedd855a7b820b7c061ae0b96c2c2e626'
    contract={'approved':True,'approved_by':'Coordinación DEMO Lumen','approval_ref':'DEMO-LUM-12-REV','changes':[{'id':'LUM-CTRL-08','field':'modelo_controlador','old':'DEMO-PRISMA-4','new':'DEMO-PRISMA-5','unit':'text','required_roles':['schedule','boq','spec_register']}]}
    selection={'schema':'decision-source-selection/v1','source_sha256':closure.sha(s),'contract_raw_sha256':closure.sha(raw(contract)),'relation_declared':True,'approved_by_line':3,'approval_ref_line':2,'changes':[{'id':'LUM-CTRL-08','field':'modelo_controlador','physical_line':5}]}
    return s,contract,selection

def bind(s,c,m):return op.bind(NAME,s,raw(c),raw(m))

def rebind(s,c,m):
    m['source_sha256']=closure.sha(s);m['contract_raw_sha256']=closure.sha(raw(c));return bind(s,c,m)

def test_actual_frozen_source_and_byte_offsets():
    s,c,m=fixture();r=bind(s,c,m)
    assert r['selected_literal_count']==7 and r['contract_sha256']==closure.digest(c)
    for evidence,vals in [(r['approved_by_evidence'],c),(r['approval_ref_evidence'],c),(r['changes'][0]['evidence'],c['changes'][0])]:
        assert closure.sha(s[evidence['line_start_byte']:evidence['line_end_byte_exclusive']])==evidence['line_sha256']
        for key,span in evidence['literals'].items():
            b=s[span['start_byte']:span['end_byte_exclusive']]
            assert b.decode()==vals[key] and closure.sha(b)==span['literal_sha256']
    assert all(r[k] is False for k in ['source_modified','contract_modified','authority_authenticated','authorization_semantically_verified','full_source_context_verified','roles_and_aliases_source_verified','professional_approval_authenticated','engineering_verified','project_reviewed','submitted'])
    assert op.verify(NAME,s,raw(c),raw(m),raw(r))==r
    assert r['receipt_sha256']==closure.digest({k:v for k,v in r.items() if k!='receipt_sha256'})

@pytest.mark.parametrize('what',['source','contract','mapping','filename','receipt','offset','approval','duplicate_json'])
def test_stale_rehashed_or_ambiguous_replay(what):
    s,c,m=fixture();r=bind(s,c,m);cr,mr,rr=raw(c),raw(m),raw(r);name=NAME
    if what=='source':s+=b'\n'
    if what=='contract':cr+=b'\n'
    if what=='mapping':mr+=b'\n'
    if what=='filename':name='same-text.txt'
    if what=='receipt':r['status']='approved';rr=raw(r)
    if what=='offset':r['changes'][0]['evidence']['literals']['old']['start_byte']+=1
    if what=='approval':r['professional_approval_authenticated']=True
    if what in ('offset','approval'):
        r['receipt_sha256']=closure.digest({k:v for k,v in r.items() if k!='receipt_sha256'});rr=raw(r)
    if what=='duplicate_json':mr=mr[:-1]+b',"relation_declared":true}'
    with pytest.raises(ValueError):op.verify(name,s,cr,mr,rr)

@pytest.mark.parametrize('what',['old_substring','id_substring','field_substring','unit_substring','duplicate_old','duplicate_line','wrong_line','reused_line','unknown_change','no_relation','missing_change','duplicate_change','control','invalid_utf8','too_big','unit_decimal','unicode_minus'])
def test_exact_failures(what):
    s,c,m=fixture()
    if what=='old_substring':s=s.replace(b'DEMO-PRISMA-4 pasa',b'DEMO-PRISMA-40 pasa')
    if what=='id_substring':s=s.replace(b'LUM-CTRL-08,',b'LUM-CTRL-08.v2,')
    if what=='field_substring':s=s.replace(b'modelo_controlador:',b'otro_modelo_controlador:')
    if what=='unit_substring':s=s.replace(b'campo: text.',b'campo: texto.')
    if what=='duplicate_old':s=s.replace(b'DEMO-PRISMA-4 pasa',b'DEMO-PRISMA-4 DEMO-PRISMA-4 pasa')
    if what=='duplicate_line':s+=s.splitlines()[4]+b'\n'
    if what=='wrong_line':m['changes'][0]['physical_line']=6
    if what=='reused_line':m['approval_ref_line']=3
    if what=='unknown_change':m['changes'][0]['id']='OTHER'
    if what=='no_relation':m['relation_declared']=False
    if what=='missing_change':m['changes']=[]
    if what=='duplicate_change':c['changes']*=2;m['changes']*=2
    if what=='control':s=s.replace(b'DEMO-PRISMA-4',b'DEMO-PRISMA-4\xe2\x80\xae')
    if what=='invalid_utf8':s+=b'\xff'
    if what=='too_big':s+=b'x'*op.MAX_SOURCE
    if what in ('unit_decimal','unicode_minus'):
        c['changes'][0]['old']='4';s=s.replace(b'DEMO-PRISMA-4 pasa',('4,5 pasa' if what=='unit_decimal' else '−4 pasa').encode())
    with pytest.raises(ValueError):rebind(s,c,m)

def test_declared_relation_is_not_negation_or_order_understanding():
    s,c,m=fixture();s=s.replace(b'DEMO-PRISMA-4 pasa a DEMO-PRISMA-5',b'NO cambiar DEMO-PRISMA-5 a DEMO-PRISMA-4')
    r=rebind(s,c,m)
    assert r['status']=='declared_decision_literals_observed_review_required'
    assert not r['authorization_semantically_verified'] and not r['full_source_context_verified']


def test_crlf_and_multiple_distinct_changes():
    s,c,m=fixture();s=s.replace(b'\n',b'\r\n');c['changes'].append({'id':'OTHER','field':'height','old':'120','new':'130','unit':'mm','required_roles':['schedule']})
    s+=b'OTHER height 120 to 130 mm\r\n';m['changes'].append({'id':'OTHER','field':'height','physical_line':17})
    r=rebind(s,c,m);assert r['selected_change_count']==2
    for change in r['changes']:
        for k,v in change['evidence']['literals'].items():assert s[v['start_byte']:v['end_byte_exclusive']].decode()==next(x for x in c['changes'] if x['id']==change['id'])[k]


def test_cli_actual_frozen_source_no_overwrite(tmp_path):
    s,c,m=fixture();p=tmp_path/NAME;contract=tmp_path/'contract.json';selection=tmp_path/'selection.json';receipt=tmp_path/'receipt.json'
    p.write_bytes(s);contract.write_bytes(raw(c));selection.write_bytes(raw(m))
    cmd=[sys.executable,str(ROOT/'scripts/decision_source_binding.py'),str(p),str(contract),str(selection)]
    assert subprocess.run(cmd+['--output',str(receipt)],capture_output=True).returncode==0
    assert receipt.read_bytes()==raw(bind(s,c,m))
    assert subprocess.run(cmd+['--verify',str(receipt)],capture_output=True).returncode==0
    assert subprocess.run(cmd+['--output',str(p)],capture_output=True).returncode!=0 and p.read_bytes()==s


@pytest.mark.parametrize('subtoken',['.4',',4','＋4','₋4','٫4','4٫5','4٬5','1’4',"1'4",'4%','€4','4°','±4'])
def test_numeric_literal_must_not_be_subtoken(subtoken):
    s,c,m=fixture();c['changes'][0]['old']='4';s=s.replace(b'DEMO-PRISMA-4 pasa',(subtoken+' pasa').encode())
    with pytest.raises(ValueError,match='Literal missing or ambiguous'):rebind(s,c,m)

def test_plain_number_sentence_punctuation_and_exact_utf8_offsets():
    s,c,m=fixture();c['changes'][0]['old']='4';s=s.replace(b'DEMO-PRISMA-4 pasa',b'"4" pasa')
    r=rebind(s,c,m);span=r['changes'][0]['evidence']['literals']['old'];assert s[span['start_byte']:span['end_byte_exclusive']]==b'4'
    assert op.verify(NAME,s,raw(c),raw(m),raw(r))==r

def test_ascii_filename_and_real_physical_line_limit():
    s,c,m=fixture()
    with pytest.raises(ValueError,match='Simple .txt'):op.bind('ſource.txt',s,raw(c),raw(m))
    real_lines=len(s.splitlines())
    # Exactly 5000 real LF-terminated lines; final delimiter is not another.
    s+=b'x\n'*(op.MAX_LINES-real_lines)
    assert len(s.splitlines())==op.MAX_LINES
    assert rebind(s,c,m)['selected_literal_count']==7
    with pytest.raises(ValueError,match='too many lines'):rebind(s+b'x\n',c,m)

def test_cli_fifo_symlink_hardlink_private_output(tmp_path):
    import os
    s,c,m=fixture();p=tmp_path/NAME;contract=tmp_path/'contract.json';selection=tmp_path/'selection.json';receipt=tmp_path/'receipt.json'
    p.write_bytes(s);contract.write_bytes(raw(c));selection.write_bytes(raw(m))
    cli=[sys.executable,str(ROOT/'scripts/decision_source_binding.py')]
    fifo=tmp_path/'fifo.txt';os.mkfifo(fifo)
    r=subprocess.run(cli+[str(fifo),str(contract),str(selection),'--output',str(receipt)],capture_output=True,timeout=10)
    assert r.returncode!=0 and b'archivo regular' in r.stderr and not receipt.exists()
    cmd=cli+[str(p),str(contract),str(selection)]
    receipt.symlink_to(tmp_path/'missing.json')
    r=subprocess.run(cmd+['--output',str(receipt)],capture_output=True,timeout=10)
    assert r.returncode!=0 and receipt.is_symlink() and not (tmp_path/'missing.json').exists()
    receipt.unlink();os.link(p,receipt)
    r=subprocess.run(cmd+['--output',str(receipt)],capture_output=True,timeout=10)
    assert r.returncode!=0 and receipt.read_bytes()==s
    receipt.unlink()
    r=subprocess.run(cmd+['--output',str(receipt)],capture_output=True,timeout=10)
    assert r.returncode==0,r.stderr
    assert receipt.stat().st_mode&0o777==0o600 and receipt.read_bytes()==raw(bind(s,c,m))
    assert p.read_bytes()==s and contract.read_bytes()==raw(c) and selection.read_bytes()==raw(m)
    assert not list(tmp_path.glob('.decision-binding-*'))

def test_cli_detects_path_replacement_equal_length(tmp_path,monkeypatch):
    import os,importlib.util
    module_spec=importlib.util.spec_from_file_location('decision_cli',ROOT/'scripts/decision_source_binding.py')
    cli=importlib.util.module_from_spec(module_spec);module_spec.loader.exec_module(cli)
    path=tmp_path/'source.txt';path.write_bytes(b'abcd');replacement=tmp_path/'replacement';replacement.write_bytes(b'wxyz')
    actual=os.fdopen
    class ReplacingReader:
        def __init__(self,fd,mode):self.handle=actual(fd,mode)
        def __enter__(self):return self
        def __exit__(self,*_):self.handle.close()
        def fileno(self):return self.handle.fileno()
        def read(self,n):
            before=self.handle.read(n);os.replace(replacement,path);return before
    monkeypatch.setattr(cli.os,'fdopen',ReplacingReader)
    with pytest.raises(ValueError,match='Archivo cambió'):cli.read(path,32)


def test_result_mutation_cannot_poison_independent_replay_limitations():
    s,c,m=fixture();r=bind(s,c,m);expected=list(op.LIMITATIONS)
    r['limitations'][0]='Forged prior semantic authorization verified'
    r['receipt_sha256']=closure.digest({k:v for k,v in r.items() if k!='receipt_sha256'})
    assert op.LIMITATIONS==expected
    with pytest.raises(ValueError,match='does not reproduce'):op.verify(NAME,s,raw(c),raw(m),raw(r))
    assert bind(s,c,m)['limitations']==expected
