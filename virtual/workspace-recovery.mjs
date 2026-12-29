// Portable local documents only. No identity, credentials, schedules, provider state, effects or logs.
import {digest,expect} from './reference.mjs';
export const RECOVERY_SCHEMA='AYAT_WORKSPACE_RECOVERY_1',MAX_RECORDS=100,MAX_BYTES=96*1024;
const types=new Set(['note','goal','artifact']);
const plain=x=>x&&typeof x==='object'&&!Array.isArray(x);
const keys=(x,w)=>plain(x)&&Object.keys(x).sort().join(',')===w.slice().sort().join(',');
export function recoveryDocument(records,createdAt){
 expect(Array.isArray(records)&&records.length<=MAX_RECORDS,409,'recovery export exceeds 100 records; no partial backup');
 expect(Number.isSafeInteger(createdAt)&&createdAt>=0,400,'invalid recovery timestamp');
 const core={schema:RECOVERY_SCHEMA,createdAt,records};
 const snapshot={...core,contentHash:digest(core)};
 validateRecovery(snapshot);return snapshot
}
export function validateRecovery(snapshot){
 expect(keys(snapshot,['schema','createdAt','records','contentHash'])&&snapshot.schema===RECOVERY_SCHEMA,400,'invalid recovery format');
 expect(Number.isSafeInteger(snapshot.createdAt)&&snapshot.createdAt>=0&&Array.isArray(snapshot.records)&&snapshot.records.length<=MAX_RECORDS,400,'invalid recovery record count or timestamp');
 for(const x of snapshot.records){
  expect(keys(x,['type','text'])&&types.has(x.type)&&typeof x.text==='string'&&x.text.trim()&&x.text.length<=4000&&!x.text.includes('\0'),400,'recovery accepts only bounded notes, goals and artifacts');
 }
 expect(Buffer.byteLength(JSON.stringify(snapshot),'utf8')<=MAX_BYTES,413,'recovery exceeds 96 KiB; no partial import/export');
 const core={schema:snapshot.schema,createdAt:snapshot.createdAt,records:snapshot.records};
 expect(typeof snapshot.contentHash==='string'&&/^[a-f0-9]{64}$/.test(snapshot.contentHash)&&digest(core)===snapshot.contentHash,400,'recovery checksum mismatch');
 return snapshot.records
}
