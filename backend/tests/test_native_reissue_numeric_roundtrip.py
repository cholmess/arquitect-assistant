"""JSON client loses integral-float spelling; do not invent sheet changes."""
import copy,json
import pytest
from app.core.native_reissue import inspect_package,preview_reissue,export_reissue,_preserve_prior_numeric_representation
from test_native_reissue import initial,changed

def browser_json(x):
    if type(x) is float and x.is_integer():return int(x)
    if isinstance(x,dict):return {k:browser_json(v) for k,v in x.items()}
    if isinstance(x,list):return [browser_json(v) for v in x]
    return x

def test_native_unchanged_float_spelling_restored_and_archive_bytes_exact():
    prior,files,cfg,template=initial();assert type(cfg['band_bottom']) is float
    wanted=changed(cfg);new=browser_json(wanted);assert type(new['band_bottom']) is int
    review=preview_reissue(prior,files,files,template,new);actions={a['discipline']:a['action'] for a in review['actions']}
    assert actions=={'arquitectura':'copied_unchanged','alcantarillado':'regenerated'}
    result=export_reissue(prior,files,files,template,new,review['confirmation_sha256']);a=inspect_package(prior);b=inspect_package(result)
    assert type(b['manifest']['config']['band_bottom']) is float and type(b['manifest']['config']['band_top']) is float
    s=a['sheets'][('Nivel 1','arquitectura')];assert all(a['files'][p]==b['files'][p] for p in s['files'])
    bad=browser_json(wanted);bad['band_top']=3.25
    with pytest.raises(ValueError,match='Actualiza explícitamente'):preview_reissue(prior,files,files,template,bad)
    forged=browser_json(wanted);forged['native_titleblock']['placement']['confirm_reserved_area']=1
    with pytest.raises(ValueError,match='cambiar plantilla'):preview_reissue(prior,files,files,template,forged)


def test_only_equal_numeric_types_not_bool_or_changed_values():
    old={'a':0.0,'b':1,'c':True,'d':[1.0,2.5],'e':3.0};new={'a':0,'b':1.0,'c':1,'d':[1,2],'extra':4}
    got=_preserve_prior_numeric_representation(old,new)
    assert set(got)==set(new) and type(got['a']) is float and type(got['b']) is int and type(got['c']) is int and type(got['d'][0]) is float and got['d'][1]==2 and type(got['d'][1]) is int
