import { requireVirtualOnly } from './admission.mjs';
import { ROOT, PORT, init, paths, loadConfig, configIssues, modelConfigured, runOpenClaw, doctor } from './foundation.mjs';
import { readFile } from 'node:fs/promises';
import { join } from 'node:path';

const [command = 'help', ...args] = process.argv.slice(2);
const help = `AYAT Main Foundation
  npm run ayat -- init                Create isolated private state (non-destructive)
  npm run ayat -- configure           Owner chooses model provider and credentials
  npm run ayat -- validate            Validate actual OpenClaw configuration
  npm run ayat -- start               Start the one local Gateway, in foreground
  npm run ayat -- dashboard           Open official Control UI
  npm run ayat -- chat "message"      Send one turn to the running Gateway
  npm run ayat -- status              Query Gateway health
  npm run ayat -- doctor              Report local prerequisites (no secrets)
  npm run ayat -- capabilities        List planned capabilities and acceptance states
  npm run ayat -- openclaw <args>     Explicit owner-only OpenClaw CLI pass-through

Start with init, configure, validate, then start. Use Ctrl+C to stop.
The gateway is localhost-only, port ${PORT}. No other OpenClaw profile is edited.
`;
async function guarded() {
  const cfg = await loadConfig();
  const issues = configIssues(cfg, paths());
  if (issues.length) throw new Error(issues.join('\n'));
  return cfg;
}
async function main() {
  requireVirtualOnly(command);
  switch(command) {
    case 'help': console.log(help); return 0;
    case 'init': console.log(JSON.stringify(await init(), null, 2)); return 0;
    case 'doctor': {
      const report = await doctor();
      console.log(JSON.stringify(report, null, 2));
      return report.runtimeInstalled && report.initialized && report.configIssues.length === 0 ? 0 : 1;
    }
    case 'capabilities': console.log(await readFile(join(ROOT,'docs','capabilities.json'),'utf8')); return 0;
    case 'configure':
      await guarded();
      console.log('Only choose a provider/model you authorize. Free quotas vary; no paid fallback is selected by AYAT.');
      return await runOpenClaw(['configure','--section','model']);
    case 'validate': await guarded(); return await runOpenClaw(['config','validate']);
    case 'start': {
      const cfg = await guarded();
      if (!modelConfigured(cfg)) console.warn('No explicitly configured model: Gateway startup can be tested, but AI chat is not ready.');
      return await runOpenClaw(['gateway','--port',String(PORT)]);
    }
    case 'dashboard': await guarded(); return await runOpenClaw(['dashboard']);
    case 'status': await guarded(); return await runOpenClaw(['health','--json']);
    case 'chat': {
      const cfg = await guarded();
      if (!modelConfigured(cfg)) throw new Error('No configured model. Run npm run ayat -- configure first.');
      const message = args.join(' ').trim();
      if (!message || message.length > 100_000) throw new Error('Supply a non-empty message of at most 100,000 characters.');
      // No --local fallback and no --deliver: the one running Gateway owns execution.
      return await runOpenClaw(['agent','--agent','main','--message='+message,'--timeout','120']); 
    }
    case 'openclaw':
      if (!args.length) throw new Error('Supply an explicit OpenClaw command.');
      // This is for a trusted human owner, not a callable agent tool.
      await guarded();
      return await runOpenClaw(args);
    default: throw new Error('Unknown command. Run npm run ayat -- help.');
  }
}
try { process.exitCode = await main(); }
catch (err) { console.error('AYAT:', err.message); process.exitCode = 1; }
