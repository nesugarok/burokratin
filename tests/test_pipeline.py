from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile
import json
import pytest
from docx import Document
from rdkit import Chem
from rdkit.Chem import rdMolDescriptors
from fastapi.testclient import TestClient
from burokratin.pipeline import analyze
from burokratin.export import draft,json_report
from burokratin.ai import classify_biology
from app import app


def doc(*lines):
    d=Document()
    for line in lines: d.add_paragraph(line)
    b=BytesIO();d.save(b);return b.getvalue()

def sdf(*smiles):
    return ''.join(Chem.MolToMolBlock(Chem.MolFromSmiles(s))+'\n$$$$\n' for s in smiles).encode()

@pytest.fixture
def data():
    x=sdf('Cc1ccccc1','CCc1ccccc1','CCCc1ccccc1')
    mass=rdMolDescriptors.CalcExactMolWt(Chem.MolFromSmiles('Cc1ccccc1'))+1.007276466621
    y=doc('Соединение 1','Получил 1 г соединения 1, выход 90%.',f'LC–MS: [M+H]⁺ {mass:.2f}.','Соединение 2','Получил 2 г соединения 2, выход 80%.','LC–MS: [M+H]⁺ 999,9.')
    return x,y,doc('Метод исследования без численных результатов.')

def test_pipeline(data):
    r=analyze(*data)
    assert r['summary']=={'valid':3,'unique':3,'synthesis':2,'mass_pass':1,'mass_checked':2,'missing_synthesis':1}
    assert r['molecules'][0]['lcms']['p']==3
    assert r['molecules'][0]['yield']['value']==90
    assert r['molecules'][1]['mass_status']=='mismatch'
    assert r['scaffold']['reconstructed']==3
    assert r['ai']['status']=='disabled'
    assert any(x['code']=='activity_unverified' for x in r['issues'])

def test_no_final_mass(data):
    r=analyze(data[0],doc('Соединение 1','LC–MS: [M+H]⁺ 99,9.','Получил 1 г соединения 1.'),data[2])
    assert r['molecules'][0]['lcms'] is None

def test_duplicate_synthesis(data):
    r=analyze(data[0],doc('Соединение 1','Соединение 1'),data[2]);assert r['molecules'][0]['mapping']=='ambiguous'

def test_invalid(data):
    with pytest.raises(ValueError): analyze(b'',data[1],data[2])
    with pytest.raises(ValueError): analyze(*data,tolerance=0)

def test_exports(data):
    r=analyze(*data); d=Document(BytesIO(draft(r)))
    assert len(d.inline_shapes)>=3
    t='\n'.join(p.text for p in d.paragraphs)
    assert 'Черновик' in t and 'не сгенерированы' in t and 'Синтетик, абз. 3' in t
    j=json.loads(json_report(r));assert 'image' not in j['molecules'][0]

def test_ai_guard():
    def client(items):
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **_:SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({'items':items})))]))))
    rows=[{'p':1,'text':'метод'}]
    assert classify_biology(rows,'fake',client([{'p':1,'category':'cell'}]))['status']=='ok'
    assert classify_biology(rows,'fake',client([{'p':2,'category':'cell'}]))['status']=='failed'
    assert classify_biology(rows,'fake',client([{'p':1,'category':'invented'}]))['status']=='failed'

def test_web(data):
    c=TestClient(app);assert c.get('/').status_code==200
    files={k:(n,b) for k,n,b in zip(['sdf','synth','bio'],['a.sdf','b.docx','c.docx'],data)}
    assert c.post('/analyze',files=files,data={'ai_model':'test'}).status_code==400
    res=c.post('/analyze',files=files);assert res.status_code==200,res.text[:200]
    j=res.json();assert j['report']['summary']['valid']==3
    import base64
    with ZipFile(BytesIO(base64.b64decode(j['download']))) as z: assert set(z.namelist())=={'draft.docx','report.json','validation.docx'}

def test_mass_candidates_do_not_assert_identity():
    x=sdf('Cc1ccccc1','c1ccccc1C','CCc1ccccc1')
    mass=rdMolDescriptors.CalcExactMolWt(Chem.MolFromSmiles('Cc1ccccc1'))+1.007276466621
    r=analyze(x,doc('Соединение 1','Получил 1 г соединения 1.',f'LC–MS: [M+H]⁺ {mass:.3f}.'),doc('Методика'))
    assert r['mass_candidates'][0]['status']=='ambiguous_mass'
    assert [v['id'] for v in r['mass_candidates'][0]['candidates']]==[1,2]
    assert r['molecules'][0]['mapping']=='provisional_order'
    assert any(i['code']=='mass_ambiguous' for i in r['issues'])


def test_finite_family_no_unobserved_combinations(data):
    r=analyze(*data)
    observed={v['id']:tuple(sorted(v['fragments'])) for v in r['scaffold']['variants'] if v['reconstructed']}
    found={i:tuple(sorted(a['fragments'])) for f in r['families'] for a in f['alternatives'] for i in a['members']}
    assert found==observed
    assert sorted(i for g in r['subfamilies'] for i in g['members'])==[1,2,3]
    d=Document(BytesIO(draft(r)))
    assert any('Соединение по п.' in p.text for p in d.paragraphs)


def test_scheme_export_enabled_by_default(data):
    from PIL import Image
    d=Document();d.add_paragraph('Соединение 1'); im=BytesIO();Image.new('RGB',(100,50),'white').save(im,format='PNG');im.seek(0);d.add_picture(im)
    b=BytesIO();d.save(b)
    r=analyze(data[0],b.getvalue(),data[2]); assert r['scheme_count']==1
    assert r['synthesis'][0]['paragraphs'][0]['image_count']==1
    assert len(Document(BytesIO(draft(r))).inline_shapes)==len(Document(BytesIO(draft(r,include_schemes=False))).inline_shapes)+1


def test_editorial_guard():
    from burokratin.ai import rewrite_batch
    def fake(items):
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **_:SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({'items':items})))]))))
    rows=[{'p':1,'text':'Добавил 5 мл. Перемешивал 2 ч.'},{'p':2,'text':'Выход 10%.'}]
    result=rewrite_batch(rows,'fake',fake([{'p':1,'text':'Добавляли 5 мл. Перемешивали 2 ч.'},{'p':2,'text':'Выход составил 20%.'}]))
    assert result[0]['status']=='review_required'
    assert result[1]['status']=='rejected' and result[1]['text'] is None
    with pytest.raises(ValueError): rewrite_batch(rows,'fake',fake([{'p':1,'text':'5 мл 2 ч'},{'p':3,'text':'10%'}]))


def test_editorial_export_preserves_original(data):
    r=analyze(*data)
    r['editorial']={'status':'review_required','accepted':1,'synthesis':{'2':{'status':'review_required','text':'Получено 1 г соединения 1, выход 90%.'}},'biology':{}}
    t='\n'.join(p.text for p in Document(BytesIO(draft(r))).paragraphs)
    assert 'Получено 1 г соединения 1, выход 90%. [Синтетик, абз. 2; AI-редактура' in t
    assert json.loads(json_report(r))['synthesis'][0]['paragraphs'][0]['text']=='Получил 1 г соединения 1, выход 90%.'


def test_editorial_failure_retains_original(data):
    from burokratin.ai import rewrite_documents
    r=analyze(*data)
    out=rewrite_documents(r['synthesis'],r['biology'],'fake',object())
    assert out['status']=='failed' and out['unprocessed']>0 and not out['synthesis']


def test_offline_rules(data):
    from burokratin.ai import numeric_tokens
    r=analyze(*data)
    assert r['editorial']['status']=='rule_based'
    for rec in r['synthesis']:
        for p in rec['paragraphs']:
            x=r['editorial']['synthesis'].get(str(p['p']))
            if x: assert numeric_tokens(x['text'])==numeric_tokens(p['text']) and x['method']=='rules'
    assert r['ai']['status']=='disabled'

def test_separate_audit(data):
    from burokratin.export import audit_document
    r=analyze(*data)
    assert 'Приложение. Отчёт проверки' not in '\n'.join(p.text for p in Document(BytesIO(draft(r,include_audit=False))).paragraphs)
    assert 'Отчёт научной валидации' in Document(BytesIO(audit_document(r))).paragraphs[0].text

def test_local_failure(data,monkeypatch):
    from burokratin.local import LocalClient
    def fail(*a,**k): raise ConnectionError('offline')
    monkeypatch.setattr(LocalClient,'create',fail)
    r=analyze(*data,provider='ollama',ai_model='local',ai_edit=True)
    assert r['ai']['status']=='failed' and r['editorial']['status']=='rule_based'

def test_local_adapter_rejects_cloud():
    from burokratin.local import LocalClient
    with pytest.raises(ValueError): LocalClient().create(model='test-cloud',messages=[])

def test_reference_no_data_injection(data):
    from pypdf import PdfWriter
    from burokratin.reference import compare_reference
    w=PdfWriter();w.add_blank_page(width=100,height=100);b=BytesIO();w.write(b)
    r=analyze(*data);ref=compare_reference(b.getvalue(),r)
    assert ref['pages']==1 and ref['readable_pages']==0 and not any(ref['signals'].values())
    assert r['summary']['valid']==3


def test_global_assignment():
    from burokratin.verification import assignment
    r=assignment([{'synthesis_id':1,'candidates':[{'id':1},{'id':2}]},{'synthesis_id':2,'candidates':[{'id':2}]}])
    assert r['maximum_pairs']==2 and r['records'][0]['possible']==[1] and r['records'][0]['forced_under_assumption']


def test_global_assignment_ambiguous():
    from burokratin.verification import assignment
    r=assignment([{'synthesis_id':1,'candidates':[{'id':1}]},{'synthesis_id':2,'candidates':[{'id':1}]}])
    assert r['maximum_pairs']==1 and all(x['may_be_unmatched'] for x in r['records'])


def test_structural_roundtrip(data):
    r=analyze(*data)
    assert r['structural_check']['global']['covered']==[1,2,3]
    assert not r['structural_check']['global']['unexpected_structures']


def test_reference_comparison(data):
    from burokratin.reference import compare_sections,PATTERNS
    r=analyze(*data); c=compare_sections({k:[] for k in PATTERNS},r)
    assert next(x for x in c if x['key']=='activity')['draft_status']=='missing'

def test_benchmark(data):
    from burokratin.benchmark import run_benchmark
    r=analyze(*data)
    b=run_benchmark(data[0],data[1],r)
    assert b['passed']==b['total']==5, b
