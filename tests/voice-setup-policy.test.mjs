import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const load=path=>readFileSync(new URL(path,import.meta.url),'utf8');
test('Rev21 voice installer manifest contains only Node, Whisper, and recognition weights — no text LLM',()=>{
 const m=JSON.parse(load('../host/voice-runtime-manifest.json'));
 assert.deepEqual(Object.keys(m).sort(),['node','schema','sttModel','target','whisper'].sort());
 assert.match(m.sttModel.name,/^ggml-base\.bin$/);
 assert.match(m.sttModel.sha256,/^[a-f0-9]{64}$/);
 assert.equal(m.whisper.binary,'whisper-cli.exe');
});
test('Rev21 Windows voice setup and default launcher never provision or start a conversational model',()=>{
 const setup=load('../Setup-AYAT-Voice.ps1');
 assert.doesNotMatch(setup,/llama|qwen|textModel|--owner-local-inference|--n-gpu-layers|\/v1\/models|17881|FreePhysicalMemory/i);
 assert.match(setup,/--owner-local-stt \$whisper \$stt --owner-windows-tts \$ps/);
 assert.match(setup,/\$manifest\.sttModel/);
 assert.match(setup,/\$manifest\.whisper/);
 assert.match(load('../Start-AYAT-Voice.cmd'),/-Action Run/);
});
