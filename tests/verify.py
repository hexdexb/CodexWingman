import contextlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import secrets
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import threading
import tomllib
from unittest.mock import patch

BASE=Path(__file__).resolve().parents[1]
SRC=BASE/'wingman'
sys.path.insert(0,str(SRC))
import store, api
from store import AgentStore
KEY=secrets.token_hex(20)
MOCK_NAMES=['wing-a','wing-b']


class Mock(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, code, obj):
        raw = (obj if isinstance(obj,str) else json.dumps(obj)).encode()
        self.send_response(code)
        self.send_header("Content-Type","text/event-stream" if isinstance(obj,str) else "application/json")
        self.send_header("Content-Length",str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
    def do_GET(self):
        if self.headers.get('Authorization')!='Bearer '+KEY:
            return self.reply(401,dict(error=KEY))
        if self.path=='/v1/models':
            return self.reply(200,{'data':[{'id':name} for name in MOCK_NAMES]})
        self.reply(404,{})
    def do_POST(self):
        if self.headers.get('Authorization')!='Bearer '+KEY:
            return self.reply(401,dict(error=KEY))
        if self.path!='/v1/responses':
            return self.reply(404,{})
        data=self.rfile.read(int(self.headers.get("content-length","0")))
        obj=json.loads(data)
        model=obj.get('model')
        if model not in MOCK_NAMES:
            return self.reply(400,dict(error=KEY))
        if not obj.get('stream'):
            return self.reply(200,{'status':'completed','output_text':'OK'})
        self.server.seen.append(model)
        item={'id':'msg_123','type':'message','status':'completed','role':'assistant','content':[{'type':'output_text','text':'WING_OK_'+model,'annotations':[]}]}
        resp={'id':'resp_123','object':'response','model':model,'status':'completed','output':[item],'usage':{'input_tokens':12,'output_tokens':6,'total_tokens':18}}
        events=[
            ('response.created',dict(response=dict(resp,status='in_progress',output=[]))),
            ('response.output_item.added',dict(output_index=0,item=dict(item,content=[],status='in_progress'))),
            ('response.content_part.added',dict(item_id=item['id'],output_index=0,content_index=0,part={'type':'output_text','text':'','annotations':[]})),
            ('response.output_text.delta',dict(output_index=0,content_index=0,item_id=item['id'],delta=item['content'][0]['text'])),
            ('response.output_item.done',dict(output_index=0,item=item)),
            ('response.completed',dict(response=resp))]
        self.reply(200,''.join('event: '+t+'\ndata: '+json.dumps(dict(d,type=t,sequence_number=i))+'\n\n' for i,(t,d) in enumerate(events)))

@contextlib.contextmanager
def isolated():
    with tempfile.TemporaryDirectory(dir=BASE,prefix="隔离 tests ",ignore_cleanup_errors=True) as d:
        root=Path(d)
        (root/'项目 folder').mkdir()
        with patch.dict(os.environ,dict(CODEX_HOME=str(root/'测试 Codex'),CODEXWINGMAN_HOME=str(root/'wingman 资料'),NO_PROXY='localhost,127.0.0.1')):
            for k in ('OPENAI_API_KEY','DEEPSEEK_API_KEY','CODEX_API_KEY','OPENAI_BASE_URL','CODEX_THREAD_ID','CODEX_MANAGED_BY_NPM'):
                os.environ.pop(k,None)
            with ThreadingHTTPServer(('127.0.0.1',0),Mock) as server:
                server.seen=[]
                threading.Thread(target=server.serve_forever,daemon=True).start()
                try:
                    yield root, 'http://127.0.0.1:'+str(server.server_port),server.seen
                finally:
                    server.shutdown()


def reject(fn,kind=ValueError):
    try:fn()
    except kind as exc:
        assert KEY not in str(exc)
        return
    raise AssertionError('expected rejection')

def verify(exe=None):
    with isolated() as (root, url, seen):
        project=root/'项目 folder'
        st=AgentStore()
        st.main.mkdir()
        orig=b'# preserve\r\nmodel = "existing"\r\n[mcp_servers.demo]\r\ncommand = "existing.exe"\r\n'
        rules=b'\xef\xbb\xbf'+('保留已有的项目说明。\r\n中文测试\r\n').encode()
        st.cfg.write_bytes(orig)
        st.rules.write_bytes(rules)
        effective,models=api.request(url,KEY)
        assert effective==url+'/v1' and models==MOCK_NAMES
        assert api.request(url,KEY,MOCK_NAMES[0])==effective
        reject(lambda:api.request(url,'invalid'))
        reject(lambda:api.request(effective,KEY,'unavailable'))
        fields=dict(name='测试一',base_url=effective,model=MOCK_NAMES[0])
        reject(lambda:st.commit(fields=fields,key=KEY))
        st.commit(fields=fields,key=KEY,consent=True)
        assert st.synced() and KEY.encode() not in st.path.read_bytes()
        assert not list(st.home.glob('key*'))
        assert st.cfg.read_bytes().startswith(orig) and st.rules.read_bytes().startswith(rules)
        assert tomllib.loads(st.cfg.read_text())['mcp_servers']['demo']['command']=='existing.exe'
        assert next(st.main.glob('codexwingman-backups/*/config.toml')).read_bytes()==orig
        assert next(st.main.glob('codexwingman-backups/*/AGENTS.md')).read_bytes()==rules
        assert AgentStore().read_key(st.agents[0])==KEY
        reject(lambda:st.commit(fields=fields,key=KEY))
        saved=[p.read_bytes() for p in [st.cfg,st.rules,st.path]]
        atomic=store.atomic_write
        def failing(p, data):
            if p==st.path: raise PermissionError("simulated")
            atomic(p,data)
        with patch.object(store,'atomic_write',failing):
            reject(lambda:st.commit(fields=dict(fields,name="回滚"),key=KEY),PermissionError)
        assert [p.read_bytes() for p in [st.cfg,st.rules,st.path]]==saved
        print("PASS isolated HTTP, v1, duplicate, consent, DPAPI, backups, rollback",flush=True)
        st.commit(fields=dict(fields,name="第二个"),key=KEY)
        if exe:
            program=root/'带空格 的工具'/'CodexWingman.exe'
            program.parent.mkdir()
            shutil.copy2(exe,program)
            cmd=[str(program),'--mcp-server']
        else:
            cmd=[sys.executable,'-B',str(SRC/'mcp_server.py')]
        env=os.environ.copy()
        proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=project,creationflags=subprocess.CREATE_NO_WINDOW,env=env)
        def rpc(i,method,**params):
            proc.stdin.write((json.dumps(dict(jsonrpc="2.0",id=i,method=method,params=params))+'\n').encode())
            proc.stdin.flush()
            line=proc.stdout.readline()
            if not line: raise ValueError("no MCP response "+proc.stderr.read()[-600:].decode(errors='replace'))
            assert KEY.encode() not in line
            msg=json.loads(line)
            assert msg['id']==i and 'result' in msg,msg
            return msg['result']
        def call(i,**kwargs):
            opts=dict(agent='测试一',prompt='Reply only WING_OK. No tools.',cwd=str(project),timeout_seconds=60)
            opts.update(kwargs)
            return rpc(i,'tools/call',name=store.TOOL_NAME,arguments=opts)
        try:
            assert rpc(1,'initialize')['serverInfo']['name']=='codexwingman'
            desc=rpc(2,'tools/list')['tools'][0]
            assert '第二个' in desc['description'] and desc['inputSchema']['properties']['sandbox']['default']=='read-only'
            assert call(3,agent='无效')['isError'] and call(4,sandbox="other")['isError']
            print("PASS MCP stdio initialize/list/error",flush=True)
            for i,m in enumerate(MOCK_NAMES):
                if i:st.commit(fields=dict(fields,model=m),aid=st.agents[0]['id'])
                result=call(i+5, sandbox="workspace-write" if i else 'read-only')
                print('MCP result',str(result)[:1200], 'models requested',seen,flush=True)
                assert not result['isError'] and 'WING_OK_'+m in str(result)
            assert seen==MOCK_NAMES
            assert not any((st.home/'workers').iterdir())
            for a in st.agents[:]:
                st.commit(aid=a["id"])
            assert not AgentStore().list_agents()
            assert call(9)['isError']
            assert st.rules.read_text(encoding='utf-8-sig').count('<!-- BEGIN CODEXWINGMAN -->')==1
            assert st.synced() and not list(project.iterdir())
        finally:
            proc.stdin.close()
            try:proc.wait(12)
            except subprocess.TimeoutExpired: proc.kill()
        print("PASS Codex CLI, model swap, delete, project read-only check",flush=True)


if __name__=='__main__':
    verify(Path(sys.argv[1]) if len(sys.argv)>1 else None)
