// Bounded deterministic local functions. No model, process, network, file, or eval.
import {expect} from './reference.mjs';
export function calculate(expression){
 expect(typeof expression==='string'&&expression.trim()&&expression.length<=256,400,'expression must be 1–256 characters');
 const tokens=expression.match(/(?:\d+(?:\.\d*)?|\.\d+)|[()+*/%-]|\s+/g)??[];
 expect(tokens.join('')===expression,400,'only arithmetic numbers and operators are allowed');
 const a=tokens.filter(t=>!/^\s+$/.test(t));expect(a.length<=128,400,'too many arithmetic tokens');
 let pos=0;
 function bounded(n){expect(Number.isFinite(n)&&Math.abs(n)<=1e15,400,'arithmetic exceeds finite safe range');return n}
 function atom(depth){expect(depth<=24,400,'expression nesting too deep');const x=a[pos++];if(x==='+'||x==='-')return bounded((x==='-'?-1:1)*atom(depth+1));if(x==='('){const n=sum(depth+1);expect(a[pos++]===')',400,'missing closing parenthesis');return n}expect(typeof x==='string'&&/^(?:\d+(?:\.\d*)?|\.\d+)$/.test(x),400,'number expected');return bounded(Number(x))}
 function product(d){let n=atom(d);while(['*','/','%'].includes(a[pos])){const op=a[pos++],r=atom(d);expect(!['/','%'].includes(op)||r!==0,400,'division by zero');n=bounded(op==='*'?n*r:op==='/'?n/r:n%r)}return n}
 function sum(d){let n=product(d);while(a[pos]==='+'||a[pos]==='-'){const op=a[pos++],r=product(d);n=bounded(op==='+'?n+r:n-r)}return n}
 const result=sum(0);expect(pos===a.length,400,'unexpected arithmetic token');return Object.is(result,-0)?0:result
}
export function parseLocal(text){
 expect(typeof text==='string'&&text.length<=1000,400,'bounded local input required');
 const raw=text.trim(),m=/^\/([a-z]+)(?:\s+([\s\S]*))?$/.exec(raw);
 expect(m,400,'use /help for supported local commands');
 const arg=m[2]??'';
 if(m[1]==='calc')return {action:'calc',expression:arg};
 if(m[1]==='find'){expect(arg.trim()&&arg.length<=120,400,'search must be 1–120 characters');return {action:'find',query:arg.trim()}}
 if(m[1]==='remind'){const v=/^(\d{1,4})\s+([\s\S]+)$/.exec(arg);expect(v&&+v[1]>=1&&+v[1]<=1440&&v[2].trim()&&v[2].length<=240,400,'use /remind <1–1440 minutes> <text>');return {action:'remind',minutes:+v[1],text:v[2].trim()}}
 if(['help','status','reminders'].includes(m[1])){expect(!arg,400,'command takes no parameters');return {action:m[1]}}
 throw Object.assign(Error('unknown local command; no action taken'),{code:400})
}
