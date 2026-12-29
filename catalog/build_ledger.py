"""Build a traceability ledger; never certify production."""
from pathlib import Path
import json, copy, collections, hashlib, sys
P=Path(__file__).resolve().parent
M=json.loads((P/'rev10-manifest.json').read_text());W=json.loads((P/'rev10-workflows.json').read_text())
SURF={'core':['Core','Canvas','Pulse'],'security':['Control','Pulse','Nexus'],'models':['Core','Control'],'voice':['Core','Control'],'memory':['Nexus','Core','Pulse'],'tools':['Canvas','Nexus','Control'],'connect':['Canvas','Control','Pulse'],'awareness':['Radar','Pulse'],'devices':['Control','Radar','Pulse'],'remote':['Control','Canvas','Pulse'],'evolution':['Control','Pulse','Nexus'],'release':['Control','Pulse']}
FE=[
('FE01','M11','M00','Control','Clean Windows install, one backend, valid pin and health; no duplicate schedulers/controllers.'),
('FE02','M03','M03','Core/Pulse','Main, Pulse, tray, high-DPI and multiple monitors; pin/unpin, monitor detach, restore geometry, crash recovery.'),
('FE03','M01','M01','All','Authenticated event stream gap/duplicate/out-of-order/reconnect fixtures, same task state across three clients after restart.'),
('FE04','M06','M06','Canvas','Live managed browser same session as agent; URL/frame/input correct, stale/error labels and fallback.'),
('FE05','M06','M06','Canvas','Exclusive takeover across clients, lease expiry/revoke/disconnect, stale input fenced; in-flight reconciliation.'),
('FE06','M06','M06','Control/Canvas','Private auth handoff, no password/code/frame/log/model leakage; actual provider login/scope/account.'),
('FE07','M06','M06','Canvas','Generated app preview updates from real source; escape/SSRF/native invoke/credential/file access denied.'),
('FE08','M06','M06','Canvas','Authorized desktop select/start/revoke, protected/login capture blocked, actual machine tests.'),
('FE09','M06','M06','Canvas','Terminal/files/media/diff/research evidence source and version; path and unauthorized write denial.'),
('FE10','M06','M06','Pulse/Nexus','Actual automation schedule/DAG/task, failed/unknown state, safe pause/cancel and receipt.'),
('FE11','M06','M06','Pulse','All tabs from real events, freshness/priority/deep link/quiet/privacy.'),
('FE12','M06','M06','Nexus','History/search/replay read-only; redaction, private segment never captured, retention/deletion.'),
('FE13','M06','M06','Control','Actual connector read/write, expired/revoked scopes and reconnect error.'),
('FE14','M03','M03','Core','Real PCM metrics, no fake activity, female multilingual physical audition and barge-in under load.'),
('FE15','M07','M07','Radar/Pulse','Local/world source provenance, scope, expiry, unknown/unsupported/conflict.'),
('FE16','M05','M05','Canvas','A2UI retired at pin: test supported sandboxed HTML/MCP Apps; AG-UI adapter only if gap; adversarial bridge denied.'),
('FE17','M11','M03','Control','Every canonical setting schema/default/range/role/apply/readback/restart/rollback.'),
('FE18','M11','M03','All','Dictated/typed commands, keyboard, screen reader, contrast, scaling, reduced motion and TV privacy.'),
('FE19','M11','M03','All','Measured shell A/B complete process tree, soak and foreground voice.'),
('FE20','M01','M01','All','Broker scope/revocation/stop with UI/backend/model down; no duplicate effect on reconnect.'),
('FE21','M10','M10','Control','Doctor candidate staged/evidence/owner signature/rollback/no code or scope escalation.'),
('FE22','M11','M01','All','Offline/stale, disk-full, missing WebView/GPU/browser/model, recover safe mode.'),
('FE23','M09','M08','Pulse/Control','Paired TV/phone scoped state, revoke and host-off behavior.'),
('FE24','M11','M11','Control','Complete signed release/license/SBOM/install/download/resource/price evidence, no false pass.')]
def build():
 ledger=copy.deepcopy(M);ledger['revision']='Rev12';ledger['kind']='INTEGRATION_PLAN_ONLY';ledger['main_release_authorized']=False
 for group in ['requirements','controls','proposed_controls','acceptance']:
  for a in ledger[group]:
   a['frontend_surfaces']=SURF[a['component']]
   a['production_status']='NOT_VERIFIED'
   a['production_evidence']=[]
   a['verification_note']='Original requirement retained; gate assignment is planning, not implementation or fixture coverage.'
 ledger['frontend_acceptance']=[dict(id=i,gate=g,first_implementation=start,surface=s,criterion=c,production_status='NOT_VERIFIED',production_evidence=[]) for i,g,start,s,c in FE]
 ledger['fixture_limit']='22 isolated contract assertions passed at creation time; not evidence for real provider/device/Windows acceptance. Full frontend acceptance 0/24 certified.'
 ledger['workflows']=copy.deepcopy(W)
 return ledger
def verify(l):
 errors=[]
 def ck(v,msg):
  if not v:errors.append(msg)
 ck(l.get('main_release_authorized') is False and l.get('kind')=='INTEGRATION_PLAN_ONLY','false release authorization')
 for k,n in [('requirements',110),('controls',125),('proposed_controls',32),('acceptance',83)]:
  rows=l.get(k,[]);ck(len(rows)==n and len({x['id'] for x in rows})==n,'count/duplicate '+k)
  ck([{key:a[key] for key in b} for a,b in zip(rows,M[k])]==M[k],'changed original '+k)
  for a in rows:ck(a.get('production_status')=='NOT_VERIFIED' and a.get('production_evidence')==[] and bool(a.get('frontend_surfaces')), 'false or missing evidence '+a['id'])
 ck(l.get('gate_graph')==M['gate_graph'],'changed backend gate DAG')
 ck(l.get('components')==M['components'],'changed backend authority components')
 ck(l.get('workflows')==W and W['rules']['all_workflows_enabled_by_default'] is False,'changed or enabled workflow')
 f=l.get('frontend_acceptance',[]);ck(len(f)==24 and {a['id'] for a in f}=={x[0] for x in FE},'frontend IDs omitted/duplicated')
 for a in f:
  ck(a['gate'] in M['gate_graph'] and a['first_implementation'] in M['gate_graph'] and bool(a['criterion']),'frontend gate invalid')
  ck(a['production_status']=='NOT_VERIFIED' and a['production_evidence']==[],'fake frontend pass')
  # primary implementation phase must be prerequisite or same phase
  seen=set(); stack=[a['gate']]
  while stack:
   g=stack.pop()
   if g in seen or g not in M['gate_graph']:continue
   seen.add(g);stack+=M['gate_graph'][g]['depends_on']
  ck(a['first_implementation'] in seen,'frontend implementation too late')
 ck(l['gate_graph']['L01']['depends_on']==['M11'],'Lite before Main')
 return errors
if __name__=='__main__':
 p=P/'rev12-ledger.json'
 if '--verify-only' in sys.argv:
  l=json.loads(p.read_text());assert l==build(),'ledger differs from canonical build';assert not verify(l),verify(l)
 else:
  l=build();assert not verify(l),verify(l);p.write_text(json.dumps(l,indent=2,ensure_ascii=False)+'\n')
 tests=[lambda x:x['requirements'].pop(),lambda x:x['controls'].pop(),lambda x:x['proposed_controls'][0].update(canonical='fake'),lambda x:x['acceptance'][0].update(production_status='PASS'),lambda x:x['frontend_acceptance'].pop(),lambda x:x['frontend_acceptance'][0].update(production_evidence=['fake']),lambda x:x['workflows']['rules'].update(all_workflows_enabled_by_default=True),lambda x:x['gate_graph']['L01'].update(depends_on=['M00']),lambda x:x.update(main_release_authorized=True),lambda x:x['frontend_acceptance'][0].update(first_implementation='L01')]
 for i,mutate in enumerate(tests,1):
  c=copy.deepcopy(l);mutate(c);assert verify(c),f'missed mutation {i}'
 print('PASS: exact Rev10 original entries preserved, 110 requirements, 125 controls, 32 proposals, 83 backend + 24 frontend acceptance cases, 14 workflows disabled, all phase dependencies retained.')
 print(f'PASS: {len(tests)}/{len(tests)} ledger mutations rejected; production certified 0/107.')
 print('SHA256',hashlib.sha256(p.read_bytes()).hexdigest())
