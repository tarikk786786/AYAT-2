import {test} from 'node:test';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
import {existsSync,readFileSync} from 'node:fs';
import {writeFile,copyFile} from 'node:fs/promises';
import {voiceConfig} from '../virtual/local-voice.mjs';
import {synthesisConfig} from '../virtual/local-synthesis.mjs';
import {phrases,retainedEnglishReference} from '../host/probes.mjs';
import {localSpeechCheck} from '../installer/speech-check.mjs';

const wav=fileURLToPath(new URL('../fixtures/voice/english_slt_diagnostic.wav',import.meta.url)),voice=voiceConfig(process.execPath,wav),tts=synthesisConfig(process.execPath);
const inventory=locales=>locales.map(locale=>({name:'Test female '+locale,gender:'Female',locale}));
test('Rev27 deep speech check uses the real local adapters with matching fixture results and reports no private media or text',async()=>{
 const dirs=[],calls=[];
 const sttRunner=async(_,a,o)=>{dirs.push(o.cwd);assert.equal(o.signal.aborted,false);assert.ok(a.includes('-ng'));await writeFile(a.at(-1)+'.txt',retainedEnglishReference)};
 const ttsRunner=async(_,a,o)=>{dirs.push(o.cwd);
  if(a.includes('-Locale')){const locale=a[a.indexOf('-Locale')+1];calls.push(locale);await copyFile(wav,a[a.indexOf('-OutputFile')+1]);await writeFile(a[a.indexOf('-MetadataFile')+1],JSON.stringify({gender:'Female',culture:locale,name:'Test female '+locale}))}
  else await writeFile(a[a.indexOf('-OutputFile')+1],JSON.stringify(inventory(['hi-IN','ur-IN','en-IN'])))
 };
 const out=await localSpeechCheck({voice,tts,sttRunner,ttsRunner});
 assert.equal(out.state,'LOCAL_FILE_DIAGNOSTICS_OBSERVED');assert.equal(out.recognition.state,'REFERENCE_MATCH');assert.equal(out.recognition.wer,0);assert.deepEqual(calls,['hi-IN','ur-IN','en-IN']);assert.ok(out.synthesis.every(x=>x.state==='WAV_VALIDATED'));assert.equal(out.productionCertified,false);assert.equal(out.physicalMicrophone,false);assert.equal(out.physicalSpeaker,false);assert.ok(dirs.every(p=>!existsSync(p)));
 const json=JSON.stringify(out);assert.doesNotMatch(json,/Hello Tarik|Test female|speech\.wav|input\.wav/);
});
test('Rev27 deep speech check distinguishes wrong reference, missing exact locale, timeout and never falls back',async()=>{
 const calls=[];const out=await localSpeechCheck({voice,tts,sttRunner:async(_,a)=>writeFile(a.at(-1)+'.txt','wrong private phrase'),ttsRunner:async(_,a)=>{
  if(a.includes('-Locale')){const locale=a[a.indexOf('-Locale')+1];calls.push(locale);if(locale==='hi-IN')throw Object.assign(Error('private timeout details'),{code:504});await copyFile(wav,a[a.indexOf('-OutputFile')+1]);await writeFile(a[a.indexOf('-MetadataFile')+1],JSON.stringify({gender:'Male',culture:locale}))}
  else await writeFile(a[a.indexOf('-OutputFile')+1],JSON.stringify(inventory(['hi-IN','en-IN'])))
 }});
 assert.equal(out.state,'PARTIAL_OR_BLOCKED');assert.equal(out.recognition.state,'REFERENCE_MISMATCH_REVIEW');assert.deepEqual(calls,['hi-IN','en-IN']);assert.deepEqual(out.synthesis.map(x=>x.state),['TIMEOUT','VOICE_NOT_INSTALLED','BLOCKED']);assert.equal(out.productionCertified,false);assert.doesNotMatch(JSON.stringify(out),/wrong private phrase|private timeout details/);
});
test('Rev27 explicit Check command runs deeper speech diagnostics but normal startup does not run them',()=>{
 const src=readFileSync(new URL('../installer/portable.mjs',import.meta.url),'utf8');assert.match(src,/mode==='check'\)\{await hostCheck\(root,roots,\{deep:true\}\)/);assert.match(src,/await hostCheck\(folder,roots,\{textOnly\}\)/);
});

test('Rev28 retained diagnostic rejects the old unrelated reference instead of reporting a false match',async()=>{
 assert.notEqual(phrases['en-IN'],retainedEnglishReference);
 assert.equal(retainedEnglishReference,'Hello Tarik. This is an offline female voice diagnostic. You can interrupt this test sentence.');
 const out=await localSpeechCheck({voice,tts,sttRunner:async(_,a)=>writeFile(a.at(-1)+'.txt',phrases['en-IN']),ttsRunner:async(_,a)=>writeFile(a[a.indexOf('-OutputFile')+1],'[]')});
 assert.equal(out.recognition.state,'REFERENCE_MISMATCH_REVIEW');assert.equal(out.recognition.referenceWords,15);assert.equal(out.recognition.vadConfigured,false)
});
