import {Lab} from './reference.mjs';
import {createLabServer,listen} from './http.mjs';
const lab=new Lab();const token=lab.issue('owner');const viewer=lab.issue('viewer');
const server=createLabServer(lab);const url=await listen(server);
console.log('OFFLINE FIXTURE ONLY. No provider or OpenClaw connection.\nOpen '+url+'\nOwner fixture token: '+token+'\nViewer fixture token: '+viewer+'\nCtrl+C to stop.');
for(const s of ['SIGINT','SIGTERM'])process.on(s,()=>server.close(()=>{lab.close();process.exit(0)}));
