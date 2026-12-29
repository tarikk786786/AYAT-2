// Bounded repeatable verification. Stop on reproducible failure; no autonomous code changes or production effects.
import {spawnSync} from 'node:child_process';
import {mkdirSync,writeFileSync,readdirSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {join} from 'node:path';
const root=fileURLToPath(new URL('../',import.meta.url)),n=Number(process.argv[2]??3);
if(!Number.isInteger(n)||n<1||n>10)throw Error('Set 1–10 cycles.');
const args=['--test','test/foundation.test.mjs','virtual/test.mjs',...readdirSync(join(root,'tests')).filter(n=>n.endsWith('.test.mjs')).sort().map(n=>'tests/'+n)];
mkdirSync(join(root,'docs','repeat'),{recursive:true});
for(let i=1;i<=n;i++){
 const r=spawnSync(process.execPath,args,{cwd:root,encoding:'utf8',timeout:30000});const log=(r.stdout??'')+(r.stderr??'');writeFileSync(join(root,'docs','repeat','cycle-'+String(i).padStart(2,'0')+'.txt'),log);
 const summary=log.match(/ℹ tests (\d+)[\s\S]*?ℹ pass (\d+)[\s\S]*?ℹ fail (\d+)/);
 console.log('Cycle '+i+'/'+n+': '+(summary?summary[2]+'/'+summary[1]+' passed; '+summary[3]+' failed':'no complete test summary'));
 if(r.status!==0||!summary||summary[1]!==summary[2]||summary[3]!=='0'){console.log('STOP: investigate failure. No certification.');process.exit(1)}
}
console.log('All bounded virtual regression cycles passed. Production remains UNVERIFIED.');
