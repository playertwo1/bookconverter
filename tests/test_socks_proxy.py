"""Offline regression tests for SOCKS5/SOCKS5H proxy support in requests and PyInstaller."""

import io
from pathlib import Path

import pytest
import requests
import urllib3
from urllib3.contrib.socks import SOCKSHTTPSConnectionPool, SOCKSProxyManager

from book_maker.translator.deepl_translator import DeepL
from book_maker.translator.google_translator import Google

ROOT = Path(__file__).resolve().parents[1]


def _fake_urllib3_response(payload: bytes) -> urllib3.HTTPResponse:
    return urllib3.HTTPResponse(
        body=io.BytesIO(payload),
        headers={"Content-Type": "application/json"},
        status=200,
        preload_content=False,
    )


@pytest.mark.parametrize(
    "proxy_url,expected_rdns",
    [
        ("socks5://127.0.0.1:1080", False),
        ("socks5h://127.0.0.1:1080", True),
    ],
)
def test_requests_adapter_resolves_socks_proxy_manager(proxy_url, expected_rdns):
    session = requests.Session()
    adapter = session.get_adapter("https://translate.google.com")
    manager = adapter.proxy_manager_for(proxy_url)

    assert isinstance(manager, SOCKSProxyManager)
    socks_opts = manager.connection_pool_kw["_socks_options"]
    assert socks_opts["proxy_host"] == "127.0.0.1"
    assert socks_opts["proxy_port"] == 1080
    assert socks_opts["rdns"] is expected_rdns


@pytest.mark.parametrize(
    "proxy_url,expected_rdns",
    [
        ("socks5://127.0.0.1:1080", False),
        ("socks5h://127.0.0.1:1080", True),
    ],
)
def test_google_translator_dispatches_via_socks_proxy(
    monkeypatch, proxy_url, expected_rdns
):
    monkeypatch.setenv("http_proxy", proxy_url)
    monkeypatch.setenv("https_proxy", proxy_url)
    monkeypatch.delenv("no_proxy", raising=False)
    monkeypatch.delenv("NO_PROXY", raising=False)

    captured = {}

    def fake_urlopen(self, method, url, **kwargs):
        captured["socks_options"] = dict(self.conn_kw["_socks_options"])
        captured["method"] = method
        return _fake_urllib3_response(b'{"sentences": [{"trans": "Ola"}]}')

    monkeypatch.setattr(SOCKSHTTPSConnectionPool, "urlopen", fake_urlopen)

    translator = Google("", "pt-br")
    assert translator.translate("Hello") == "Ola"
    assert captured["method"] == "POST"
    assert captured["socks_options"]["proxy_host"] == "127.0.0.1"
    assert captured["socks_options"]["proxy_port"] == 1080
    assert captured["socks_options"]["rdns"] is expected_rdns


@pytest.mark.parametrize(
    "proxy_url,expected_rdns",
    [
        ("socks5://127.0.0.1:1080", False),
        ("socks5h://127.0.0.1:1080", True),
    ],
)
def test_deepl_translator_dispatches_via_socks_proxy(
    monkeypatch, proxy_url, expected_rdns
):
    monkeypatch.setenv("http_proxy", proxy_url)
    monkeypatch.setenv("https_proxy", proxy_url)
    monkeypatch.delenv("no_proxy", raising=False)
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.setattr(
        "book_maker.translator.deepl_translator.time.sleep", lambda _: None
    )

    captured = {}

    def fake_urlopen(self, method, url, **kwargs):
        captured["socks_options"] = dict(self.conn_kw["_socks_options"])
        captured["method"] = method
        return _fake_urllib3_response(b'{"text": "Ola"}')

    monkeypatch.setattr(SOCKSHTTPSConnectionPool, "urlopen", fake_urlopen)

    translator = DeepL("key1", "pt-br")
    assert translator.translate("Hello") == "Ola"
    assert captured["method"] == "POST"
    assert captured["socks_options"]["proxy_host"] == "127.0.0.1"
    assert captured["socks_options"]["proxy_port"] == 1080
    assert captured["socks_options"]["rdns"] is expected_rdns


def test_pyinstaller_spec_includes_socks_hidden_imports():
    spec_text = (ROOT / "tools" / "windows_gui" / "bookconverter.spec").read_text(
        encoding="utf-8"
    )
    assert '"socks"' in spec_text
    assert '"urllib3.contrib.socks"' in spec_text
