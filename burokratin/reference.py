"""Reference-only comparison: section keyword signals, not semantic equivalence."""
import re
from io import BytesIO
from pypdf import PdfReader
PATTERNS={'background':r'\bbackground\b|уровень техники','summary':r'\bsummary\b|сущность изобретения','structures':r'formula\s*\(|формул[аы]\s*\(','synthesis':r'synthesis|химическ\w+ синтез','biology':r'biological assays|биологическ\w+ исследован','claims':r'what is claimed|\bclaims\b|формула изобретения','abstract':r'\babstract\b|реферат','activity':r'IC\s*50|IC₅₀'}
def compare_reference(pdf, result):
    reader=PdfReader(BytesIO(pdf)); pages=len(reader.pages)
    if pages>300: raise ValueError('PDF exceeds 300 pages')
    found={k:[] for k in PATTERNS}; readable=0
    for i,page in enumerate(reader.pages,1):
        t=page.extract_text() or '';readable+=bool(t.strip())
        for key,pat in PATTERNS.items():
            if re.search(pat,t,re.I): found[key].append(i)
    return {'pages':pages,'readable_pages':readable,'signals':found,'comparison':compare_sections(found,result),'note':'Поиск текстовых маркеров, не экспертная оценка. PDF не используется для генерации и не заполняет пропуски.'}


def compare_sections(found, result):
    specs=[('background','Уровень техники','placeholder','Независимый поиск не выполнен'),('summary','Сущность','partial','Конечное структурное семейство'),('structures','Структуры','present' if result['molecules'] else 'missing','SDF'),('synthesis','Синтез','present' if result['synthesis'] else 'missing','Записка синтетика'),('biology','Биологические методики','present' if result['biology'] else 'missing','Записка биолога'),('activity','Результаты активности','missing','Численные результаты не извлечены'),('claims','Формула изобретения','partial' if result['families'] else 'missing','Конечный набор альтернатив; требуется экспертиза'),('abstract','Реферат','present','Шаблонный реферат')]
    return [{'key':k,'label':label,'draft_status':status,'basis':basis,'reference_pages':found[k]} for k,label,status,basis in specs]
