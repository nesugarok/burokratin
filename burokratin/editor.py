"""Conservative deterministic stylistic substitutions; never changes quantities."""
import re
from .ai import numeric_tokens
RULES={'добавил':'добавили','перемешивал':'перемешивали','растворил':'растворили','нагрел':'нагрели','охладил':'охладили','получил':'получили','отфильтровал':'отфильтровали','промыл':'промыли','высушил':'высушили','упарил':'упарили','экстрагировал':'экстрагировали','очистил':'очистили','использовал':'использовали','взял':'взяли','выдержал':'выдержали','нейтрализовал':'нейтрализовали','разбавил':'разбавили','погасил':'погасили','готовил':'готовили','подготовил':'подготовили','присоединил':'присоединили','проверял':'проверяли','оценивал':'оценивали','исследовал':'исследовали','выращивал':'выращивали','поддерживал':'поддерживали','пассировал':'пассировали','высевал':'высевали','вносил':'вносили','инкубировал':'инкубировали','регистрировал':'регистрировали','измерял':'измеряли','строил':'строили','обрабатывал':'обрабатывали','дал':'дали','замкнул':'замкнули','получал':'получали'}
PATTERN=re.compile(r'\b(?:'+'|'.join(RULES)+r')\b',re.I)
def edit(text):
    def replace(m):
        word=RULES[m[0].lower()]; return word.capitalize() if m[0][0].isupper() else word
    candidate=PATTERN.sub(replace,text)
    return candidate if numeric_tokens(candidate)==numeric_tokens(text) else text

def proposals(records,methods):
    out={'status':'rule_based','synthesis':{},'biology':{},'errors':[],'accepted':0,'rejected':0,'unprocessed':0}
    for kind,rows in [('synthesis',[p for r in records for p in r['paragraphs']]),('biology',methods)]:
        for p in rows:
            t=edit(p['text'])
            if t!=p['text']:
                out[kind][str(p['p'])]={'p':p['p'],'text':t,'status':'review_required','reason':None,'method':'rules'};out['accepted']+=1
    return out
