// Encrypted, reversible Legacy-AYAT -> AYAT-Unified Rev31 data migration.
// Strictly strips/rejects secrets, tokens, API keys and credentials before packing
// into AYAT_ENCRYPTED_RECOVERY_1. Never reads live config/api_keys.json or .env.
import {createHash} from 'node:crypto';
import {encryptRecovery,decryptRecovery} from './recovery-crypto.mjs';

const SECRET_KEY_RE=/(?:api[_-]?key|token|secret|password|passwd|credential|bearer|oauth|cookie|private[_-]?key|session[_-]?id)/i;
const SECRET_VAL_RE=/(?:AIza[0-9A-Za-z_-]{20,}|gh[pousr]_[0-9A-Za-z]{20,}|sk-[0-9A-Za-z_-]{20,}|ya29\.[0-9A-Za-z_-]{20,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)/;
const MAX_RECORDS=100;

const sha256=s=>createHash('sha256').update(s,'utf8').digest('hex');
const safeText=(v,max=320)=>{
 if(typeof v!=='string')return '';
 const clean=v.trim().toWellFormed().slice(0,max);
 return /[\uD800-\uDBFF]$/.test(clean)?clean.slice(0,-1):clean;
};

export function sanitizeLegacyExport(raw={}){
 if(!raw||typeof raw!=='object'||Array.isArray(raw))throw Error('Legacy export must be a JSON object.');
 const records=[],skipped=[];

 const accept=(type,id,text,meta={})=>{
  if(records.length>=MAX_RECORDS){skipped.push({reason:'RECORD_LIMIT',type,id});return}
  const cleanText=safeText(text,320);
  if(!cleanText){skipped.push({reason:'EMPTY_TEXT',type,id});return}
  if(SECRET_VAL_RE.test(cleanText)){skipped.push({reason:'SECRET_PATTERN_REJECTED',type,id});return}
  const cleanId=String(id??'').replace(/[^A-Za-z0-9_-]/g,'-').slice(0,64)||('mig-'+records.length);
  records.push({type,id:'legacy-'+cleanId,text:cleanText,source:'legacy-ayat-migration',migrated:true,...meta});
 };

 // 1. Safe key/value facts from long_term.json (explicitly reject secret-like keys).
 if(raw.facts&&typeof raw.facts==='object'&&!Array.isArray(raw.facts)){
  for(const [k,v] of Object.entries(raw.facts)){
   if(SECRET_KEY_RE.test(k)){skipped.push({reason:'SECRET_KEY_REJECTED',key:k});continue}
   const text=typeof v==='string'?`${k}: ${v}`:typeof v==='number'||typeof v==='boolean'?`${k}: ${String(v)}`:'';
   accept('note','fact-'+k,text);
  }
 }

 // 2. Safe notes array.
 if(Array.isArray(raw.notes)){
  for(let i=0;i<raw.notes.length;i++){
   const n=raw.notes[i];
   if(typeof n==='string')accept('note','note-'+i,n);
   else if(n&&typeof n==='object')accept('note',n.id??('note-'+i),n.text??n.content??'');
  }
 }

 // 3. Safe routines/schedules (stored disabled by default for owner review).
 if(Array.isArray(raw.routines)){
  for(let i=0;i<raw.routines.length;i++){
   const r=raw.routines[i];
   if(r&&typeof r==='object'&&typeof r.name==='string'){
    accept('schedule',r.id??('routine-'+i),r.name,{enabled:false,requiresOwnerReview:true});
   }
  }
 }

 const snapshot={schema:'AYAT_WORKSPACE_RECOVERY_1',records};
 const sourceDigest=sha256(JSON.stringify(snapshot));
 return {snapshot,sourceDigest,importedCount:records.length,skipped};
}

export async function createEncryptedLegacyMigration(rawLegacyExport,passphrase){
 const sanitized=sanitizeLegacyExport(rawLegacyExport);
 const envelope=await encryptRecovery(sanitized.snapshot,passphrase);
 const rollbackReceipt={
  schema:'AYAT_MIGRATION_ROLLBACK_1',
  sourceDigest:sanitized.sourceDigest,
  recordIds:sanitized.snapshot.records.map(r=>r.id),
  importedCount:sanitized.importedCount,
  skippedCount:sanitized.skipped.length,
  createdAt:new Date().toISOString()
 };
 return {envelope,rollbackReceipt,skipped:sanitized.skipped};
}

export async function previewEncryptedMigration(envelope,passphrase){
 const snapshot=await decryptRecovery(envelope,passphrase);
 return {
  snapshot,
  sourceDigest:sha256(JSON.stringify(snapshot)),
  recordIds:snapshot.records.map(r=>r.id),
  count:snapshot.records.length
 };
}

export function planRollback(records,rollbackReceipt){
 if(!rollbackReceipt||rollbackReceipt.schema!=='AYAT_MIGRATION_ROLLBACK_1'||!Array.isArray(rollbackReceipt.recordIds))throw Error('Invalid rollback receipt.');
 const ids=new Set(rollbackReceipt.recordIds);
 const keep=[],remove=[];
 for(const rec of (Array.isArray(records)?records:[])){
  if(rec&&ids.has(rec.id))remove.push(rec.id);
  else keep.push(rec);
 }
 return {keep,remove,removedCount:remove.length};
}
