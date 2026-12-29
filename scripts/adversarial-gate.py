"""End-to-end negative release-gate checks in disposable source copies."""
from pathlib import Path
import hashlib, json, os, shutil, subprocess, tempfile
ROOT=Path(__file__).resolve().parents[1]
ENV={k:v for k,v in os.environ.items() if k not in {'NODE_OPTIONS','NODE_TEST_CONTEXT','NODE_PATH','PYTHONPATH','PYTHONHOME'}}
RESULTS=[]
def cmd(root,*args):
    return subprocess.run(['node','scripts/release-gate.mjs',*args],cwd=root,env=ENV,capture_output=True,text=True,timeout=90)
def assert_block(root,name,args,expected,code=1):
    r=cmd(root,*args); output=r.stdout+r.stderr
    assert r.returncode==code and expected in output, (name,r.returncode,output)
    RESULTS.append({'scenario':name,'expected_exit':code,'actual_exit':r.returncode,'observed':output.strip()})
def mutate(name,func,args=('check',),expected='BLOCKED:',code=1):
    with tempfile.TemporaryDirectory(prefix='ayat-negative-') as d:
        copy=Path(d)/'project';shutil.copytree(ROOT,copy,ignore=shutil.ignore_patterns('.git','node_modules','.ayat-state','.ayat-virtual','__pycache__'))
        func(copy)
        assert_block(copy,name,args,expected,code)
        if args[0]=='run':
            # A failed attempt must invalidate old success even if prior evidence still exists.
            assert_block(copy,name+' — latest success invalidated',('check',),'latest attempt did not pass')
def latest(p):
    lp=p/'docs/gate/latest.json';ls=json.loads(lp.read_text())
    return lp,ls,p/'docs/gate/runs'/ls['runId']
def edit_source(p):
    target=p/'virtual/engine.mjs';target.write_text(target.read_text()+'\n// harmless source change for stale-proof test\n')
def alter_log(p):
    _,_,d=latest(p);f=d/'cycle-01.ndjson';f.write_bytes(f.read_bytes()+b'\n')
def fake_production_receipt(p):
    lp,ls,d=latest(p);rp=d/'receipt.json';r=json.loads(rp.read_text());r['productionAuthorized']=True;rp.write_text(json.dumps(r))
    ls['receiptHash']=hashlib.sha256(rp.read_bytes()).hexdigest();lp.write_text(json.dumps(ls))
def skip(p):
    f=p/'tests/recheck.test.mjs';s=f.read_text();assert "test('R01 " in s;f.write_text(s.replace("test('R01 ","test.skip('R01 ",1))
def remove(p): (p/'tests/recheck.test.mjs').unlink()
def fail(p):
    (p/'tests/intentional-failure.test.mjs').write_text("import {test} from 'node:test';import assert from 'node:assert/strict';test('deliberate regression',()=>assert.equal(1,2));\n")
def fake_ledger(p):
    f=p/'catalog/rev12-ledger.json';l=json.loads(f.read_text());l['main_release_authorized']=True;f.write_text(json.dumps(l))
def lock(p): (p/'docs/gate/active.lock').write_text('simulated abandoned lock')
def missing(p): (p/'docs/gate/latest.json').unlink()
def main():
    positive=cmd(ROOT,'check');assert positive.returncode==0,positive.stdout+positive.stderr
    mutate('source modified after pass',edit_source,expected='source changed since gate')
    mutate('cycle log changed after pass',alter_log,expected='cycle evidence hash mismatch')
    mutate('forged production authorization in receipt even with updated receipt hash',fake_production_receipt,expected='outside virtual scope')
    mutate('skipped original case (actual child test runner)',skip,('run','5'),'failed, skipped, cancelled')
    mutate('required test file removed',remove,('run','5'),'required suite missing')
    mutate('real assertion failure',fail,('run','5'),'test cycle 1 failed')
    mutate('altered production ledger',fake_ledger,('run','5'),'acceptance ledger failed')
    mutate('abandoned active lock',lock,expected='running or abandoned lock')
    mutate('missing latest evidence',missing,expected='BLOCKED:')
    assert_block(ROOT,'production release command',('production','--force'),'0/107',2)
    print(json.dumps({'positive_control':positive.stdout.strip(),'negative_checks':len(RESULTS),'blocked':len(RESULTS),'results':RESULTS},indent=2))
if __name__=='__main__':main()
