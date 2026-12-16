import probe

ACCEPT = "Sent Access-Request Id 12\nReceived Access-Accept Id 12 from 172.30.50.10:1812\n"
REJECT = "Sent Access-Request Id 13\nReceived Access-Reject Id 13 from 172.30.50.10:1812\n"
TIMEOUT = "(0) No reply from server for ID 14 socket 3\n"
STATS = ("Received Access-Accept Id 1\n"
         "\tFreeRADIUS-Total-Access-Requests = 42\n"
         "\tFreeRADIUS-Total-Access-Accepts = 21\n"
         "\tFreeRADIUS-Total-Access-Rejects = 21\n")


def test_accept():
    assert probe.parse_reply(ACCEPT) == "accept"


def test_reject():
    assert probe.parse_reply(REJECT) == "reject"


def test_timeout():
    assert probe.parse_reply(TIMEOUT) == "timeout"


def test_illisible():
    assert probe.parse_reply("n'importe quoi") == "error"


def test_stats():
    s = probe.parse_stats(STATS)
    assert s["FreeRADIUS-Total-Access-Requests"] == 42
    assert s["FreeRADIUS-Total-Access-Rejects"] == 21


def test_check_auth_valid(monkeypatch):
    monkeypatch.setattr(probe, "radclient", lambda *a, **k: ACCEPT)
    probe.check_auth("valid", "x", "accept")
    assert probe.AUTH_OK.labels("valid")._value.get() == 1


def test_check_auth_server_accepts_bad_password(monkeypatch):
    monkeypatch.setattr(probe, "radclient", lambda *a, **k: ACCEPT)
    probe.check_auth("invalid", "faux", "reject")
    assert probe.AUTH_OK.labels("invalid")._value.get() == 0
