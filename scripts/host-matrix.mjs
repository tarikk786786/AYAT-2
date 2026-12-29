import {acceptanceMatrix} from '../host/acceptance.mjs';
const a=acceptanceMatrix();
const out=['# AYAT complete real-host acceptance register','', '**0/107 production cases certified. This is an operator test specification, not live evidence.**','',
'Use a clean isolated Windows staging instance. Never use real sensitive records or production accounts during destructive tests. Each case requires actual criterion, prerequisites, negative case, redacted evidence and owner/reviewer approval; the phase procedures are shared and must be specialized to the individual criterion. A diagnostic or a simulated receipt never certifies a case.','',
'## Gate order',''];
for(const g of a.gates)out.push('### '+g.id+' — '+g.title,'Prerequisites: '+(g.depends_on.join(', ')||'none')+'.','Exit: '+g.exit_check+'.','Status: NOT_VERIFIED.','');
out.push('## 107 individual acceptance cases','');
for(const c of a.cases)out.push('### '+c.id+' · '+c.gate+' · '+c.component,'Criterion: '+c.criterion,'- Run: '+c.run,'- Negative: '+c.negative,'- Evidence: '+c.evidence,'- Pass only if: '+c.passRule,'- Status: NOT_VERIFIED.','');
out.push('## 14 real workflow exercises','');
for(const w of a.workflows)out.push('### '+w.id+' — '+w.name+' ('+w.gate+')','Effect: '+w.effect+'. Acceptance reference: '+w.test+'.',...w.steps.map((s,i)=>(i+1)+'. '+s),'- Status: NOT_VERIFIED.','');
if(process.argv.includes('--json'))console.log(JSON.stringify(a,null,2));else console.log(out.join('\n'));
