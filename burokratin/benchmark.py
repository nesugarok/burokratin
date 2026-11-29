"""Reproducible, targeted robustness checks on copies of the input. No external API."""
from io import BytesIO
from time import perf_counter
from hashlib import sha256
from collections import Counter
from docx import Document
from rdkit import Chem
from .chemistry import parse_sdf
from .extract import synthesis, MASS
from .verification import assignment


def candidates(records, rows, tolerance):
    return [{'synthesis_id':s['id'], 'candidates':[{'id':m['id']} for m in rows if s['lcms'] and m['mh'] is not None and abs(m['mh']-s['lcms']['value'])<=tolerance]} for s in records]


def run_benchmark(sdf, synth, report):
    rows=report['molecules']; records=report['synthesis']; tol=report['tolerance']; cases=[]
    def check(name, expected, fn):
        start=perf_counter()
        try:
            ok, observed=fn(); status='pass' if ok else 'fail'
        except Exception as exc:
            status='error'; observed=type(exc).__name__
        cases.append(dict(name=name,expected=expected,observed=observed,status=status,seconds=round(perf_counter()-start,4)))
    def permutation():
        import re
        blocks=re.findall(rb'.*?^\$\$\$\$[ \t]*\r?\n',sdf if sdf.endswith(b'\n') else sdf+b'\n',re.M|re.S)
        _, reordered, _=parse_sdf(b''.join(reversed(blocks)))
        def signature(rs):
            index={m['id']:m['smiles'] for m in rs}
            return {c['synthesis_id']:sorted(index[x['id']] for x in c['candidates']) for c in candidates(records,rs,tol)}
        ok=Counter(m['smiles'] for m in rows)==Counter(m['smiles'] for m in reordered) and signature(rows)==signature(reordered)
        return ok,f'{len(reordered)} структур; множества кандидатов '+('совпали' if ok else 'различаются')
    check('Перестановка SDF','Состав структур и кандидаты по SMILES неизменны',permutation)
    target=next((r for r in records if r['lcms']),None)
    def mutate(remove):
        if target is None: return False,'Нет исходной LC–MS для эксперимента'
        doc=Document(BytesIO(synth)); p=doc.paragraphs[target['lcms']['p']-1]; t=p.text
        matches=list(MASS.finditer(t)); m=matches[-1]
        if remove: p.text=t[:m.start()]+t[m.end():]
        else: p.text=t[:m.start(1)]+'999999'+t[m.end(1):]
        b=BytesIO();doc.save(b); modified,_=synthesis(b.getvalue()); rec=next(r for r in modified if r['id']==target['id'])
        cs=next(c for c in candidates(modified,rows,tol) if c['synthesis_id']==target['id'])
        ok=not cs['candidates'] and (rec['lcms'] is None if remove else rec['lcms'] is not None and rec['lcms']['value']==999999)
        return ok,f'Синтез {target["id"]}: LC–MS '+('отсутствует' if rec['lcms'] is None else str(rec['lcms']['value']))+f'; кандидатов {len(cs["candidates"])}'
    check('Подмена массы','Изменённая масса извлечена; кандидатов нет',lambda:mutate(False))
    check('Удаление LC–MS','Масса отсутствует; кандидатов нет',lambda:mutate(True))
    def duplicate():
        from copy import deepcopy
        if not records: return False,'Нет синтезов'
        cs=candidates(records+[deepcopy(records[0])],rows,tol); a=assignment(cs)
        return records[0]['id'] in a['excluded_duplicate_ids'],str(a['excluded_duplicate_ids'])
    check('Дублированный номер синтеза','Номер исключён из глобального сопоставления',duplicate)
    def structure():
        g=report['structural_check']['global']; ok=len(g['covered'])==len(rows) and not any(g[k] for k in ('missing','mismatches','unexpected_structures'))
        return ok,f'{len(g["covered"])}/{len(rows)}; неожиданных: {len(g["unexpected_structures"])}'
    check('Обратная сборка','Все исходные структуры восстановлены без лишних',structure)
    return {'cases':cases,'passed':sum(c['status']=='pass' for c in cases),'total':len(cases),'input_sha256':{'sdf':sha256(sdf).hexdigest(),'synthesis':sha256(synth).hexdigest()},'note':'Целевые проверки отдельных модулей на копиях входа, не независимая оценка точности, не сравнение с LLM. Перестановка проверяет кандидатов, а не предварительную нумерацию.'}
