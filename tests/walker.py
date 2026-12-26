"""A lead who knows nothing and only does what the last line NEXT: says, while things go wrong at random. In the end everybody works
well, and then the gate has to open. Each circle and dead end of `status` that critics had found by hand shows up here by itself.

  python tests/walker.py seeds=0-60                 roles started by hand
  python tests/walker.py seeds=0-20 cmd=1           every role has its own command
  python tests/walker.py seeds=0-20 cmd=1 eager=1   the worker changes his file each time he is asked
  python tests/walker.py seeds=0-20 kind=research   python tests/walker.py seeds=0-20 alone=1
"""
import collections
import contextlib
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import bones  # noqa: E402

PY = f'"{sys.executable}"'


def material(brief):
    return json.loads(re.search(r"## Material\n\n```json\n(.*?)\n```", brief, re.S).group(1))


def play(brief, cwd, st):
    """Every role, badly with the chance st["bad"]. Returns what a model would print."""
    rnd = random.Random(str(st["seed"]) + brief[-300:] + cwd + str(os.urandom(4) if st["bad"] else ""))
    bad = rnd.random() < st["bad"]
    if "# You are the critic" in brief:
        return json.dumps({
            "contract": material(brief)["contract"], "by": "cr", "examined": ["the order of layers", "checks can fail at all", "scope is small enough"],
            "against_request": "nothing is missing in this plan", "order_risk": "parts would be thrown away if the frame is wrong",
            "pairs": [{"tasks": p, "hidden_link": "both use plain text and it is on the card"} for p in (["T1", "T2"], ["T2", "T3"])],
            "findings": [{"severity": "major", "claim": "something is missing here", "evidence": "see the contract goal", "status": "open"}] if bad else []})
    if "# You are the verifier" in brief:
        m = material(brief)
        layer, blind = m["layer"], bad and rnd.random() < 0.3  # sometimes the fault is where only a command looks
        again = {} if bad or not m.get("failed_before") else {"overrules": "the earlier reader misread the text here"}
        vs = [{"criterion": k["id"], "pass": not bad or blind, "observed": "says it is bad here and there" if bad else "looked at all and it reads well",
               "evidence": ["REQ.md"], **again} for k in layer["criteria"] if k.get("judge")]
        if bad and layer["id"] == "all" and rnd.random() < 0.5:  # a layer that has only commands
            vs.append({"criterion": "L3.1", "pass": False, "observed": "the command cannot see that the text is empty of sense"})
        for k in layer["criteria"]:
            if k.get("check") and (blind or any(f["criterion"] == k["id"] for f in m.get("failed_before", []))):
                vs.append({"criterion": k["id"], "pass": not blind, "observed": "the command cannot see that the text is empty of sense", **again})
        return json.dumps({"layer": layer["id"], "contract": m["contract"], "by": "ve", "tried_to_break": ["opened an empty file", "looked for wrong name"],
                           "verdicts": vs})
    if "find the cause together" in brief:
        m, n = material(brief), rnd.random()
        order = [x["id"] for x in m["whole_contract"]["layers"]]
        return json.dumps({
            "layer": m["layer"], "contract": m["contract"], "critic": "cr", "worker_view": "I kept changing the loop itself",
            "critic_view": "the loop is fine, import is another", "why_repairs_failed": "they edited code never executed",
            "cause": f"cause {n} total is shadowed by another", "repair_plan": "remove the second definition",
            "looked_at": [{"where": f"place {n}{x}", "learned": "it does not matter at all"} for x in "abc"],
            "ruled_out": [{"idea": "wrong python version", "because": "both versions give the same"}],
            "layer_at_fault": rnd.choice(order[:order.index(m["layer"]) + 1]), "proof": {"command": f'{PY} -c "print(6*7)"', "expect": "42"}})
    files = [brief.split()[1]] if brief.startswith("direct ") else [material(brief)["do_now"]["touch"][0]] if "# You are the worker" in brief \
        else material(brief)["your_task"]["writes"]
    for f in files:
        path, old = os.path.join(cwd, f), ""
        if os.path.exists(path):
            with open(path) as fh:
                old = fh.read()
        if "good" not in old or st["eager"] or bad or "what_failed_last\": [\n" in brief:
            with open(path, "w") as fh:
                fh.write(f"{'bad' if bad else 'good'} {rnd.random()}\n")
    return "did it"


class W:
    def __init__(s,seed,cmd,kind='general',eager=False,follow=False,alone=False,chaos=12,judges=True,verbose=False,events=True):
        s.r=random.Random(seed); s.seed=seed; s.cmd=cmd; s.kind=kind; s.eager=eager; s.follow=follow; s.alone=alone
        s.chaos=chaos; s.v=verbose; s.events=events; s.log=[]; s.ref=[]; s.count=0
        s.d=os.path.realpath(tempfile.mkdtemp(prefix='bones walk '))
        os.environ['BONES_ROLES']=s.d+'.roles.json'
        with open(s.d+'.roles.json','w') as fh: json.dump({k:({'name':'some '+k,'command':f'{PY} "{os.path.abspath(__file__)}" play'} if cmd else {'name':'some '+k}) for k in bones.ROLES},fh)
        os.environ['FAKE_ST']=s.d+'.fake.json'
        s.put('REQ.md','please'); s.st()
    def st(s):
        bad = s.count<s.chaos
        s.now = {'bad': 0.5 if bad else 0, 'eager': s.eager, 'seed': s.r.random()}
        with open(s.d + '.fake.json', 'w') as fh:
            json.dump(s.now, fh)
    def put(s,f,t):
        p=os.path.join(s.d,f); os.makedirs(os.path.dirname(p),exist_ok=True)
        with open(p,'w') as fh: fh.write(t if isinstance(t,str) else json.dumps(t))
    def plan(s):
        with open(s.d+'/.bones/contract.json') as fh: return json.load(fh)
    def b(s,*a,cwd=None):
        out=io.StringIO(); 
        s.st()
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(out):
            try: c=bones.main(['--root',cwd or s.d,*a])
            except SystemExit as e: c=e.code or 0
        t=out.getvalue(); s.log.append((a,c,t))
        if s.v: print('$',*[x[:80] for x in a],'->',c); print(t[-1500:])
        return c,t
    def contract(s,v=0):
        cr=lambda i,f:{'id':i,'text':f'{f} says good','check':f'{PY} -c "assert \'good\' in open(\'{f}\').read()"'}
        ju=lambda i,f,**k:{'id':i,'text':f'{f} reads well to a stranger','judge':f'Does {f} explain itself?','watch':[f],**k}
        t=lambda i,**k:{'id':f'T{i}','goal':f'part {i} exists and says good','reads':['frame.txt'],'writes':[f'p{i}.txt'],'gives':f'p{i}.txt says good','assumes':['plain text'],'check':f'{PY} -c "assert \'good\' in open(\'p{i}.txt\').read()"',**k}
        c={'goal':'all parts say good','kind':s.kind,'size':'standard','rules':[],'in_scope':['*.txt'],'out_of_scope':[],'ignore':[],'questions':[],
         'sharpened':{'understood':'a small set of text files which together say good things','professional':['say what empty means','check all together'],'raw_material':['REQ.md'],'outside_check':'a stranger reads the files aloud and nods','proposals':[]},
         'why_no_split':'L1 and L3: one decision each, nothing can be cut there',
         'layers':[{'id':'L1','scale':1,'name':'Frame','touch':['frame.txt'],'criteria':[cr('L1.1','frame.txt'),ju('L1.2','frame.txt'),{'id':'L1.3','text':'missing file is noticed','must_fail':True,'expect':'FileNotFoundError','check':f'{PY} -c "open(\'nofile.txt\')"'}]},
          {'id':'L2','scale':3,'name':'Parts','tasks':[t(1),t(2),t(3,needs=['T1'],why_waits='uses the text which T1 writes into p1.txt',reads=['p1.txt'])],'criteria':[cr('L2.1','p1.txt'),{**ju('L2.2','p*.txt'),'watch':['*.txt'],'recheck':'at_finish'},{'id':'L2.3','text':'all together','check':f'{PY} -c "[open(\'p%d.txt\' % i).read() for i in (1,2,3)]"'}]},
          {'id':'L3','scale':4,'name':'Details','touch':['det.txt'],'criteria':[cr('L3.1','det.txt')]}]}
        if v: c['goal']+=f' version {v}'
        return c
    def refuse(s,why,a,t):
        s.ref.append((why,' '.join(a),t[-700:]))
    EXP=('is not finished','is no longer true','finding(s) are open','is not done','works alone','fails in its own','nothing but','broke again')
    def do(s,*a,expect=()):
        c,t=s.b(*a)
        if c and not any(x in t for x in (*s.EXP,*expect)): s.refuse('refused',a,t)
        return c,t
    def reply(s,role,brief=None,extra=()):
        c,t=s.b('brief',role,*extra)
        if c: s.refuse('brief',('brief',role),t); return
        p=os.path.join(s.d,'.bones/evidence',f'r{len(s.log)}.json')
        with open(p,'w') as fh: fh.write(play(t,s.d,s.now))
        cmd={'critic':'critic','verifier':'verdict','diagnose':'diagnose'}[role]
        return s.do(cmd,p,expect=OKV)
    def taskwork(s,tid,root=None):
        c,t=s.b('brief','task',tid)
        if c: return s.refuse('brief task',('brief','task',tid),t)
        if s.count<s.chaos and s.r.random()<.15:
            s.do('tell',tid,s.r.choice(['question','assumption','change','blocked']),'what is the unit of these numbers?')
        if s.count<s.chaos and s.r.random()<.15:
            return s.do('task','handover',tid,'--note','x'*60)
        for _ in range(8):
            play(t,os.path.join(s.d,'.bones/work',tid),s.now)
            c,o=s.b('task','done',tid); s.count+=1
            if not c: return
            if 'stop repairing' in o or 'end;' in o or 'NEXT: end' in o or 'is open again' in o: return
            if 'has no answer' in o: s.do('reply','all',tid,'nothing changes for my work')
            if 'task sync' in o: s.do('task','sync',tid)
            if not any(x in o for x in ('fails in its own','has no answer','changed nothing','task sync','no sources','works alone')): return s.refuse('task done',('task','done',tid),o)
            if 'no sources' in o: s.put('.bones/evidence/cl.json',{'claims':[{'claim':'REQ says please','status':'sourced','source':'REQ.md:1'}]}); s.do('claims','--from',tid,'--add',s.d+'/.bones/evidence/cl.json')
    def fix(s,layer):
        f={'L1':'frame.txt','L3':'det.txt','L2':'p1.txt'}[layer]
        play(f'direct {f}',s.d,s.now)
    def random_event(s):
        x=s.r.random(); 
        if not os.path.exists(s.d+'/.bones/log.jsonl'): return
        S=bones.replay(bones.load_log(s.d))
        if x<.06 and S['locked'] and not S['escalated']:
            c=s.plan(); c['goal']+=' x'
            if s.r.random()<.4: c['layers'][1]['tasks'][1]['goal']+=' more'
            if s.r.random()<.3: c['layers'][0]['criteria'][0]['text']+=' more'
            s.put('.bones/contract.json',c); s.b('amend','--reason','the goal posts have to move a bit')
        elif x<.12 and S['closed'] and S['locked']: s.b('reopen',s.r.choice(list(S['closed'])),'--why','something is wrong with it')
        elif x<.17: s.b('check')
        elif x<.2: s.b('check','--dry')
        elif x<.23: s.b('pause','--waiting-for','the user to come back')
        elif x<.26 and S['tasks']: s.b('task','again',s.r.choice(list(S['tasks'])),'--why','it is not good enough')
        elif x<.32:
            f=s.r.choice(['frame.txt','p1.txt','p2.txt','det.txt'])
            if os.path.exists(os.path.join(s.d,f)): s.put(f,s.r.choice(['broken','good but other %f'%s.r.random()]))
    def step(s,line,full):
        """follow a NEXT line"""
        s.count+=1
        S=bones.replay(bones.load_log(s.d)); cur=bones.current(S)
        if 'answer the messages' in line or 'reply N lead' in line or 'answer open messages' in line:
            if bones.waiting_for(S,'lead'): s.do('reply','all','lead','take whole numbers please')
            elif 'reply N lead' in line: return s.refuse('nothing to reply',('reply',),full)
            m=re.search(r'then (bones\.py .*)',line)
            if m: line='NEXT: '+m.group(1)
        if 'claims --from' in line: 
            return
        if 'look for conflicts' in line:
            return s.put('.bones/conflicts.json',{'items':[{'area':a,'result':'clear','evidence':'looked through the whole folder, nothing there'} for a in bones.CONFLICT_AREAS]})
        if "solve the critic's open" in line or 'change the contract and get it reviewed' in line or 'rethink the first' in line or 'show the findings to the user' in line:
            c=s.plan(); c['goal']+=' y'; return s.put('.bones/contract.json',c)
        if 'fill in .bones/contract' in line: return s.put('.bones/contract.json',s.contract())
        if 'amend --reason' in line and 'fix the check' not in line: return s.do('amend','--reason','the goal posts have to move')
        m=re.search(r'bones\.py ask (\w+)',line)
        if m:
            a=['ask',m.group(1)]+(['--say','I think it is the loop'] if m.group(1)=='diagnose' else [])
            if line.startswith('NEXT: repair'): s.fix(cur)
            return s.do(*a,expect=OKV)
        m=re.search(r'bones\.py brief (critic|verifier|diagnose)',line)
        if m:
            if line.startswith('NEXT: repair'): s.fix(cur)
            return s.reply(m.group(1))
        if 'find the part at fault' in line:
            if s.r.random()<.5: 
                s.fix(cur); return s.do('check',expect=OKV)
            t=s.r.choice(['T1','T2','T3']); return s.do('task','again',t,'--why','the layer is not right yet')
        m=re.search(r'bones\.py task again (T\d) --why',line)
        if m: return s.do('task','again',m.group(1),'--why','it holds up the others')
        m=re.search(r'task start ((?:T\d ?)+)',line)
        if m:
            c,t=s.do('task','start',*m.group(1).split())
            if not c:
                for i in m.group(1).split(): s.taskwork(i)
            return
        if 'fresh worker for each' in line or 'bones.py wait' in line:
            for i in dict.fromkeys(re.findall(r'brief task (T\d)',full)): s.taskwork(i)
            return
        if re.search(r'bones\.py tasks',line): return s.do('tasks')
        if 'bones.py spawn' in line: return s.do('spawn')
        m=re.search(r'\brepair (L\d)',line)
        if 'do the work of this layer' in line or m or 'fix it and check' in line or 'fix them' in line:
            s.fix(cur if not m else m.group(1)); return s.do('check',expect=OKV)
        if 'decide --choice retry' in line: return s.do('decide','--choice',s.r.choice(['retry','retry','accept']),'--quote','go on then')
        if 'reopen LAYER' in line: return s.do('reopen',s.r.choice(['L1','L2','L3']),'--why','files were changed there')
        for k in ('lock','check','finish','gate','status'):
            if re.search(r'bones\.py '+k+r'\b',line): return s.do(k,expect=OKV)
        s.refuse('CANNOT FOLLOW',(line,),full); return 'dead'
    def go(s,limit=160):
        s.b('init','--request','make it good please','--kind',s.kind)
        s.put('.bones/contract.json',s.contract())
        if s.kind=='research': s.put('.bones/claims.json',{'claims':[{'claim':'REQ says please','status':'sourced','source':'REQ.md:1'}]})
        if s.alone: s.b('alone','--why','no fresh context can be had here and the user is away until next week')
        after=0; t=''
        for i in range(limit):
            if s.events and s.count<s.chaos: s.random_event()
            if s.follow and 'NEXT:' in t and s.r.random()<.8: pass
            else: c,t=s.b('status')
            line=[x for x in t.split('\n') if x.startswith('NEXT:')]
            if not line: s.refuse('NO NEXT',s.log[-1][0],t); return 'nonext',after
            line=line[-1]
            if line.endswith('go on with:'): line=line
            if 'STATE: finished, NOT' in t and s.b('status')[1].find('STATE: finished, NOT')>=0: return 'unreviewed',after
            if s.count>=s.chaos: after+=1
            if 'bones.py gate' in line and 'STATE: done' in t:
                c,t=s.b('gate')
                if c==0: return 'gate',after
                s.refuse('gate',('gate',),t); continue
            n=len(s.log)
            if s.step(line,t)=='dead': return 'dead',after
            t=s.log[-1][2] if len(s.log)>n else ''
        return 'LOOP',after
OKV=('verdict missing','verdict stale','verdict failed','not independently','says it is bad','the attempt was not counted','at finish')


def walk(seed, **kw):
    """(how it ended, steps after the last mishap, protocol)"""
    old = os.environ.get("BONES_ROLES")
    w = W(seed, **{"cmd": 0, **kw})
    try:
        end, steps = w.go()
    finally:
        os.environ.pop("BONES_ROLES")
        if old is not None:
            os.environ["BONES_ROLES"] = old
        for x in (w.d + ".roles.json", w.d + ".fake.json"):
            os.remove(x)
        shutil.rmtree(w.d, True)
    return end, steps, "\n".join("$ " + " ".join(y[:120] for y in a) + f" -> {c}\n{t}" for a, c, t in w.log)


if __name__ == "__main__":
    if sys.argv[1:] == ["play"]:  # started by bones.py as the command of a role
        with open(os.environ["FAKE_ST"]) as fh:
            now = json.load(fh)
        print(play(sys.stdin.read(), os.getcwd(), now))
        sys.exit()
    opt = dict(x.split("=") for x in sys.argv[1:])
    first, last = map(int, opt.pop("seeds", "0-20").split("-"))
    ends = collections.Counter()
    for sd in range(first, last):
        end, steps, text = walk(sd, **{k: v if k == "kind" else int(v) for k, v in opt.items()})
        ends[end] += 1
        if end not in ("gate", "unreviewed"):
            print(f"seed {sd}: {end}\n" + text[-2500:])
    print(dict(ends))
