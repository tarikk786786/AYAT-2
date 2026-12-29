// Browser-local portable recovery encryption. Never transmit or persist passphrases or keys.
const FORMAT='AYAT_ENCRYPTED_RECOVERY_1',KDF='PBKDF2-SHA256',CIPHER='AES-256-GCM',ITERATIONS=600000,MAX_BYTES=96*1024;
export const MAX_ENVELOPE_CHARS=140*1024;
const encoder=new TextEncoder(),decoder=new TextDecoder('utf-8',{fatal:true});
const plain=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
function requireThat(ok,message='Invalid encrypted recovery format.'){if(!ok)throw Error(message)}
function encode(bytes){let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));return btoa(binary).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'')}
function decode(value,min,max=min){
 requireThat(typeof value==='string'&&value.length<=Math.ceil(max*4/3)&&/^[A-Za-z0-9_-]+$/.test(value));
 let bytes;try{bytes=Uint8Array.from(atob(value.replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0))}catch{throw Error('Invalid encrypted recovery format.')}
 requireThat(bytes.length>=min&&bytes.length<=max&&encode(bytes)===value);return bytes;
}
function passBytes(passphrase){
 requireThat(typeof passphrase==='string'&&passphrase.length>=12&&passphrase.length<=256,'Enter a unique passphrase of 12–256 characters.');
 return encoder.encode(passphrase)
}
async function derive(passphrase,salt){
 const bytes=passBytes(passphrase);try{const material=await crypto.subtle.importKey('raw',bytes,'PBKDF2',false,['deriveKey']);return await crypto.subtle.deriveKey({name:'PBKDF2',hash:'SHA-256',salt,iterations:ITERATIONS},material,{name:'AES-GCM',length:256},false,['encrypt','decrypt'])}finally{bytes.fill(0)}
}
const aad=(salt,iv)=>encoder.encode(JSON.stringify([FORMAT,KDF,ITERATIONS,CIPHER,salt,iv]));
function snapshotBytes(snapshot){
 requireThat(plain(snapshot)&&snapshot.schema==='AYAT_WORKSPACE_RECOVERY_1'&&Array.isArray(snapshot.records)&&snapshot.records.length<=100,'Invalid workspace recovery snapshot.');
 const bytes=encoder.encode(JSON.stringify(snapshot));requireThat(bytes.length<=MAX_BYTES,'Recovery exceeds 96 KiB.');return bytes
}
export async function encryptRecovery(snapshot,passphrase){
 const bytes=snapshotBytes(snapshot);try{
  const salt=crypto.getRandomValues(new Uint8Array(16)),iv=crypto.getRandomValues(new Uint8Array(12)),key=await derive(passphrase,salt);
  const saltText=encode(salt),ivText=encode(iv);
  const ciphertext=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:aad(saltText,ivText),tagLength:128},key,bytes);
  return {format:FORMAT,kdf:KDF,iterations:ITERATIONS,cipher:CIPHER,salt:saltText,iv:ivText,ciphertext:encode(new Uint8Array(ciphertext))}
 }finally{bytes.fill(0)}
}
export async function decryptRecovery(envelope,passphrase){
 const fields=['format','kdf','iterations','cipher','salt','iv','ciphertext'];
 requireThat(plain(envelope)&&Object.keys(envelope).length===fields.length&&fields.every(k=>Object.hasOwn(envelope,k))&&envelope.format===FORMAT&&envelope.kdf===KDF&&envelope.iterations===ITERATIONS&&envelope.cipher===CIPHER);
 const salt=decode(envelope.salt,16),iv=decode(envelope.iv,12),ciphertext=decode(envelope.ciphertext,17,MAX_BYTES+16),key=await derive(passphrase,salt);
 let bytes;try{bytes=new Uint8Array(await crypto.subtle.decrypt({name:'AES-GCM',iv,additionalData:aad(envelope.salt,envelope.iv),tagLength:128},key,ciphertext));
  const snapshot=JSON.parse(decoder.decode(bytes));const check=snapshotBytes(snapshot);check.fill(0);return snapshot
 }catch{throw Error('Unable to unlock encrypted recovery. Check the passphrase and file.')}finally{bytes?.fill(0)}
}
