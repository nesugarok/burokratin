"""Finite, verified representation of observed molecules; no extrapolated combinations."""
from collections import defaultdict
from rdkit import Chem
from rdkit.Chem.Scaffolds import MurckoScaffold
from .chemistry import scaffold, picture


def finite_families(core):
    groups = defaultdict(list)
    for variant in core['variants']:
        if variant['reconstructed']:
            groups[variant['core']].append(variant)
    families = []
    for i, (smi, variants) in enumerate(groups.items(), 1):
        mol = Chem.MolFromSmiles(smi)
        sites = sorted(a.GetIsotope() for a in mol.GetAtoms() if a.GetAtomicNum() == 0)
        # Whole tuples are alternatives, not independently selectable substituents.
        alts = defaultdict(list)
        for v in variants:
            alts[tuple(sorted(v['fragments']))].append(v['id'])
        families.append({'id': f'F{i}', 'core': smi, 'sites': sites,
                         'core_image': picture(mol), 'members': sorted(v['id'] for v in variants),
                         'alternatives': [{'fragments':list(f), 'members':ids, 'fragment_images':[picture(Chem.MolFromSmiles(x)) for x in f]} for f,ids in alts.items()]})
    return families


def structural_families(molecules, rows, global_core):
    groups = defaultdict(list)
    for m, row in zip(molecules, rows):
        try:
            topology = Chem.MolToSmiles(MurckoScaffold.MakeScaffoldGeneric(MurckoScaffold.GetScaffoldForMol(m)))
        except Exception:
            topology = None
        groups[topology].append((m,row))
    result = []
    for i, (topology, entries) in enumerate(groups.items(), 1):
        members = [r['id'] for _,r in entries]
        if len(entries) == len(rows):
            c = global_core
        elif len(entries) == 1:
            c = {'atoms':entries[0][0].GetNumHeavyAtoms(),'timeout':False,'reconstructed':1,'variants':[{'id':members[0],'core':entries[0][1]['smiles'],'fragments':[],'reconstructed':True}]}
        else:
            c = scaffold([m for m,_ in entries], [r for _,r in entries], timeout=4) if i <= 12 else None
        result.append({'id':f'G{i}', 'topology':topology, 'members':members,
                       'atoms':c['atoms'] if c else None, 'timeout':c['timeout'] if c else False,
                       'reconstructed':c['reconstructed'] if c else None,
                       'families':finite_families(c) if c else []})
    return result
