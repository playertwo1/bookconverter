"""Offline smoke of the frozen CLI against a fake OpenAI endpoint on 127.0.0.1.

python tools/windows_gui/smoke.py <folder with bbm-cli.exe>
python tools/windows_gui/smoke.py --source      (same steps on the sources)
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO), str(REPO / "tests")]
import test_prompt_capture_server as fake  # noqa: E402


class Handler(fake._Handler):
    def do_POST(self):
        limit = self.server.fail_after
        if limit is not None:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length)
            body = json.loads(raw)
            text = fake._user_text(body)
            name = (
                (body.get("response_format") or {}).get("json_schema", {}).get("name")
            )
            probe = (
                name == "structured_output_probe"
                or fake.ROUTE_PROBE_PROMPT in text
                or fake.CLASSIFY_MARKER in text
            )
            if not probe:
                self.server.seen += 1
                if self.server.seen > limit:
                    self.send_error(400, "simulated interruption")
                    return
            self.server.requests.append(body)
            self._reply_json(
                {
                    "id": "x",
                    "object": "chat.completion",
                    "created": 0,
                    "model": "gpt-4o-mini",
                    "choices": [
                        {
                            "index": 0,
                            "message": {
                                "role": "assistant",
                                "content": fake._answer(body),
                            },
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                }
            )
            return
        super().do_POST()


fake._Handler = Handler


def titles(epub):
    with zipfile.ZipFile(epub) as book:
        found = []
        for name in sorted(book.namelist()):
            if name.endswith((".xhtml", ".html", ".htm")):
                match = re.search(
                    r"<title[^>]*>(.*?)</title>", book.read(name).decode("utf-8"), re.S
                )
                if match and match.group(1).strip():
                    found.append((Path(name).name, match.group(1).strip()))
    return found


def translated_count(epub):
    with zipfile.ZipFile(epub) as book:
        return sum(
            book.read(n).decode("utf-8", "replace").count(fake.RENDERED)
            for n in book.namelist()
            if n.endswith((".xhtml", ".html", ".htm"))
        )


def main():
    if sys.argv[1:] == ["--source"]:
        command = [sys.executable, str(REPO / "make_book.py")]
    else:
        command = [str(Path(sys.argv[1]).resolve() / "bbm-cli.exe"), "make_book.py"]
    env = fake._env()
    # Anything that tries to leave the machine hits a closed port.
    env.update(
        HTTP_PROXY="http://127.0.0.1:9",
        HTTPS_PROXY="http://127.0.0.1:9",
        NO_PROXY="127.0.0.1,localhost",
    )
    work = Path(tempfile.mkdtemp(prefix="bbm-smoke-"))
    env.update(HOME=str(work), USERPROFILE=str(work))
    endpoint = fake.CaptureEndpoint()
    endpoint.server.fail_after = None
    endpoint.server.seen = 0

    def run(*args):
        return subprocess.run(
            [*command, *args],
            check=False,
            cwd=work,
            env=env,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )

    def translate(book, *args):
        return run(
            "--book_name",
            str(book),
            "--api_base",
            endpoint.api_base,
            "--key",
            "sk-smoke",
            "--model",
            "gpt-4o-mini",
            "--language",
            "zh-hans",
            *args,
        )

    try:
        help_run = run("--help")
        assert (
            help_run.returncode == 0 and "--retranslate" in help_run.stdout
        ), help_run.stderr
        print("PASS --help")

        original = work / "lemo.epub"
        shutil.copy(REPO / "test_books" / "lemo.epub", original)
        translated = work / "lemo_bilingual.epub"

        proc = translate(
            original, "--test", "--test_num", "20", "--accumulated_num", "1"
        )
        assert proc.returncode == 0 and translated.exists(), proc.stdout + proc.stderr
        assert translated_count(translated) > 0
        assert titles(original) and titles(translated) == titles(original), (
            titles(original),
            titles(translated),
        )
        print(f"PASS translation, {len(titles(original))} head titles preserved")

        before = translated_count(translated)
        with zipfile.ZipFile(original) as book:
            # A text node with no markup inside, so it is found verbatim.
            start = next(
                p.strip()[:40]
                for n in sorted(book.namelist())
                if n.endswith((".xhtml", ".html"))
                for p in re.findall(r">([^<>&]{40,})<", book.read(n).decode("utf-8"))
            )
        sent = len(endpoint.requests)
        proc = translate(original, "--retranslate", str(translated), "", start, "")
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert len(endpoint.requests) > sent, proc.stdout + proc.stderr
        assert translated_count(translated) >= before and titles(translated) == titles(
            original
        )
        print("PASS guided retranslation")

        second = work / "resume" / "lemo.epub"
        second.parent.mkdir()
        shutil.copy(original, second)
        args = ("--test", "--test_num", "20", "--accumulated_num", "1")
        endpoint.server.fail_after, endpoint.server.seen = 8, 0
        proc = translate(second, *args)
        saved = list(second.parent.glob(".*.temp.bin*"))
        assert saved, (
            f"interrupted run left no progress cache ({proc.returncode})\n"
            + proc.stdout[:4000]
        )
        endpoint.server.fail_after, endpoint.server.seen = 10**6, 0
        proc = translate(second, *args, "--resume")
        resumed = endpoint.server.seen
        assert proc.returncode == 0, proc.stdout + proc.stderr
        endpoint.server.seen = 0
        fresh = work / "fresh" / "lemo.epub"
        fresh.parent.mkdir()
        shutil.copy(original, fresh)
        assert translate(fresh, *args).returncode == 0
        total = endpoint.server.seen
        assert 0 < resumed < total, (resumed, total)
        assert titles(second.with_name("lemo_bilingual.epub")) == titles(original)
        print(f"PASS resume: {resumed} requests instead of {total}")
    finally:
        endpoint.close()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
