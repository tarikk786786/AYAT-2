// Structured Node test evidence, kept relative so archived results are portable.
import {relative} from 'node:path';
export default async function* report(source){
 for await(const {type,data:d} of source){
  if(type==='test:pass'||type==='test:fail'){
   yield JSON.stringify({kind:'case',status:type==='test:pass'?'PASS':'FAIL',file:d.entryFile?relative(process.cwd(),d.entryFile).replaceAll('\\','/'):null,name:d.name,category:d.details?.type??null,skip:!!d.skip,todo:!!d.todo,durationMs:d.details?.duration_ms??null,error:d.details?.error?.message??null})+'\n';
  }else if(type==='test:summary'&&!d.file&&!d.entryFile){
   yield JSON.stringify({kind:'summary',success:d.success,counts:d.counts,durationMs:d.duration_ms})+'\n';
  }
 }
}
