// Execute the actual inline login JavaScript in a deliberately small fake DOM.
// This is a JS regression, not proof of real Chromium, device or TLS acceptance.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const script = fs.readFileSync(process.argv[2], "utf8").match(/<script>([\s\S]*?)<\/script>/)[1];
const keyLength = Number(process.argv[3]);
const flush = () => new Promise(resolve => setImmediate(resolve));

function storage(initial = {}) {
  const values = new Map(Object.entries(initial));
  return { getItem: k => values.get(k) ?? null, setItem: (k,v) => values.set(k,v),
    removeItem: k => values.delete(k) };
}

function setup(deviceToken, reply) {
  const listeners = new Map();
  const elements = {
    key: {value: "", maxLength: keyLength, focus() {}, addEventListener: (k,f) => listeners.set(k,f)},
    connect: {disabled: false}, reconnecting: {style: {}}, err: {textContent: ""},
    card: {classList: {remove() {}, add() {}}, offsetWidth: 0}
  };
  const localStorage = storage(deviceToken ? {jarvis_device_token: deviceToken} : {});
  const sessionStorage = storage({jarvis_key: "STALE", jarvis_token: "STALE"});
  const location = {href: "/login", replace(path) {this.href = path;}};
  const calls = [];
  const ctx = vm.createContext({document: {getElementById: id => elements[id]},
    navigator: {}, localStorage, sessionStorage, location,
    fetch: async (path, opts) => {
      calls.push([path, JSON.parse(opts.body)]);
      return {json: async () => await reply(path)};
    }});
  vm.runInContext(script, ctx);
  return {elements, listeners, localStorage, sessionStorage, location, calls, ctx};
}

(async () => {
  let complete;
  const deferred = new Promise(resolve => {complete=resolve;});
  const a = setup(null, () => deferred);
  assert.equal(a.sessionStorage.getItem("jarvis_token"), null);
  const key = "A".repeat(keyLength - 1) + "Z";
  for (let i=1; i<key.length; i++) {
    a.elements.key.value = key.slice(0,i);
    a.listeners.get("input")();
    assert.equal(a.calls.length, 0);
  }
  a.elements.key.value = key;
  a.listeners.get("input")();
  await flush();
  assert.equal(a.calls.length, 1);
  assert.deepEqual(a.calls[0], ["/login", {pin: key}]);
  assert.equal(a.elements.connect.disabled, true);
  a.listeners.get("keydown")({key: "Enter"});
  a.ctx.doLogin();
  assert.equal(a.calls.length, 1, "duplicate submit while first request pending");
  complete({ok:true,token:"FIXTURE"});
  await flush();
  assert.equal(a.location.href, "/");
  assert.equal(a.sessionStorage.getItem("jarvis_token"), "FIXTURE");
  assert.equal(a.elements.connect.disabled, false);

  const b = setup("PAIRED", async () => ({ok:true, token:"NEW", key:"FIXTURE-KEY"}));
  await flush();
  assert.deepEqual(b.calls, [["/api/device-login", {device_token:"PAIRED"}]]);
  assert.equal(b.location.href, "/");
  assert.equal(b.localStorage.getItem("jarvis_device_token"), "PAIRED");
  assert.equal(b.sessionStorage.getItem("jarvis_token"), "NEW");

  const c = setup("REVOKED", async () => ({ok:false}));
  await flush();
  assert.equal(c.localStorage.getItem("jarvis_device_token"), null);
  assert.equal(c.sessionStorage.getItem("jarvis_token"), null);
  c.elements.key.value = key;
  c.listeners.get("input")();
  await flush();
  assert.equal(c.calls.length, 2, "manual login possible after revoked device");
  assert.match(c.elements.err.textContent, /Invalid or expired key/);
  console.log("PASS: typed full key, single-flight submit, paired reconnect, revoked-token fallthrough");
})().catch(error => { console.error(error); process.exitCode = 1; });
