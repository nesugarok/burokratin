"""Local web demo. Do not expose publicly without authentication and resource limits."""
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile,ZIP_DEFLATED
import json, base64
from time import perf_counter
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from burokratin.pipeline import analyze
from burokratin.export import draft,json_report,clean_report,audit_document

app=FastAPI(title='Бюрократин', version='1.0.0')
@app.get('/',response_class=HTMLResponse)
def index(): return (Path(__file__).parent/'static/index.html').read_text(encoding='utf-8')

@app.post('/analyze')
def run(sdf:UploadFile=File(...), synth:UploadFile=File(...), bio:UploadFile=File(...), tolerance:float=Form(.2), ai_model:str=Form(''), consent:bool=Form(False), ai_edit:bool=Form(False), provider:str=Form("offline"), reference:UploadFile|None=File(None), benchmark:bool=Form(False)):
    if provider not in {"offline","ollama","openai"}: raise HTTPException(400,"Неизвестный режим")
    if ai_model and provider=="offline": raise HTTPException(400,"Выберите режим модели")
    if ai_model and provider=="openai" and not consent: raise HTTPException(400,'Подтвердите отправку текстов внешнему AI-провайдеру.')
    if ai_edit and not ai_model: raise HTTPException(400,'Для AI-редактуры укажите модель.')
    inputs=[]
    for f,suffix in [(sdf,'.sdf'),(synth,'.docx'),(bio,'.docx')]:
        if not (f.filename or '').lower().endswith(suffix): raise HTTPException(400,f'Ожидается {suffix}')
        b=f.file.read(20*1024*1024+1)
        if len(b)>20*1024*1024: raise HTTPException(413,'Файл больше 20 МБ')
        inputs.append(b)
    try:
        start=perf_counter()
        r=analyze(*inputs,tolerance=tolerance,ai_model=ai_model or None,ai_edit=ai_edit,provider=provider)
        if reference and reference.filename:
            if not reference.filename.lower().endswith(".pdf"): raise ValueError("Ожидается PDF")
            raw=reference.file.read(20*1024*1024+1)
            if len(raw)>20*1024*1024: raise ValueError("PDF больше 20 МБ")
            from burokratin.reference import compare_reference
            r["reference"]=compare_reference(raw,r)
        r["analysis_seconds"]=round(perf_counter()-start,3)
        if benchmark:
            from burokratin.benchmark import run_benchmark
            r["benchmark"]=run_benchmark(inputs[0],inputs[1],r)
        buf=BytesIO()
        with ZipFile(buf,'w',ZIP_DEFLATED) as z:
            z.writestr('draft.docx',draft(r,include_audit=False)); z.writestr('report.json',json_report(r)); z.writestr('validation.docx',audit_document(r))
            if benchmark: z.writestr('benchmark.json',json.dumps(r['benchmark'],ensure_ascii=False,indent=2))
        return JSONResponse({'report':clean_report(r),'images':{str(m['id']):m['image'] for m in r['molecules']},'core_image':next((v['core_image'] for v in r['scaffold']['variants'] if v['core_image']),None),'download':base64.b64encode(buf.getvalue()).decode()})
    except Exception as e: raise HTTPException(422,f'Обработка не выполнена: {type(e).__name__}') from e
