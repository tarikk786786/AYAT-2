// Local-only device adapter protocol. No remote transport, device control or persistence.
import {createPublicKey, randomBytes, randomUUID, verify, createHash} from 'node:crypto';
import {expect} from './reference.mjs';
import {DEVICE_PROTOCOL,DEVICE_SCOPE,statusMessage} from './device-protocol.mjs';
const fields=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
function canonicalBytes(value,length){
 expect(typeof value==='string'&&value.length<=128&&/^[A-Za-z0-9_-]+$/.test(value),400,'invalid key or signature encoding');
 const bytes=Buffer.from(value,'base64url');
 expect(bytes.length===length&&bytes.toString('base64url')===value,400,'invalid key or signature encoding');
 return bytes
}
export class DeviceHub{
 constructor(clock=()=>Date.now(),audit=()=>{},monotonic=()=>performance.now()){this.clock=clock;this.monotonic=monotonic;this.audit=audit;this.sessions=new Map()}
 sweep(){const now=this.clock(),mono=this.monotonic();for(const [id,s] of this.sessions)if(now>=s.expiresAt||mono>=s.expiryMono||(!s.verified&&(now>=s.proofBy||mono>=s.proofMono)))this.sessions.delete(id)}
 clear(){this.sessions.clear()}
 revokeOwner(owner){for(const [id,s] of this.sessions)if(s.owner===owner)this.sessions.delete(id)}
 view(owner){this.sweep();return {protocol:DEVICE_PROTOCOL,access:'OWNER',transport:'LOOPBACK_ONLY',devices:[...this.sessions.values()].filter(s=>s.owner===owner).map(s=>({id:s.id,label:s.label,fingerprint:s.fingerprint,state:s.verified?'KEY_VERIFIED':'AWAITING_KEY_PROOF',scope:DEVICE_SCOPE,expiresAt:s.expiresAt,proofBy:s.proofBy}))}}
 pair(owner,a){
  expect(fields(a,['label','publicKey'])&&typeof a.label==='string'&&a.label.trim().length>0&&a.label.length<=80&&!/[\u0000-\u001f\u007f]/.test(a.label),400,'valid adapter label and public key required');
  this.sweep();const der=canonicalBytes(a.publicKey,44);let key;
  try{key=createPublicKey({key:der,format:'der',type:'spki'})}catch{expect(false,400,'invalid Ed25519 public key')}
  expect(key.asymmetricKeyType==='ed25519'&&key.export({format:'der',type:'spki'}).equals(der),400,'canonical Ed25519 SPKI required');
  const fingerprint=createHash('sha256').update(der).digest('hex');
  expect(![...this.sessions.values()].some(s=>s.fingerprint===fingerprint),409,'key already registered');
  expect(this.sessions.size<8,429,'device session capacity reached');
  const now=this.clock(),mono=this.monotonic(),id=randomUUID(),challenge=randomBytes(32).toString('base64url'),proofBy=now+120000,expiresAt=now+1800000;
  this.audit('AWAITING_KEY_PROOF',id);
  this.sessions.set(id,{id,owner,label:a.label.trim(),key,fingerprint,challenge,proofBy,expiresAt,proofMono:mono+120000,expiryMono:mono+1800000,verified:false,counter:0,last:-Infinity});
  return {protocol:DEVICE_PROTOCOL,id,challenge,scope:DEVICE_SCOPE,proofBy,expiresAt,transport:'LOOPBACK_ONLY'}
 }
 revoke(owner,a){expect(fields(a,['id'])&&typeof a.id==='string',400,'adapter ID required');this.sweep();const s=this.sessions.get(a.id);expect(s&&s.owner===owner,403,'device authorization denied');this.audit('REVOKED',a.id);this.sessions.delete(a.id);return {state:'REVOKED'}}
 status(a){
  expect(fields(a,['id','counter','signature'])&&typeof a.id==='string'&&/^[0-9a-f-]{36}$/.test(a.id)&&Number.isSafeInteger(a.counter)&&a.counter>0,400,'valid signed status request required');
  const sig=canonicalBytes(a.signature,64);this.sweep();const s=this.sessions.get(a.id),now=this.clock();
  expect(s&&a.counter===s.counter+1,403,'device authorization denied');
  expect(now-s.last>=500,429,'device status rate limit');
  expect(verify(null,statusMessage(s.id,s.challenge,a.counter),s.key,sig),403,'device authorization denied');
  if(!s.verified)this.audit('KEY_VERIFIED',s.id);
  s.verified=true;s.counter=a.counter;s.last=now;
  return {protocol:DEVICE_PROTOCOL,scope:DEVICE_SCOPE,state:'LOCAL_STAGING_READY',counter:s.counter,expiresAt:s.expiresAt,productionCertified:false}
 }
}
export const hiddenDeviceHub=()=>({protocol:DEVICE_PROTOCOL,access:'OWNER_ONLY',transport:'LOOPBACK_ONLY',devices:[]});
