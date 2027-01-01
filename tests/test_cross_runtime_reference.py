"""Independent Node standard-library wire checks; not the archived Rev30 modules."""
import json
import shutil
import subprocess

import pytest

from core.recovery_crypto import SNAPSHOT_SCHEMA, decrypt_recovery, encrypt_recovery
from core.device_status_v1 import DeviceStatusHub

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node runtime unavailable")


def node(script, payload):
    result = subprocess.run([NODE, "-e", script], input=json.dumps(payload),
                            encoding="utf-8", capture_output=True, timeout=20, check=True)
    return json.loads(result.stdout)


def test_recovery_independent_node_roundtrip():
    snap = {"schema": SNAPSHOT_SCHEMA, "records": [{"text": "नमस्ते — سلام — hello"}]}
    pw = "Synthetic-test-only-2027"
    env = encrypt_recovery(snap, pw)
    result = node(r"""
const c = require('node:crypto');
const input = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const e = input.env;
const aad = x => Buffer.from(JSON.stringify([x.format,x.kdf,x.iterations,x.cipher,x.salt,x.iv]));
const key = (x,p) => c.pbkdf2Sync(p, Buffer.from(x.salt,'base64url'),600000,32,'sha256');
function decrypt(x,p) {
  const bytes = Buffer.from(x.ciphertext,'base64url');
  const d = c.createDecipheriv('aes-256-gcm',key(x,p),Buffer.from(x.iv,'base64url'));
  d.setAAD(aad(x)); d.setAuthTag(bytes.subarray(-16));
  return JSON.parse(Buffer.concat([d.update(bytes.subarray(0,-16)),d.final()]).toString('utf8'));
}
function rejects(x,p) { try {decrypt(x,p); return false;} catch {return true;} }
const decoded = decrypt(e,input.pw);
const newEnv = {...e,salt:c.randomBytes(16).toString('base64url'),iv:c.randomBytes(12).toString('base64url')};
const enc = c.createCipheriv('aes-256-gcm',key(newEnv,input.pw),Buffer.from(newEnv.iv,'base64url'));
enc.setAAD(aad(newEnv));
newEnv.ciphertext = Buffer.concat([enc.update(JSON.stringify(decoded),'utf8'),enc.final(),enc.getAuthTag()]).toString('base64url');
const tampered = Buffer.from(e.ciphertext,'base64url'); tampered[0] ^= 1;
console.log(JSON.stringify({decoded,newEnv,wrong:rejects(e,'wrong-password-fixture'),tamper:rejects({...e,ciphertext:tampered.toString('base64url')},input.pw)}));
""", {"env": env, "pw": pw})
    assert result["decoded"] == snap and result["wrong"] and result["tamper"]
    assert decrypt_recovery(result["newEnv"], pw) == snap
    with pytest.raises(ValueError):
        decrypt_recovery(result["newEnv"], "Wrong-test-only-password")


def test_device_independent_node_signature_and_replay(monkeypatch):
    monkeypatch.setattr("core.device_status_v1.audit_event", lambda *_: None)
    keys = node(r"""
const c=require('node:crypto'); const {publicKey,privateKey}=c.generateKeyPairSync('ed25519');
console.log(JSON.stringify({pub:publicKey.export({type:'spki',format:'der'}).toString('base64url'),
priv:privateKey.export({type:'pkcs8',format:'der'}).toString('base64url')}));
""", {})
    hub = DeviceStatusHub()
    pair = hub.pair("Fixture Node", keys["pub"])
    assert pair["ok"]
    signatures = node(r"""
const c=require('node:crypto'), x=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const key=c.createPrivateKey({key:Buffer.from(x.priv,'base64url'),format:'der',type:'pkcs8'});
const sign=(n,scope)=>c.sign(null,Buffer.from(JSON.stringify(['ayat.device.v1',x.id,x.challenge,n,scope])),key).toString('base64url');
console.log(JSON.stringify({good:sign(1,'controller.status'),wrong:sign(1,'controller.execute')}));
""", {"priv": keys["priv"], "id": pair["id"], "challenge": pair["challenge"]})
    assert not hub.check_status(pair["id"], 1, signatures["wrong"])["ok"]
    assert not hub.check_status(pair["id"], 1, signatures["good"] + "=")["ok"]
    assert hub.check_status(pair["id"], 1, signatures["good"])["ok"]
    assert not hub.check_status(pair["id"], 1, signatures["good"])["ok"]
