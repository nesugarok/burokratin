from collections import Counter
from .chemistry import parse_sdf, scaffold
from .extract import synthesis, biology
from .ai import classify_biology, rewrite_documents
from .family import finite_families, structural_families

def analyze(sdf, synth, bio, *, tolerance=0.2, ai_model=None, ai_edit=False, provider="offline"):
    if not 0 < tolerance <= 1: raise ValueError('Допуск должен быть >0 и ≤1 Да.')
    molecules,rows,issues=parse_sdf(sdf)
    records,preamble=synthesis(synth); methods=biology(bio)
    counts=Counter(r['id'] for r in records); unique={r['id']:r for r in records if counts[r['id']]==1}
    def issue(level,code,message): issues.append(dict(level=level,code=code,message=message))
    for r in rows:
        rec=unique.get(r['id']); r['mapping']='provisional_order' if rec else 'missing'
        if counts[r['id']]>1: r['mapping']='ambiguous'; issue('error','duplicate_synthesis',f'Дублирован заголовок синтеза {r["id"]}.')
        r['yield']=rec['yield'] if rec else None; r['lcms']=rec['lcms'] if rec else None
        r['mass_delta']=None; r['mass_status']='not_checked'
        if rec is None: issue('warning','missing_synthesis',f'Запись SDF {r["id"]}: отсутствует однозначное описание синтеза.'); continue
        if rec['lcms'] is None or r['mh'] is None: issue('warning','missing_mass',f'Запись {r["id"]}: нельзя проверить [M+H]+.'); continue
        delta=abs(rec['lcms']['value']-r['mh']); r['mass_delta']=round(delta,6); r['mass_status']='within_tolerance' if delta<=tolerance else 'mismatch'
        if delta>tolerance: issue('error','mass_mismatch',f'Запись {r["id"]}: расхождение масс {delta:.3f} Да.')
    for r in records:
        if r['id'] not in {x['id'] for x in rows}: issue('warning','orphan_synthesis',f'Синтез {r["id"]}: нет соответствующей записи SDF по номеру.')
    if preamble: issue('warning','unassigned_paragraphs','Есть абзацы химика до первого распознанного заголовка; они сохранены в отчёте.')
    if len({r['smiles'] for r in rows})<len(rows): issue('warning','duplicate_structure','В SDF обнаружены повторяющиеся канонические структуры.')
    issue('warning','mapping_unverified','Сопоставление по порядку записей предварительное; масса не отличает изомеры. Требуется ручное подтверждение структуры.')
    issue('warning','activity_unverified','В MVP численные результаты биоактивности не извлекаются. Проверьте и предоставьте таблицу измерений отдельно; значения не генерируются.')
    core=scaffold(molecules,rows)
    if core['timeout']: issue('warning','mcs_timeout','Поиск MCS ограничен временем; найденный каркас не гарантированно максимален.')
    if core.get('reconstructed',0)!=len(rows): issue('warning','core_rebuild','Не для всех структур подтверждена обратная сборка.')
    # Candidate matching never uses row order as proof of identity.
    candidates=[]
    for rec in records:
        exp=rec['lcms']
        ids=[{'id':r['id'],'delta':round(abs(r['mh']-exp['value']),6)} for r in rows
             if exp and r['mh'] is not None and abs(r['mh']-exp['value'])<=tolerance]
        status='missing_mass' if not exp else 'ambiguous_mass' if len(ids)>1 else 'single_mass_candidate' if ids else 'no_mass_candidate'
        candidates.append({'synthesis_id':rec['id'],'source_p':exp['p'] if exp else None,'candidates':ids,'status':status})
        if status=='ambiguous_mass': issue('warning','mass_ambiguous',f'Синтез {rec["id"]}: несколько кандидатов по массе: '+', '.join(str(x['id']) for x in ids)+'.')
    families=finite_families(core)
    subfamilies=structural_families(molecules,rows,core)
    from .verification import verify_families, assignment
    structural_check=verify_families(rows,families,subfamilies)
    mass_assignment=assignment(candidates)
    scheme_count=sum(len(p['images']) for rec in records for p in rec['paragraphs'])
    from .editor import proposals
    from .local import LocalClient
    client=LocalClient() if provider=="ollama" else None
    if provider=="offline": ai_model=None
    ai=classify_biology(methods,model=ai_model,client=client)
    if ai['status']=='failed': issue('warning','ai_failed','AI-классификация не выполнена; исходные абзацы сохранены.')
    editorial=rewrite_documents(records,methods,model=ai_model if ai_edit and ai['status']=='ok' else None,client=client)
    if not ai_model or editorial["status"] in {"failed","disabled"}:
        editorial=proposals(records,methods)
    if ai_edit and editorial['status']!='review_required': issue('warning','editorial_incomplete','AI-редактура выполнена не полностью или отключена; для остальных абзацев сохранён оригинал.')
    return {'provider':provider,'editorial':editorial,'molecules':rows,'synthesis':records,'preamble':preamble,'biology':methods,'scaffold':core,'issues':issues,'ai':ai,'tolerance':tolerance,
            'structural_check':structural_check,'mass_assignment':mass_assignment,'mass_candidates':candidates,'families':families,'subfamilies':subfamilies,'scheme_count':scheme_count,
            'summary':{'valid':len(rows),'unique':len({r['smiles'] for r in rows}),'synthesis':len(records),'mass_pass':sum(r['mass_status']=='within_tolerance' for r in rows),'mass_checked':sum(r['mass_status']!='not_checked' for r in rows),'missing_synthesis':sum(r['mapping']=='missing' for r in rows)}}
