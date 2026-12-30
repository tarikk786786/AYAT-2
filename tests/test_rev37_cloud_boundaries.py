"""Cloud trust and workspace integration; no real accounts, hosts or commands."""
import http.client
import json
import ssl
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import Mock

import pytest

from core import cloud
from memory import memory_manager


@pytest.fixture
def tls_server(tmp_path):
    cert,key=tmp_path/"cert.pem",tmp_path/"key.pem"
    cloud.generate_cert(cert,key,"127.0.0.1")
    secret=cloud.new_secret()
    seen=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_): pass
        def do_POST(self):
            body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path,self.headers["Authorization"],body))
            status=200 if self.headers["Authorization"]=="Bearer "+secret else 401
            payload=json.dumps({"echo":body} if status==200 else {"error":"denied"}).encode()
            self.send_response(status)
            self.send_header("Content-Length",str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
    server=HTTPServer(("127.0.0.1",0),Handler)
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert,key)
    server.socket=context.wrap_socket(server.socket,server_side=True)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        yield server.server_port,secret,cloud.fingerprint_file(cert),seen
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_real_local_tls_pair_and_authenticated_request(tls_server):
    port,secret,fp,seen=tls_server
    code=cloud.make_pair_code("127.0.0.1",port,secret,fp)
    client=cloud.Client.from_code(code)
    assert client.request("POST","/echo",{"text":"नमस्ते"})=={"echo":{"text":"नमस्ते"}}
    assert seen==[(f"/{cloud.API_VERSION}/echo","Bearer "+secret,{"text":"नमस्ते"})]
    assert cloud._pem_fingerprint(client.pem)==fp
    assert client._context().verify_mode==ssl.CERT_REQUIRED


def test_wrong_certificate_never_sends_secret(tls_server):
    port,secret,_,seen=tls_server
    client=cloud.Client("127.0.0.1",port,secret,"0"*64)
    with pytest.raises(cloud.LinkError,match="does not match"):
        client.request("POST","echo",{})
    assert seen==[]


def test_wrong_secret_rejected(tls_server):
    port,_,fp,seen=tls_server
    client=cloud.Client("127.0.0.1",port,"fixture incorrect key",fp)
    with pytest.raises(cloud.LinkError) as error:
        client.request("POST","echo",{})
    assert error.value.status==401 and len(seen)==1


@pytest.mark.parametrize("status,raw,expected",[(429,b"{}",429),(403,b'{"error":"forbidden"}',403),(502,b"bad gateway",502),(200,b"[]",200),(200,b"not json",200),(200,b"",200)])
def test_client_malformed_and_error_responses(monkeypatch,status,raw,expected):
    conn=Mock()
    conn.getresponse.return_value=Mock(status=status)
    conn.getresponse.return_value.read.return_value=raw
    client=cloud.Client("fixture.invalid",1234,"test","0"*64)
    monkeypatch.setattr(client,"_context",lambda:ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT))
    monkeypatch.setattr(http.client,"HTTPSConnection",lambda *a,**k:conn)
    with pytest.raises(cloud.LinkError) as error:
        client.request("GET","status")
    assert error.value.status==expected
    conn.close.assert_called_once()


def test_client_body_limit(monkeypatch):
    monkeypatch.setattr(cloud,"MAX_BODY",10)
    conn=Mock()
    conn.getresponse.return_value=Mock(status=200)
    conn.getresponse.return_value.read.return_value=b'{"long":12345}'
    client=cloud.Client("fixture.invalid",1234,"test","0"*64)
    monkeypatch.setattr(client,"_context",lambda:ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT))
    monkeypatch.setattr(http.client,"HTTPSConnection",lambda *a,**k:conn)
    with pytest.raises(cloud.LinkError,match="maximum"):
        client.request("GET","status")
    conn.close.assert_called_once()


@pytest.fixture
def tools(tmp_path,monkeypatch):
    state=cloud.CloudState(tmp_path/"state")
    rt=Mock()
    monkeypatch.setattr(cloud,"_BORROWED",())
    return cloud.ToolBox(state,rt,tmp_path/"workspace"),state,rt


def test_workspace_roundtrip_and_taint(tools,monkeypatch):
    t,state,rt=tools
    ctx={"origin":"telegram","chat":123}
    assert t.execute("workspace",{"action":"write","path":"reports/fixture.txt","content":"test evidence"},ctx).startswith("status=done")
    assert "reports/fixture.txt" in t.execute("workspace",{"action":"list"},ctx)
    assert "test evidence" in t.execute("workspace",{"action":"read","path":"reports/fixture.txt"},ctx)
    assert ctx["tainted"]
    update=Mock()
    monkeypatch.setattr(memory_manager,"update_memory",update)
    assert t.execute("save_memory",{"key":"test","value":"untrusted"},ctx).startswith("status=failed")
    update.assert_not_called()
    assert t.execute("home_computer",{"action":"command","instruction":"fixture"},ctx).startswith("status=failed")
    assert state.pending_commands()==[]
    assert t.execute("workspace",{"action":"send","path":"reports/fixture.txt"},ctx).startswith("status=started")
    rt.send_file.assert_called_once_with(123,t.workspace/"reports/fixture.txt")
    assert t.execute("workspace",{"action":"delete","path":"reports/fixture.txt"},ctx).startswith("status=done")
    assert t.execute("workspace",{"action":"read","path":"reports/fixture.txt"},ctx).startswith("status=failed")


def test_background_scope_enforced(tools):
    t,state,rt=tools
    ctx={"origin":"task"}
    assert all(d["name"] in cloud._JOB_TOOLS for d in t.declarations(ctx))
    assert t.execute("home_computer",{"action":"wake"},ctx).startswith("status=failed")
    assert t.execute("save_memory",{"key":"x","value":"y"},ctx).startswith("status=failed")
    t.execute("workspace",{"action":"write","path":"test.txt","content":"fixture"},ctx)
    for action in ("send","delete"):
        assert t.execute("workspace",{"action":action,"path":"test.txt"},ctx).startswith("status=failed")
    assert (t.workspace/"test.txt").read_text()=="fixture"
    rt.send_file.assert_not_called()


def test_workspace_outside_denied(tools,tmp_path):
    t,_,_=tools
    outside=tmp_path/"outside.txt";outside.write_text("fixture outside")
    ctx={"origin":"telegram"}
    for action in ("read","write","delete","send"):
        assert t.execute("workspace",{"action":action,"path":"../outside.txt","content":"modified"},ctx).startswith("status=failed")
    assert outside.read_text()=="fixture outside"


def test_cloud_command_permission_and_delivery(tools):
    t,state,rt=tools
    ctx={"origin":"telegram","chat":456}
    assert t.execute("home_computer",{"action":"command","instruction":"fixt"},ctx).startswith("status=failed")
    state.desktop_seen({"accept_commands":False})
    assert t.execute("home_computer",{"action":"command","instruction":"fixt"},ctx).startswith("status=failed")
    state.desktop_seen({"accept_commands":True})
    assert t.execute("home_computer",{"action":"command","instruction":"fixture"},ctx).startswith("status=started")
    cmd,=state.take_commands()
    assert cmd["text"]=="fixture" and cmd["status"]=="delivered"
    assert state.take_commands()==[]
    assert state.command_output(cmd["id"],{"done":True,"text":"fixture"})
    rt.relay_output.assert_called_once_with(456,{"done":True,"text":"fixture"})
    assert not state.command_output(cmd["id"],{"done":True})


def test_clean_memory_saved_and_delta(tools,monkeypatch):
    t,state,_=tools
    update=Mock()
    monkeypatch.setattr(memory_manager,"update_memory",update)
    ctx={"origin":"telegram"}
    assert "saved silently" in t.execute("save_memory",{"category":"identity","key":"name","value":"Fixture Person"},ctx)
    update.assert_called_once_with({"identity":{"name":{"value":"Fixture Person"}}})


def test_wake_packet_and_udp_boundary(monkeypatch):
    mac="01:23:45:67:89:ab"
    assert cloud.magic_packet(mac)==b"\xff"*6+bytes.fromhex("0123456789ab")*16
    with pytest.raises(ValueError): cloud.magic_packet("invalid")
    sock=Mock()
    sock.__enter__=Mock(return_value=sock)
    sock.__exit__=Mock()
    monkeypatch.setattr(cloud.socket,"socket",lambda *_:sock)
    monkeypatch.setattr(cloud.socket,"gethostbyname",lambda _:"192.0.2.10")
    cfg={"wake_host":"fixture.invalid","wake_mac":mac,"wake_port":7}
    assert cloud.wake_configured(cfg)
    assert "UDP 7, 9" in cloud.send_wake(cfg)
    assert sock.sendto.call_count==6
