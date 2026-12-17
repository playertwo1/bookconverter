"""Regression tests for legacy HTTP translators: timeouts and error payloads."""

from unittest.mock import Mock

import pytest
import requests

from book_maker.translator.caiyun_translator import Caiyun
from book_maker.translator.deepl_translator import DeepL
from book_maker.translator.tencent_transmart_translator import TencentTranSmart


def _mock_response(json_data=None, text="", ok=True, json_error=None, status_code=200):
    resp = Mock()
    resp.ok = ok
    resp.text = text
    resp.status_code = status_code
    if json_error is not None:
        resp.json.side_effect = json_error
    else:
        resp.json.return_value = json_data
    if not ok:
        resp.raise_for_status.side_effect = requests.HTTPError(f"HTTP {status_code}")
    else:
        resp.raise_for_status.return_value = None
    return resp


class TestDeepLTranslator:
    def test_passes_finite_timeout_on_initial_and_retry_requests(self, monkeypatch):
        timeouts = []

        def fake_request(method, url, **kwargs):
            timeouts.append(kwargs.get("timeout"))
            if len(timeouts) == 1:
                raise requests.ConnectionError("transient failure")
            return _mock_response({"text": "Ola"})

        monkeypatch.setattr(requests, "request", fake_request)
        monkeypatch.setattr(
            "book_maker.translator.deepl_translator.time.sleep", lambda _: None
        )

        translator = DeepL("key1", "pt-br")
        assert translator.translate("Hello") == "Ola"
        assert len(timeouts) == 2
        assert all(isinstance(t, (int, float)) and t > 0 for t in timeouts)


class TestCaiyunTranslator:
    def test_passes_timeout_and_handles_non_json_error_payload(self, monkeypatch):
        timeouts = []

        def fake_request(method, url, **kwargs):
            timeouts.append(kwargs.get("timeout"))
            if len(timeouts) == 1:
                return _mock_response(
                    text="<html>502 Bad Gateway</html>",
                    json_error=ValueError("No JSON object could be decoded"),
                )
            return _mock_response({"target": "你好"})

        monkeypatch.setattr(requests, "request", fake_request)
        monkeypatch.setattr(
            "book_maker.translator.caiyun_translator.time.sleep", lambda _: None
        )

        translator = Caiyun("token1", "simplified chinese")
        assert translator.translate("Hello") == "你好"
        assert len(timeouts) == 2
        assert all(isinstance(t, (int, float)) and t > 0 for t in timeouts)

    def test_handles_json_error_payload_without_message_key(self, monkeypatch):
        calls = 0

        def fake_request(method, url, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 1:
                return _mock_response(
                    {"error": "rate_limited"}, text='{"error":"rate_limited"}'
                )
            return _mock_response({"target": "World"})

        monkeypatch.setattr(requests, "request", fake_request)
        monkeypatch.setattr(
            "book_maker.translator.caiyun_translator.time.sleep", lambda _: None
        )

        translator = Caiyun("token1", "english")
        assert translator.translate("世界") == "World"
        assert calls == 2


class TestTencentTranSmartTranslator:
    def test_text_analysis_passes_timeout_and_raises_for_status_on_error(self):
        translator = TencentTranSmart("k", "english")
        captured = {}

        def fake_post(url, **kwargs):
            captured["timeout"] = kwargs.get("timeout")
            return _mock_response(ok=False, status_code=503, text="Service Unavailable")

        translator.session.post = fake_post

        with pytest.raises(requests.HTTPError, match="HTTP 503"):
            translator.translate("Hello")

        assert isinstance(captured["timeout"], (int, float)) and captured["timeout"] > 0

    def test_text_analysis_success_passes_timeout(self):
        translator = TencentTranSmart("k", "english")
        timeouts = []

        def fake_post(url, **kwargs):
            timeouts.append(kwargs.get("timeout"))
            fn = kwargs["json"]["header"]["fn"]
            if fn == "text_analysis":
                return _mock_response(
                    {"language": "zh", "sentence_list": [{"tgt_str": "你好"}]}
                )
            return _mock_response({"auto_translation": ["", "Hello", ""]})

        translator.session.post = fake_post

        assert translator.translate("你好") == "Hello"
        assert len(timeouts) == 2
        assert all(isinstance(t, (int, float)) and t > 0 for t in timeouts)
