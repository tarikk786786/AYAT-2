import { mkdir, readFile, writeFile, cp, access } from 'node:fs/promises';
import { randomBytes } from 'node:crypto';
import { resolve, join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawn } from 'node:child_process';
import { constants } from 'node:fs';

export const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
export const PORT = 19789;
export const VERSION = '2026.12.22';
export function paths(root = ROOT) {
  const state = join(root, '.ayat-state');
  return { root, state, config: join(state, 'openclaw.json'), workspace: join(state, 'workspace'), runtime: join(root, 'node_modules', 'openclaw', 'openclaw.mjs'), template: join(root, 'workspace') };
}
export async function exists(file) {
  try { await access(file, constants.F_OK); return true; } catch (e) { if (e.code === 'ENOENT' || e.code === 'ENOTDIR') return false; throw e; }
}
export function initialConfig(p, token = randomBytes(32).toString('hex')) {
  return {
    agents: { defaults: { workspace: p.workspace, userTimezone: 'Asia/Kolkata' }, entries: { main: { identity: { name: 'AYAT', theme: 'Warm, practical personal AI assistant', emoji: '✦' } } } },
    gateway: { mode: 'local', bind: 'loopback', port: PORT, auth: { mode: 'token', token } },
    tools: { profile: 'minimal', deny: ['gateway'] },
    update: { checkOnStart: false }
  };
}
export async function init(root = ROOT) {
  const p = paths(root);
  await mkdir(p.state, { recursive: true, mode: 0o700 });
  // Never overwrite an existing owner-edited workspace or config.
  if (!await exists(p.workspace)) {
    await cp(p.template, p.workspace, { recursive: true, force: false, errorOnExist: true });
  }
  let created = false;
  try {
    await writeFile(p.config, JSON.stringify(initialConfig(p), null, 2) + '\n', { mode: 0o600, flag: 'wx' });
    created = true;
  } catch (e) { if (e.code !== 'EEXIST') throw e; }
  return { created, config: p.config, workspace: p.workspace };
}
export async function loadConfig(root = ROOT) {
  const p = paths(root);
  try { return JSON.parse(await readFile(p.config, 'utf8')); }
  catch (e) { if (e.code === 'ENOENT') throw new Error('Initialize AYAT first: npm run ayat -- init'); throw new Error('Cannot read AYAT config as JSON. Repair it with the official OpenClaw configuration tools; no changes were made.', {cause:e}); }
}
export function configIssues(config, p) {
  const issues = [];
  if (config.update?.checkOnStart !== false) issues.push('Automatic update reporting must remain disabled.');
  if (config.gateway?.mode !== 'local') issues.push('Gateway must remain local for the initial baseline.');
  if (config.gateway?.bind !== 'loopback') issues.push('Gateway bind must be loopback.');
  if (config.gateway?.port !== PORT) issues.push('Unexpected gateway port; use the AYAT isolated port.');
  if (config.gateway?.auth?.mode !== 'token' || typeof config.gateway.auth.token !== 'string' || config.gateway.auth.token.length < 32) issues.push('A strong explicit Gateway token is required.');
  if (typeof config.agents?.defaults?.workspace !== 'string' || resolve(config.agents.defaults.workspace) !== resolve(p.workspace)) issues.push('Workspace must remain the isolated AYAT workspace.');
  const entries = config.agents?.entries ?? {};
  if (Object.keys(entries).length !== 1 || !entries.main) issues.push('Only the main AYAT agent is allowed in this baseline.');
  if (entries.main?.workspace && resolve(entries.main.workspace) !== resolve(p.workspace)) issues.push('The main agent must use the AYAT workspace.');
  return issues;
}
export function modelConfigured(c) {
  const m = c.agents?.entries?.main?.model ?? c.agents?.defaults?.model;
  return typeof m === 'string' ? m.trim().length > 0 : typeof m?.primary === 'string' && m.primary.trim().length > 0;
}
export function runtimeEnv(p, base = process.env) {
  const env = { ...base, OPENCLAW_STATE_DIR: p.state, OPENCLAW_CONFIG_PATH: p.config, OPENCLAW_GATEWAY_PORT: String(PORT), OPENCLAW_NO_AUTO_UPDATE: '1', CLAWHUB_DISABLE_TELEMETRY: '1', DO_NOT_TRACK: '1' };
  for (const key of ['OPENCLAW_GATEWAY_URL', 'OPENCLAW_GATEWAY_TOKEN', 'OPENCLAW_GATEWAY_PASSWORD', 'OPENCLAW_ALLOW_MULTI_GATEWAY']) delete env[key];
  return env;
}
export async function runOpenClaw(args, {root = ROOT, stdio = 'inherit'} = {}) {
  const p = paths(root);
  if (!await exists(p.runtime)) throw new Error('OpenClaw not installed. Run npm ci (or npm install if no lockfile exists).');
  return await new Promise((resolvePromise, reject) => {
    const child = spawn(process.execPath, [p.runtime, '--profile', 'ayat-main', ...args], { cwd: p.root, env: runtimeEnv(p), shell: false, stdio });
    const forward = (signal) => { if (!child.killed) child.kill(signal); };
    const onInt = () => forward('SIGINT');
    const onTerm = () => forward('SIGTERM');
    process.once('SIGINT', onInt);
    process.once('SIGTERM', onTerm);
    const cleanup = () => { process.off('SIGINT', onInt); process.off('SIGTERM', onTerm); };
    child.once('error', (error) => { cleanup(); reject(error); });
    child.once('exit', (code, signal) => { cleanup(); resolvePromise(code ?? (signal ? 1 : 0)); });
  });
}
export async function doctor(root = ROOT) {
  const p = paths(root);
  const runtime = await exists(p.runtime);
  const result = { node: process.version, expectedOpenClaw: VERSION, runtimeInstalled: runtime, initialized: await exists(p.config), workspaceExists: await exists(p.workspace), modelConfigured: false, configIssues: [] };
  if (runtime) {
    try { result.installedVersion = JSON.parse(await readFile(join(root,'node_modules','openclaw','package.json'),'utf8')).version; }
    catch { result.configIssues.push('Cannot verify installed OpenClaw version.'); }
    if (result.installedVersion !== VERSION) result.configIssues.push('Installed runtime differs from the pinned baseline.');
  }
  if (result.initialized) {
    try {
      const c = await loadConfig(root);
      result.configIssues.push(...configIssues(c,p));
      result.modelConfigured = modelConfigured(c);
      result.toolProfile = c.tools?.profile;
    } catch(e) { result.configIssues.push(e.message); }
  }
  return result;
}
