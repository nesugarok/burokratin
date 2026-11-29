"""CLI: python main.py --sdf ... --synth ... --bio ..."""
import argparse
from pathlib import Path
from burokratin.pipeline import analyze
from burokratin.export import draft,json_report,audit_document

def main():
    p=argparse.ArgumentParser(description='Бюрократин — научный прототип')
    for name in ('sdf','synth','bio'): p.add_argument('--'+name,required=True,type=Path)
    p.add_argument('--out',type=Path,default=Path('output')); p.add_argument('--tolerance',type=float,default=0.2)
    p.add_argument('--reference',type=Path)
    p.add_argument('--benchmark',action='store_true',help='Выполнить целевые проверки на копиях данных')
    p.add_argument('--provider',choices=['offline','ollama','openai'],default='offline')
    p.add_argument('--ai-model',default=None,help='Явное согласие отправить текст биолога в OpenAI; требуется OPENAI_API_KEY')
    p.add_argument('--ai-edit',action='store_true',help='Разрешить отправку также записки синтетика для AI-редактуры')
    p.add_argument('--include-schemes',action=argparse.BooleanOptionalAction,default=True)
    args=p.parse_args();
    if args.ai_edit and not args.ai_model: p.error('--ai-edit требует --ai-model')
    inputs=[getattr(args,n).read_bytes() for n in ('sdf','synth','bio')]
    r=analyze(*inputs,tolerance=args.tolerance,ai_model=args.ai_model,ai_edit=args.ai_edit,provider=args.provider)
    if args.reference:
        from burokratin.reference import compare_reference
        r['reference']=compare_reference(args.reference.read_bytes(),r)
    args.out.mkdir(parents=True,exist_ok=True)
    if args.benchmark:
        import json
        from burokratin.benchmark import run_benchmark
        r['benchmark']=run_benchmark(inputs[0],inputs[1],r)
        (args.out/'benchmark.json').write_text(json.dumps(r['benchmark'],ensure_ascii=False,indent=2),encoding='utf-8')
    (args.out/'report.json').write_bytes(json_report(r)); (args.out/'draft.docx').write_bytes(draft(r,include_schemes=args.include_schemes,include_audit=False)); (args.out/'validation.docx').write_bytes(audit_document(r)); print(r['summary']);print(f'Результаты: {args.out}')
if __name__=='__main__': main()
