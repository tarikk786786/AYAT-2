// Run against the local staging controller; never use an external endpoint.
import {createInterface} from 'node:readline/promises';
import {createDeviceClient} from '../virtual/device-client.mjs';
const port=Number(process.argv[2]);if(!Number.isInteger(port)||port<1024||port>65535){console.error('Usage: node scripts/device-probe.mjs <controller port>');process.exit(1)}
const client=createDeviceClient(),rl=createInterface({input:process.stdin,output:process.stdout});
try{
 console.log('Public key (paste in Control > Local Device Hub):\n'+client.publicKey);
 const grant=JSON.parse(await rl.question('Paste the single-line pairing grant: '));
 for(let counter=1;counter<=2;counter++){
  if(counter>1)await new Promise(r=>setTimeout(r,600));
  const response=await fetch('http://127.0.0.1:'+port+'/api/device/status',{method:'POST',headers:{'Content-Type':'application/json','X-AYAT-Device-Protocol':'ayat.device.v1'},body:JSON.stringify(client.status(grant,counter)),signal:AbortSignal.timeout(4000)});
  if(!response.ok)throw Error('Local device request failed: '+response.status);
  console.log(await response.json())
 }
}catch(e){console.error(e.message);process.exitCode=1}finally{rl.close()}
