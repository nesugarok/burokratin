"""Local Ollama adapter; fixed loopback endpoint, no cloud fallback."""
import json, re
from types import SimpleNamespace
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError('Redirect blocked')

class LocalClient:
    def __init__(self):
        self.chat=SimpleNamespace(completions=self)
    def create(self, *, model, messages, **kwargs):
        if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,100}',model) or 'cloud' in model.lower():
            raise ValueError('Use a local model name')
        payload={'model':model,'messages':messages,'format':'json','stream':False,'options':{'temperature':0,'num_ctx':16384,'num_predict':8192}}
        req=Request('http://127.0.0.1:11434/api/chat',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
        with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=120) as response:
            data=json.load(response)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=data['message']['content']))])
