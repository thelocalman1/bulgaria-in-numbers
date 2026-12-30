"""One headless Chrome driven over its DevTools pipe, with the standard library only.

Starting Chrome takes longer than drawing a picture, so a script that makes hundreds of pictures
keeps one browser open and changes the page inside it.
"""
from __future__ import annotations

import base64
import json
import os
import select
import subprocess
import tempfile
import time


class Chrome:
    def __init__(self, binary: str, width: int, height: int, scale: float, timeout: float = 60):
        self.size, self.timeout, self.n, self.buf, self.session = (width, height, scale), timeout, 0, b"", None
        self.profile = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        r_in, self.w = os.pipe()       # Chrome reads commands on fd 3
        self.r, w_out = os.pipe()      # and answers on fd 4
        # The shell moves the two pipe ends to the numbers Chrome expects.
        cmd = [binary, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
               "--remote-debugging-pipe", f"--user-data-dir={self.profile.name}", "about:blank"]
        self.proc = subprocess.Popen(["bash", "-c", f'exec 3<&{r_in} 4>&{w_out}; exec "$@"', "bash", *cmd],
                                     pass_fds=(r_in, w_out), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(r_in)
        os.close(w_out)

    def __enter__(self) -> "Chrome":
        try:
            target = self.call("Target.createTarget", url="about:blank")["targetId"]
            self.session = self.call("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
            w, h, s = self.size
            self.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=s, mobile=False)
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_exc) -> None:
        self.proc.kill()
        self.proc.wait()
        os.close(self.w)
        os.close(self.r)
        self.profile.cleanup()

    def call(self, method: str, **params) -> dict:
        self.n += 1
        msg = {"id": self.n, "method": method, "params": params}
        if self.session:
            msg["sessionId"] = self.session
        data = json.dumps(msg).encode() + b"\0"
        while data:
            data = data[os.write(self.w, data):]
        end = time.monotonic() + self.timeout
        while True:
            while b"\0" in self.buf:
                raw, self.buf = self.buf.split(b"\0", 1)
                answer = json.loads(raw)
                if answer.get("id") == self.n:
                    if "error" in answer:
                        raise RuntimeError(f"{method}: {answer['error'].get('message')}")
                    return answer["result"]
            if not select.select([self.r], [], [], max(0, end - time.monotonic()))[0]:
                raise RuntimeError(f"Chrome did not answer {method}")
            chunk = os.read(self.r, 1 << 20)
            if not chunk:
                raise RuntimeError("Chrome closed")
            self.buf += chunk

    def open(self, url: str) -> None:
        self.call("Page.navigate", url=url)
        end = time.monotonic() + self.timeout
        while self.run("location.href+' '+document.readyState") != f"{url} complete":
            if time.monotonic() > end:
                raise RuntimeError(f"{url} did not load")
            time.sleep(.05)

    def run(self, js: str):
        """The value of a JavaScript expression (promises are awaited)."""
        r = self.call("Runtime.evaluate", expression=js, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"].get("exception", {}).get("description", "script error"))
        return r["result"].get("value")

    def screenshot(self) -> bytes:
        return base64.b64decode(self.call("Page.captureScreenshot", format="png")["data"])
