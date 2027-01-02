"""Independent current-protocol interop using Node's standard crypto, not Rev30 binaries."""
import json
import shutil
import subprocess
import unittest
from unittest.mock import patch

from core.device_status_v1 import DeviceStatusHub
from core.recovery_crypto import SNAPSHOT_SCHEMA, encrypt_recovery, decrypt_recovery

NODE = shutil.which("node")


def node_json(script, data):
    proc = subprocess.run([NODE, "--input-type=module", "-e", script],
                          input=json.dumps(data, ensure_ascii=False),
                          encoding="utf-8", capture_output=True, timeout=25)
    if proc.returncode:
        raise AssertionError(f"Node crypto fixture failed (exit {proc.returncode}): {proc.stderr[:400]}")
    return json.loads(proc.stdout)


@unittest.skipUnless(NODE, "Portable Node executable not available")
class PortableInteropTests(unittest.TestCase):
    def test_device_ed25519_node_to_python(self):
        generated = node_json("""
            import {generateKeyPairSync} from 'node:crypto';
            const {publicKey, privateKey} = generateKeyPairSync('ed25519');
            console.log(JSON.stringify({
              spki: publicKey.export({type:'spki',format:'der'}).toString('base64url'),
              pkcs8: privateKey.export({type:'pkcs8',format:'der'}).toString('base64url')
            }));
        """, {})
        with patch("core.device_status_v1.audit_event"):
            clock = [100.0]
            hub = DeviceStatusHub(wall_fn=lambda: clock[0], mono_fn=lambda: clock[0])
            pair = hub.pair("Portable test client", generated["spki"])
            self.assertTrue(pair["ok"])
            signed = node_json("""
                import {createPrivateKey, sign} from 'node:crypto';
                import {readFileSync} from 'node:fs';
                const x = JSON.parse(readFileSync(0,'utf8'));
                const key = createPrivateKey({key:Buffer.from(x.key,'base64url'),format:'der',type:'pkcs8'});
                const payload = Buffer.from(JSON.stringify([
                  'ayat.device.v1',x.id,x.challenge,1,'controller.status'
                ]),'utf8');
                console.log(JSON.stringify({signature:sign(null,payload,key).toString('base64url')}));
            """, {"key": generated["pkcs8"], "id": pair["id"], "challenge": pair["challenge"]})
            proof = hub.check_status(pair["id"], 1, signed["signature"], ready=True)
            self.assertTrue(proof["ok"])
            self.assertEqual(proof["scope"], "controller.status")
            self.assertFalse(proof["productionCertified"])
            self.assertFalse(hub.check_status(pair["id"], 1, signed["signature"])["ok"])
            self.assertTrue(hub.revoke(pair["id"])["ok"])
            self.assertFalse(hub.check_status(pair["id"], 2, signed["signature"])["ok"])

    def test_recovery_python_node_python_with_unicode_and_authentication(self):
        snapshot = {"schema": SNAPSHOT_SCHEMA, "records": [{"id": "one", "text": "سلام नमस्ते"}]}
        password = "Fixture-only passphrase 2027"
        envelope = encrypt_recovery(snapshot, password)
        data = node_json("""
            import {pbkdf2Sync,createDecipheriv,createCipheriv,randomBytes} from 'node:crypto';
            import {readFileSync} from 'node:fs';
            const {env,pw} = JSON.parse(readFileSync(0,'utf8'));
            const aad = e => Buffer.from(JSON.stringify([
              e.format,e.kdf,e.iterations,e.cipher,e.salt,e.iv
            ]),'utf8');
            const key = e => pbkdf2Sync(pw,Buffer.from(e.salt,'base64url'),e.iterations,32,'sha256');
            const ct = Buffer.from(env.ciphertext,'base64url');
            const dec = createDecipheriv('aes-256-gcm',key(env),Buffer.from(env.iv,'base64url'));
            dec.setAAD(aad(env)); dec.setAuthTag(ct.subarray(-16));
            const clear = Buffer.concat([dec.update(ct.subarray(0,-16)),dec.final()]);
            const out = {...env,salt:randomBytes(16).toString('base64url'),iv:randomBytes(12).toString('base64url')};
            const enc = createCipheriv('aes-256-gcm',key(out),Buffer.from(out.iv,'base64url'));
            enc.setAAD(aad(out));
            out.ciphertext = Buffer.concat([enc.update(clear),enc.final(),enc.getAuthTag()]).toString('base64url');
            console.log(JSON.stringify({decoded:JSON.parse(clear.toString('utf8')),envelope:out}));
        """, {"env": envelope, "pw": password})
        self.assertEqual(data["decoded"], snapshot)
        self.assertEqual(decrypt_recovery(data["envelope"], password), snapshot)
        with self.assertRaises(ValueError):
            decrypt_recovery(data["envelope"], "Different fixture passphrase")
