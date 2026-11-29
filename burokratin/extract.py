"""Extract exact passages and provenance. Paragraph numbering starts at 1."""
import re
from io import BytesIO
from docx import Document
from docx.oxml.ns import qn

HEADER=re.compile(r'^Соединение\s+([0-9]+)\s*$',re.I)
MASS=re.compile(r'LC\s*[–—-]?\s*MS\s*:\s*\[M\s*\+\s*H\]\s*[⁺+]\s*([0-9]+(?:[,.][0-9]+)?)',re.I)

def paragraphs(data):
    doc=Document(BytesIO(data)); rows=[]
    for i,p in enumerate(doc.paragraphs,1):
        images=[]
        for b in p._p.xpath('.//a:blip'):
            rid=b.get(qn('r:embed'))
            if rid and rid in doc.part.related_parts:
                part=doc.part.related_parts[rid]; images.append(part.blob)
        if p.text.strip() or images: rows.append({'p':i,'text':p.text.strip(),'images':images,'image_count':len(images)})
    return rows

def synthesis(data):
    records=[]; current=None; preamble=[]
    for p in paragraphs(data):
        match=HEADER.fullmatch(p['text'])
        if match:
            current={'id':int(match.group(1)),'heading_p':p['p'],'paragraphs':[]}; records.append(current)
        elif current is not None: current['paragraphs'].append(p)
        else: preamble.append(p)
    for rec in records:
        candidates=[]; yields=[]
        for p in rec['paragraphs']:
            t=p['text']
            for m in MASS.finditer(t): candidates.append({'value':float(m.group(1).replace(',','.')),'p':p['p']})
            m=re.search(rf'соединени[яе]\s+{rec["id"]}\b[^.]*?выход\s*[—–-]?\s*(\d+(?:[,.]\d+)?)\s*%',t,re.I)
            if m: yields.append({'value':float(m.group(1).replace(',','.')),'p':p['p']})
        # Final LC-MS must appear after a statement identifying the final compound.
        final_refs=[p['p'] for p in rec['paragraphs'] if re.search(rf'получил[а]?[^.]*?соединени[яе]\s+{rec["id"]}\b',p['text'],re.I)]
        after=[c for c in candidates if final_refs and c['p']>=final_refs[-1]]
        rec['lcms']=after[-1] if len(after)==1 else None
        rec['yield']=yields[-1] if len(yields)==1 else None
        rec['nmr']=[{'p':p['p'],'text':p['text']} for p in rec['paragraphs'] if rec['lcms'] and p['p']>=rec['lcms']['p'] and 'ЯМР' in p['text']]
    return records,preamble

def biology(data):
    return paragraphs(data)
