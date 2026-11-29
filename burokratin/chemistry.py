"""Deterministic molecular analysis. No LLM chemistry calculations."""
from io import BytesIO
from rdkit import Chem, DataStructs
from rdkit.Chem import rdMolDescriptors, rdFMCS, Draw, rdFingerprintGenerator, AllChem
import base64

PROTON_MASS = 1.007276466621

def picture(mol):
    m = Chem.Mol(mol)
    AllChem.Compute2DCoords(m)
    out = BytesIO()
    Draw.MolToImage(m, size=(600, 340)).save(out, format='PNG')
    return base64.b64encode(out.getvalue()).decode('ascii')

def parse_sdf(data):
    molecules, rows, issues = [], [], []
    for i, m in enumerate(Chem.ForwardSDMolSupplier(BytesIO(data)), 1):
        if m is None:
            issues.append({'level':'error','code':'invalid_sdf','message':f'Запись SDF {i} не прочитана.'})
            continue
        smi = Chem.MolToSmiles(m, isomericSmiles=True)
        mass = rdMolDescriptors.CalcExactMolWt(m)
        eligible = Chem.GetFormalCharge(m) == 0 and len(Chem.GetMolFrags(m)) == 1
        rows.append({'id':i,'name':m.GetProp('_Name') if m.HasProp('_Name') else '', 'smiles':smi,
                     'formula':rdMolDescriptors.CalcMolFormula(m),'exact_mass':round(mass,6),
                     'mh':round(mass+PROTON_MASS,6) if eligible else None,'image':picture(m),
                     'source':f'SDF, запись {i}'})
        molecules.append(m)
    if not rows: raise ValueError('SDF не содержит валидных структур.')
    return molecules, rows, issues

def scaffold(molecules, rows, timeout=15):
    params=rdFMCS.MCSParameters(); params.Timeout=timeout
    params.AtomTyper=rdFMCS.AtomCompare.CompareElements
    params.BondTyper=rdFMCS.BondCompare.CompareOrderExact
    params.AtomCompareParameters.MatchValences=True
    params.AtomCompareParameters.RingMatchesRingOnly=True
    params.AtomCompareParameters.CompleteRingsOnly=True
    params.BondCompareParameters.RingMatchesRingOnly=True
    params.BondCompareParameters.CompleteRingsOnly=True
    result=rdFMCS.FindMCS(molecules,params)
    query=Chem.MolFromSmarts(result.smartsString) if result.numAtoms else None
    if query is None: return {'atoms':0,'timeout':bool(result.canceled),'variants':[],'coverage':0,'reconstructed':0,'similarity':[]}
    variants=[]
    for m,row in zip(molecules,rows):
        matches=m.GetSubstructMatches(query,uniquify=True)
        if not matches: continue
        match=matches[0]; index={atom:i+1 for i,atom in enumerate(match)}
        # Same label per cut at both ends; preserve multi-attachment patterns.
        cuts=[]; labels=[]; positions=[]
        for bond in m.GetBonds():
            a,b=bond.GetBeginAtomIdx(),bond.GetEndAtomIdx()
            if (a in index) != (b in index):
                pos=index[a] if a in index else index[b]
                cuts.append(bond.GetIdx()); labels.append((len(cuts),len(cuts))); positions.append(pos)
        if cuts:
            fragmented=Chem.FragmentOnBonds(m,cuts,dummyLabels=labels)
            try: frags=Chem.GetMolFrags(fragmented,asMols=True)
            except Exception: continue
            # Core fragment is the one that contains all matched atoms (original atom indices).
            atomgroups=Chem.GetMolFrags(fragmented)
            core_index=next((i for i,g in enumerate(atomgroups) if set(match).issubset(g)),None)
            if core_index is None: continue
            core=Chem.MolToSmiles(frags[core_index]); other=[Chem.MolToSmiles(f) for i,f in enumerate(frags) if i!=core_index]
            params=Chem.MolzipParams(); params.label=Chem.MolzipLabel.Isotope
            try:
                serialized=Chem.MolFromSmiles(".".join([core,*other]))
                rebuilt=Chem.molzip(serialized,params)
                reconstructed=Chem.MolToSmiles(rebuilt,isomericSmiles=True)==row['smiles']
            except Exception: reconstructed=False
            core_image=picture(frags[core_index]) if not variants else None
        else:
            core=row['smiles']; other=[]; reconstructed=True; core_image=picture(m) if not variants else None
        variants.append({'id':row['id'],'core':core,'fragments':other,'positions':positions,
                         'reconstructed':reconstructed,'ambiguous_match':len(matches)>1,'core_image':core_image})
    gen=rdFingerprintGenerator.GetMorganGenerator(radius=2,fpSize=2048)
    fps=[gen.GetFingerprint(m) for m in molecules]
    similarity=[[round(DataStructs.TanimotoSimilarity(a,b),3) for b in fps] for a in fps]
    return {'atoms':result.numAtoms,'smarts':result.smartsString,'timeout':bool(result.canceled),
            'coverage':len(variants),'reconstructed':sum(v['reconstructed'] for v in variants),
            'variants':variants,'similarity':similarity}
