import {test} from 'node:test';
import assert from 'node:assert/strict';
import {encryptRecovery,decryptRecovery} from '../virtual/recovery-crypto.mjs';
import {recoveryDocument,validateRecovery} from '../virtual/workspace-recovery.mjs';
const snapshot=recoveryDocument([{type:'note',text:'private हिंदी اردو 🌙'},{type:'goal',text:'practice'}],1),pass='test-only strong passphrase';
test('Rev30 authenticated recovery round trips Unicode and uses fresh salt and nonce',async()=>{
 const a=await encryptRecovery(snapshot,pass),b=await encryptRecovery(snapshot,pass);
 assert.notEqual(a.salt,b.salt);assert.notEqual(a.iv,b.iv);assert.notEqual(a.ciphertext,b.ciphertext);
 assert.ok(!JSON.stringify(a).includes('private'));assert.ok(!JSON.stringify(a).includes(pass));
 const result=await decryptRecovery(a,pass);assert.deepEqual(result,snapshot);assert.equal(validateRecovery(result).length,2);
});
test('Rev30 encrypted recovery rejects wrong passphrase, tampered ciphertext and metadata',async()=>{
 const a=await encryptRecovery(snapshot,pass);
 await assert.rejects(decryptRecovery(a,'wrong-but-long-enough'),/Unable to unlock/);
 const changed=(a.ciphertext[0]==='A'?'B':'A')+a.ciphertext.slice(1);
 await assert.rejects(decryptRecovery({...a,ciphertext:changed},pass),/Unable to unlock/);
 for(const bad of [{...a,iterations:1e9},{...a,iv:a.iv+'='},{...a,salt:'x'},{...a,format:'bad'},{...a,cipher:'bad'},{...a,extra:1},{...a,ciphertext:'A'.repeat(200000)}])await assert.rejects(decryptRecovery(bad,pass),/Invalid encrypted/);
});
test('Rev30 encrypted recovery rejects short passphrases and oversized snapshots',async()=>{
 await assert.rejects(encryptRecovery(snapshot,'short'),/12–256/);
 await assert.rejects(encryptRecovery({...snapshot,records:[{type:'note',text:'x'.repeat(100000)}]},pass),/96 KiB/);
});
