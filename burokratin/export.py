from io import BytesIO
from base64 import b64decode
import json
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn


def clean_report(result):
    def clean(v):
        if isinstance(v,dict): return {k:clean(x) for k,x in v.items() if k not in {'image','core_image','images','fragment_images'}}
        if isinstance(v,list): return [clean(x) for x in v]
        return v
    return clean(result)

def json_report(result):
    return json.dumps(clean_report(result),ensure_ascii=False,indent=2).encode('utf-8')

def draft(result, title=None, include_schemes=True, include_audit=True):
    if title is None:
        bio_text=' '.join(p['text'] for p in result['biology'])
        title='Семейство малых молекул для исследования ингибирования USP1/UAF1' if 'USP1/UAF1' in bio_text else 'Семейство малых молекул для исследования биологической активности' 
    d=Document(); sec=d.sections[0]; sec.page_width=Cm(21);sec.page_height=Cm(29.7)
    sec.left_margin=Cm(2.4);sec.right_margin=Cm(2);sec.top_margin=Cm(2);sec.bottom_margin=Cm(2)
    for name in ['Normal','Title','Heading 1','Heading 2']:
        s=d.styles[name];s.font.name='Times New Roman';s.font.size=Pt(11 if name=='Normal' else 15 if name=='Heading 1' else 13 if name=='Heading 2' else 18)
        s.font.color.rgb=RGBColor(0,0,0)
    d.styles['Normal'].paragraph_format.space_after=Pt(5)
    for style_name in ('Title','Heading 1','Heading 2'):
        props=d.styles[style_name]._element.get_or_add_pPr()
        for border in props.xpath('./w:pBdr'): props.remove(border)
    d.add_heading('Проект патентной заявки',0);d.add_paragraph(title)
    d.add_paragraph('Черновик для научной и патентной экспертизы. Не предназначен для подачи без проверки. Номера SDF и синтезов сопоставлены предварительно по порядку.')
    d.add_heading('1. Область техники',1);d.add_paragraph('Исследование биологически активных малых молекул. Конкретная мишень и клеточная модель определяются предоставленной запиской биолога (раздел 5).')
    d.add_heading('2. Уровень техники',1);d.add_paragraph('[Требуется независимый патентный поиск, анализ новизны и изобретательского уровня. В MVP не выполнен.]')
    d.add_heading('3. Сущность и структурное семейство',1)
    sc=result['scaffold'];d.add_paragraph(f'Вычислительно выделенная общая подструктура: {sc["atoms"]} тяжёлых атомов; совпадение найдено для {sc["coverage"]} из {len(result["molecules"])} структур. Обратная сборка подтверждена для {sc.get("reconstructed",0)} структур. Это кандидат для описания семейства, а не юридически проверенная формула Маркуша.')
    if sc['timeout']: d.add_paragraph('Поиск MCS завершён по таймауту; максимальность не гарантирована.')
    if sc['variants']:
        v=sc['variants'][0];
        if v['core_image']: d.add_picture(BytesIO(b64decode(v['core_image'])),width=Cm(9))
        d.add_paragraph('Метки [n*] обозначают точки разреза; допускаются только наблюдавшиеся комбинации. SMARTS: '+sc.get('smarts',''))
    for f in result.get('families',[]):
        d.add_heading('Формула '+f['id']+' — конечный набор альтернатив',2)
        d.add_picture(BytesIO(b64decode(f['core_image'])),width=Cm(8))
        d.add_paragraph('Точки присоединения: '+(', '.join('R'+str(x) for x in f['sites']) or 'нет')+'. Номер R соответствует изотопной метке фиктивного атома [n*]. Каждая строка задаёт целостную комбинацию; произвольное смешивание запрещено.')
        t=d.add_table(rows=1,cols=2);t.style='Table Grid';t.rows[0].cells[0].text='Записи SDF';t.rows[0].cells[1].text='Наблюдаемая комбинация фрагментов (SMILES)'
        for alt in f['alternatives']:
            cells=t.add_row().cells;cells[0].text=', '.join(map(str,alt['members']));cells[1].text='; '.join(alt['fragments']) or 'Без заместителей'
            for img in alt.get('fragment_images',[]): cells[1].add_paragraph().add_run().add_picture(BytesIO(b64decode(img)),width=Cm(5))
    d.add_heading('Структурные подсемейства',2)
    for group in result.get('subfamilies',[]):
        d.add_paragraph(f'{group["id"]}: записи SDF '+', '.join(map(str,group['members']))+f'. MCS: {group["atoms"] if group["atoms"] is not None else "не рассчитан"}; обратная сборка: {group["reconstructed"] if group["reconstructed"] is not None else "не применимо"}. Группировка по обобщённой топологии каркаса (не доказательство общей активности).{" Поиск ограничен временем; максимальность не гарантирована." if group["timeout"] else ""}')
    for group in result.get('subfamilies',[]):
        for f in group['families']:
            d.add_heading(f'Подформула {group["id"]}-{f["id"]}',2)
            d.add_picture(BytesIO(b64decode(f['core_image'])),width=Cm(7))
            for alt in f['alternatives']:
                d.add_paragraph('SDF '+', '.join(map(str,alt['members']))+': '+('; '.join(alt['fragments']) or 'индивидуальная структура'))
    for row in result['molecules']:
        d.add_heading(f'Структура SDF {row["id"]}',2)
        d.add_picture(BytesIO(b64decode(row['image'])),width=Cm(8))
        d.add_paragraph(f'{row["formula"]}; SMILES: {row["smiles"]}')
        v=next((v for v in sc['variants'] if v['id']==row['id']),None)
        if v: d.add_paragraph('Каркас: '+v['core']+'; наблюдаемые фрагменты: '+('; '.join(v['fragments']) or 'нет'))
        exp=row['lcms'];d.add_paragraph(f'Расчётный [M+H]+: {row["mh"] if row["mh"] is not None else "не применимо"}; эксперимент: '+(f'{exp["value"]} (записка синтетика, абз. {exp["p"]})' if exp else 'нет однозначных данных'))
    edits=result.get('editorial',{})
    def source_paragraph(p,kind,label):
        proposal=edits.get(kind,{}).get(str(p['p']),{})
        if proposal.get('status')=='review_required':
            d.add_paragraph(f'{proposal["text"]} [{label}, абз. {p["p"]}; {"редактура по правилам" if proposal.get("method")=="rules" else "AI-редактура"}, требуется сверка]')
        else:
            d.add_paragraph(f'{p["text"]} [{label}, абз. {p["p"]}]')
    d.add_heading('4. Примеры синтеза',1)
    d.add_paragraph('Экспериментальные записи не интерпретируются как независимо подтверждённые результаты. Оригиналы сохранены в JSON; Редактура, если включена, требует сверки. Нумерация абзацев относится к исходному DOCX.')
    if edits.get('accepted'):
        d.add_paragraph('Редакторские варианты явно отмечены; исходные абзацы сохранены в JSON. Сравнение чисел не доказывает смысловую эквивалентность.')
    for rec in result['synthesis']:
        d.add_heading(f'Пример {rec["id"]}',2)
        for p in rec['paragraphs']:
            if p['text']: source_paragraph(p,'synthesis','Синтетик')
            if include_schemes:
                for img in p['images']:
                    try: d.add_picture(BytesIO(img),width=Cm(14))
                    except Exception: d.add_paragraph(f'[Схема в исходном абз. {p["p"]}; требуется ручная вставка.]')
            elif p['images']: d.add_paragraph(f'[Схема: исходный DOCX, абз. {p["p"]}.]')
    d.add_heading('5. Биологические исследования',1)
    groups=result['ai'].get('groups',{})
    labels={'enzyme':'Ферментативный анализ','cell':'Клеточный анализ','other':'Общие сведения / другое'}
    if groups:
        d.add_paragraph('Группировка абзацев предложена AI. Оригиналы сохранены в JSON.')
        for category in ('other','enzyme','cell'):
            entries=[p for p in result['biology'] if groups.get(p['p'])==category]
            if entries:
                d.add_heading(labels[category],2)
                for p in entries: source_paragraph(p,'biology','Биолог')
    else:
        for p in result['biology']:
            if p['text']: source_paragraph(p,'biology','Биолог')
    d.add_paragraph('[Таблица численных результатов и вывод об эффективности требуют проверки и дополнения. Результаты не сгенерированы.]')
    d.add_heading('6. Проект формулы изобретения',1)
    d.add_paragraph('Учебный проект пунктов. Новизна, единство изобретения, достаточность раскрытия и правовой объём не проверены.')
    number=0
    for f in result.get('families',[]):
        number+=1; parent=number
        d.add_paragraph(f'{number}. Соединение формулы {f["id"]}, в которой заместители определены одной из целостных комбинаций, приведённых ниже.')
        d.add_picture(BytesIO(b64decode(f['core_image'])),width=Cm(7))
        for alt in f['alternatives']:
            d.add_paragraph('Комбинация: '+('; '.join(alt['fragments']) or 'отсутствуют заместители')+'.')
        for group in result.get('subfamilies',[]):
            ids=sorted(set(group['members']) & set(f['members']))
            if not ids: continue
            number+=1
            d.add_paragraph(f'{number}. Соединение по п. {parent}, выбранное из следующих индивидуальных структур:')
            for row in result['molecules']:
                if row['id'] in ids:
                    d.add_picture(BytesIO(b64decode(row['image'])),width=Cm(5.5))
                    d.add_paragraph(f'Структура {row["id"]}.')
    if number==0: d.add_paragraph('[Не удалось построить проверяемое структурное семейство.]')
    d.add_paragraph('[Уточнить независимые и зависимые пункты, допустимые заместители и основания для заявляемого применения. Не расширять объём защиты автоматически.]')
    d.add_heading('7. Реферат',1)
    d.add_paragraph(f'Представлен проект описания семейства из {result["summary"]["unique"]} уникальных структур малых молекул, включающий вычислительный анализ и предоставленные экспериментальные методики. Биологический эффект требует подтверждения результатами измерений.')
    if not include_audit:
        out=BytesIO();d.save(out);return out.getvalue()
    d.add_heading('Приложение. Отчёт проверки (не часть формулы)',1)
    for candidate in result.get('mass_candidates',[]):
        d.add_paragraph(f'Синтез {candidate["synthesis_id"]}: кандидаты LC–MS — '+(', '.join(str(x['id']) for x in candidate['candidates']) or 'нет')+'. Идентичность не подтверждена.')
    for issue in result['issues']: d.add_paragraph(f'[{issue["level"].upper()}] {issue["message"]}')
    out=BytesIO();d.save(out);return out.getvalue()


def audit_document(result):
    d=Document(); d.styles['Normal'].font.name='Times New Roman'; d.styles['Normal'].font.size=Pt(11)
    d.add_heading('Отчёт научной валидации',0)
    d.add_paragraph('Не является частью патентной заявки. Сопоставление структур требует подтверждения.')
    for key,value in result['summary'].items(): d.add_paragraph(f'{key}: {value}')
    d.add_heading('Проверка LC–MS',1)
    t=d.add_table(rows=1,cols=4);t.style='Table Grid'
    for c,v in zip(t.rows[0].cells,['Синтез','Абзац','Кандидаты SDF','Статус']): c.text=v
    for r in result['mass_candidates']:
        for c,v in zip(t.add_row().cells,[r['synthesis_id'],r['source_p'],', '.join(str(x['id']) for x in r['candidates']),r['status']]): c.text=str(v)
    d.add_heading('Проверка структурных формул',1)
    check=result.get('structural_check',{})
    if check:
        d.add_paragraph(check['note'])
        for g in [dict(id='Общая формула',**check['global']),*check['groups']]:
            d.add_paragraph(f'{g["id"]}: восстановлено {len(g["covered"])}; пропуски {g["missing"]}; несоответствия {g["mismatches"]}.')
    a=result.get('mass_assignment',{})
    if a:
        d.add_heading('Глобальное сопоставление LC–MS',1);d.add_paragraph(a['note']);d.add_paragraph(f'Максимум пар: {a["maximum_pairs"]}.')
        for x in a['records']: d.add_paragraph(f'Синтез {x["synthesis_id"]}: {x["possible"]}; обязательное совпадение при гипотезе: {x["forced_under_assumption"]}.')
    d.add_heading('Замечания',1)
    for i in result['issues']: d.add_paragraph(f'{i["level"]}: {i["message"]}')
    d.add_heading('Сопоставление с образцом',1)
    ref=result.get('reference')
    if ref:
        d.add_paragraph(ref['note']); d.add_paragraph(f'Текст извлечён из {ref["readable_pages"]} / {ref["pages"]} страниц.')
        for x in ref.get('comparison',[]): d.add_paragraph(f'{x["label"]}: {x["draft_status"]}; {x["basis"]}.')
        for k,v in ref['signals'].items(): d.add_paragraph(f'{k}: '+(', '.join(map(str,v)) or 'не найдено'))
    else: d.add_paragraph('Образец не загружен.')
    b=BytesIO();d.save(b);return b.getvalue()
