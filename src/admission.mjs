// Isolated, deny-by-default candidate preflight. Not actual upstream effective-policy enforcement.
import {createHash} from 'node:crypto';
import {initialConfig,configIssues,paths} from './foundation.mjs';
const canonical=v=>v===null||typeof v!=='object'?JSON.stringify(v):Array.isArray(v)?'['+v.map(canonical).join(',')+']':'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
export const configDigest=c=>createHash('sha256').update(canonical(c)).digest('hex');
export function virtualBaseline(root,token){
 const c=initialConfig(paths(root),token);
 c.plugins={enabled:false,allow:[]};c.commands={config:false};c.channels={};c.gateway.terminal={enabled:false};return c;
}
export function admitVirtualConfig(c,root,expectedDigest){
 if(!c||typeof c!=='object'||Array.isArray(c))return ['invalid config'];
 const issues=configIssues(c,paths(root));
 const t=c.gateway?.auth?.token;
 if(typeof t!=='string'||!/^[0-9a-f]{64}$/.test(t)||new Set(t).size<12)issues.push('token shape and diversity check failed; live provenance still requires protected generation');
 if(typeof expectedDigest!=='string'||configDigest(c)!==expectedDigest)issues.push('approved manifest digest absent or changed');
 if(typeof t==='string'&&configDigest(c)!==configDigest(virtualBaseline(root,t)))issues.push('non-baseline config; virtual build permits no live models, channels, plugins, expanded tools, terminal or config writes');
 return [...new Set(issues)];
}
export function requireVirtualOnly(operation){
 if(!['help','init','doctor','capabilities'].includes(operation))throw Error('Live OpenClaw commands are disabled in Rev13 virtual candidate. Use npm start for the isolated virtual project. Production admission is pending.');
}
