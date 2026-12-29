import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, cp, readFile, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { ROOT, PORT, init, paths, loadConfig, initialConfig, configIssues, modelConfigured, runtimeEnv, doctor } from '../src/foundation.mjs';

async function temporary(t) {
  const root = await mkdtemp(join(tmpdir(),'ayat-test-'));
  t.after(()=>rm(root,{recursive:true,force:true}));
  await cp(join(ROOT,'workspace'), join(root,'workspace'), {recursive:true});
  return root;
}
test('initialization creates unique local token and one agent', async t => {
  const root = await temporary(t); const res=await init(root); const c=await loadConfig(root);
  assert.equal(res.created,true); assert.equal(c.gateway.port,PORT);
  assert.equal(c.gateway.bind,'loopback'); assert.match(c.gateway.auth.token,/^[a-f0-9]{64}$/);
  assert.equal(c.agents.defaults.workspace,paths(root).workspace);
  assert.deepEqual(Object.keys(c.agents.entries),['main']);
  assert.equal(c.tools.profile,'minimal'); assert.equal(c.update.checkOnStart,false);
  assert.equal(c.agents.defaults.heartbeat,undefined);
  assert.deepEqual(configIssues(c,paths(root)),[]);
});
test('reinitialization never overwrites owner edits or rotates token',async t => {
  const root=await temporary(t); await init(root); const c=await loadConfig(root);
  const file=join(paths(root).workspace,'USER.md'); await writeFile(file,'owner preference');
  const next=await init(root);
  assert.equal(next.created,false); assert.equal(await readFile(file,'utf8'),'owner preference');
  assert.equal((await loadConfig(root)).gateway.auth.token,c.gateway.auth.token);
});
test('isolated config rejects remote binding, wrong port, extra brain, weak token',async t => {
  const root=await temporary(t); const p=paths(root); const c=initialConfig(p);
  c.gateway.bind='lan'; c.gateway.port=18789; c.gateway.auth.token='short'; c.agents.entries.other={};
  assert.equal(configIssues(c,p).length,4);
});
test('telemetry and unauthorized automatic upgrades are off',async t => {
  const root=await temporary(t); const p=paths(root); const e=runtimeEnv(p,{OPENCLAW_NO_AUTO_UPDATE:'0',CLAWHUB_DISABLE_TELEMETRY:'0',DO_NOT_TRACK:'0'});
  assert.equal(e.OPENCLAW_NO_AUTO_UPDATE,'1'); assert.equal(e.CLAWHUB_DISABLE_TELEMETRY,'1'); assert.equal(e.DO_NOT_TRACK,'1');
  const c=initialConfig(p); c.update.checkOnStart=true;
  assert.match(configIssues(c,p).join(' '),/reporting/);
});
test('private runtime paths override inherited OpenClaw configuration',async t => {
  const root=await temporary(t); const p=paths(root);
  const env=runtimeEnv(p,{OPENCLAW_STATE_DIR:'other',OPENCLAW_CONFIG_PATH:'other',OPENCLAW_GATEWAY_TOKEN:'other',OPENCLAW_GATEWAY_URL:'https://other',OPENCLAW_ALLOW_MULTI_GATEWAY:'1',PATH:'example'});
  assert.equal(env.OPENCLAW_STATE_DIR,p.state); assert.equal(env.OPENCLAW_CONFIG_PATH,p.config);
  assert.equal(env.OPENCLAW_GATEWAY_TOKEN,undefined); assert.equal(env.OPENCLAW_GATEWAY_URL,undefined);
  assert.equal(env.OPENCLAW_ALLOW_MULTI_GATEWAY,undefined); assert.equal(env.PATH,'example');
});
test('unconfigured model is not presented as ready',async t => {
  const root=await temporary(t); await init(root); const c=await loadConfig(root);
  assert.equal(modelConfigured(c),false); c.agents.defaults.model={primary:'example/model'}; assert.equal(modelConfigured(c),true);
  const report=await doctor(root); assert.equal(report.modelConfigured,false); assert.equal(report.runtimeInstalled,false);
});
test('doctor never prints gateway token',async t => {
  const root=await temporary(t); await init(root); const token=(await loadConfig(root)).gateway.auth.token;
  assert.equal(JSON.stringify(await doctor(root)).includes(token),false);
});
test('workspace includes core persona and five skills',async t => {
  const root=await temporary(t); await init(root); const p=paths(root);
  const soul=await readFile(join(p.workspace,'SOUL.md'),'utf8'); assert.match(soul,/AYAT/); assert.match(soul,/AI assistant/);
  for(const skill of ['ayat-learning','ayat-research','ayat-growth','ayat-evolution','ayat-ambient']) {
    const text=await readFile(join(p.workspace,'skills',skill,'SKILL.md'),'utf8');
    assert.match(text,new RegExp('name: '+skill));
  }
});
