"""Independent graph verification of finite structural alternatives and mass assignment."""
from rdkit import Chem


def verify_families(rows, families, subfamilies):
    expected={r['id']:r['smiles'] for r in rows}
    def verify(fs, members):
        found=set(); errors=[]; reconstructed=set()
        for f in fs:
            for alt in f['alternatives']:
                try:
                    p=Chem.MolzipParams(); p.label=Chem.MolzipLabel.Isotope
                    mol=Chem.MolFromSmiles('.'.join([f['core'],*alt['fragments']]))
                    rebuilt=Chem.molzip(mol,p) if alt['fragments'] else mol
                    smi=Chem.MolToSmiles(rebuilt,isomericSmiles=True)
                    reconstructed.add(smi)
                    for i in alt['members']:
                        if expected.get(i)==smi: found.add(i)
                        else: errors.append(i)
                except Exception: errors.extend(alt['members'])
        return {'covered':sorted(found), 'missing':sorted(set(members)-found), 'mismatches':sorted(set(errors)), 'unexpected_structures':sorted(reconstructed-set(expected.values())), 'alternatives':sum(len(f['alternatives']) for f in fs)}
    return {'global':verify(families,expected), 'groups':[{'id':g['id'],**verify(g['families'],g['members'])} for g in subfamilies], 'note':'Проверка точного восстановления наблюдаемых структур, не оценка юридического охвата или новизны.'}


def assignment(candidates):
    # Only unique synthesis headings can participate. One-to-one mapping is an explicit hypothesis.
    from collections import Counter
    counts=Counter(c['synthesis_id'] for c in candidates)
    graph={c['synthesis_id']:{x['id'] for x in c['candidates']} for c in candidates if counts[c['synthesis_id']]==1}
    def maximum(g):
        matched={}
        def augment(s,seen):
            for m in sorted(g[s]):
                if m in seen: continue
                seen.add(m)
                if m not in matched or augment(matched[m],seen):
                    matched[m]=s; return True
            return False
        for s in sorted(g): augment(s,set())
        return len(matched)
    size=maximum(graph); result=[]
    for s,ms in sorted(graph.items()):
        possible=[]
        for m in sorted(ms):
            reduced={k:v-{m} for k,v in graph.items() if k!=s}
            if 1+maximum(reduced)==size: possible.append(m)
        optional=maximum({k:v for k,v in graph.items() if k!=s})==size
        result.append({'synthesis_id':s,'possible':possible,'may_be_unmatched':optional,'forced_under_assumption':len(possible)==1 and not optional})
    return {'maximum_pairs':size,'records':result,'excluded_duplicate_ids':sorted(k for k,v in counts.items() if v>1),'note':'Гипотеза: каждой записи синтеза соответствует не более одной уникальной записи SDF и наоборот. Максимальное паросочетание по LC–MS не подтверждает идентичность.'}
