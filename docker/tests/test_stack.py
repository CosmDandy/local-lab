"""Run with `uv run docker/tests/test_stack.py`; requires the local Docker engine."""

import http.client
import json
import os
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "nginx:1.27-alpine"


def docker(*args, **kwargs):
    return subprocess.check_output(["docker", *args], text=True, **kwargs).strip()


class ComposeTests(unittest.TestCase):
    def test_includes_keep_each_block_isolated(self):
        env = dict(os.environ)
        for name in ("PVE_KVT_TOKEN", "PVE_LOCAL_L_01_TOKEN", "PVE_LOCAL_L_02_TOKEN"):
            env[f"HOMEPAGE_VAR_{name}"] = "test-placeholder"
        config = json.loads(
            docker(
                "compose", "-f", str(ROOT / "compose.yaml"),
                "config", "--format", "json", env=env,
            )
        )
        self.assertEqual(config["name"], "homepage-stack")
        services = config["services"]
        self.assertEqual(
            set(services), {"homepage", "ilo-bridge", "ilo-transport", "imm-bridge"}
        )
        for name, network in (
            ("homepage", "homepage"), ("ilo-bridge", "ilo"),
            ("ilo-transport", "ilo"), ("imm-bridge", "imm"),
        ):
            self.assertEqual(set(services[name]["networks"]), {network})
        self.assertNotIn("depends_on", services["homepage"])
        self.assertEqual(
            services["homepage"]["environment"]["HOMEPAGE_VAR_PVE_LOCAL_L_01_TOKEN"],
            "test-placeholder",
        )
        self.assertEqual(
            services["homepage"]["post_start"][0]["command"],
            ["sh", "/usr/local/bin/revalidate-config"],
        )
        self.assertNotIn("ports", services["ilo-transport"])
        for name in ("ilo-bridge", "imm-bridge"):
            self.assertTrue(
                all(port["host_ip"] == "127.0.0.1" for port in services[name]["ports"])
            )
            mounts = services[name]["volumes"]
            self.assertTrue(any(
                m["type"] == "volume" and m["target"] == "/var/cache/nginx/bmc"
                for m in mounts
            ))
            self.assertTrue(any(
                m["source"] == str(ROOT / name / "nginx.conf") and m["read_only"]
                for m in mounts
            ))
        self.assertEqual(
            services["ilo-transport"]["build"]["context"], str(ROOT / "ilo-bridge")
        )
        self.assertTrue(any(
            m["source"] == str(ROOT / "homepage/config")
            for m in services["homepage"]["volumes"]
        ))


class CacheTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prefix = f"homepage-stack-test-{uuid.uuid4().hex[:8]}"
        cls.containers = []
        cls.volumes = []
        cls.temp = tempfile.TemporaryDirectory(
            prefix="homepage-stack-test-", dir=os.environ.get("TMPDIR")
        )
        cls.addClassCleanup(cls.cleanup)
        cls.directory = Path(cls.temp.name)
        docker("network", "create", cls.prefix)
        fixture = cls.directory / "fixture.conf"
        fixture.write_text('''events {}
http {
    server {
        listen 80;
        listen 8443;
        client_max_body_size 0;
        default_type application/javascript;
        add_header X-Upstream-Host $http_host always;
        location = /js/json2.js {
            add_header Set-Cookie "token=fixture; Secure; HttpOnly";
            return 200 "cookie-$request_id";
        }
        location = /js/jquery.js {
            add_header Cache-Control private;
            return 200 "private-$request_id";
        }
        location = /js/jquery-ui.js {
            add_header Cache-Control no-store;
            return 200 "no-store-$request_id";
        }
        location = /js/private.js {
            default_type application/json;
            return 200 '{"nonce":"$request_id"}';
        }
        location = /css/error.css { return 404 "missing-$request_id"; }
        location = /redirect { return 302 http://10.0.1.100/login; }
        location / { return 200 "asset-$request_id"; }
    }
}
''')
        name = f"{cls.prefix}-upstream"
        cls.containers.append(name)
        docker(
            "run", "-d", "--name", name, "--network", cls.prefix,
            "--network-alias", "ilo-transport",
            "-v", f"{fixture}:/etc/nginx/nginx.conf:ro", IMAGE,
        )
        cls.ports = {}
        for kind in ("ilo", "imm"):
            text = (ROOT / f"{kind}-bridge/nginx.conf").read_text()
            if kind == "imm":
                text = text.replace("server 10.0.1.100:80;", "server ilo-transport:80;")
            (cls.directory / f"{kind}.conf").write_text(text)
            volume = f"{cls.prefix}-{kind}-cache"
            cls.volumes.append(volume)
            docker("volume", "create", volume)
            cls.start_proxy(kind)

    @classmethod
    def start_proxy(cls, kind):
        name = f"{cls.prefix}-{kind}"
        if name not in cls.containers:
            cls.containers.append(name)
        port = "8443" if kind == "ilo" else "8070"
        docker("run", "-d", "--name", name, "--network", cls.prefix,
               "-p", f"127.0.0.1::{port}",
               "-v", f"{cls.directory / (kind + '.conf')}:/etc/nginx/nginx.conf:ro",
               "-v", f"{cls.prefix}-{kind}-cache:/var/cache/nginx/bmc", IMAGE)
        cls.ports[kind] = docker("port", name, port).rsplit(":", 1)[1]
        deadline = time.monotonic() + 10
        while True:
            try:
                cls.request(kind, "/")
                return
            except (
                urllib.error.URLError, TimeoutError,
                ConnectionError, http.client.HTTPException,
            ) as error:
                if time.monotonic() >= deadline:
                    raise AssertionError(docker("logs", name)) from error
                time.sleep(0.1)

    @classmethod
    def cleanup(cls):
        for name in reversed(cls.containers):
            subprocess.run(
                ["docker", "rm", "-f", name],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        for name in cls.volumes:
            subprocess.run(
                ["docker", "volume", "rm", name],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        subprocess.run(
            ["docker", "network", "rm", cls.prefix],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        cls.temp.cleanup()

    @classmethod
    def request(cls, kind, path, headers=None, method="GET", data=None):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        request = urllib.request.Request(
            f"http://127.0.0.1:{cls.ports[kind]}{path}",
            headers=headers or {}, method=method, data=data,
        )
        try:
            response = opener.open(request, timeout=3)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            return response.status, response.headers, response.read()

    def test_public_static_hits_and_survives_container_recreation(self):
        for kind in ("ilo", "imm"):
            with self.subTest(kind=kind):
                first = self.request(kind, "/css/eov.css")
                second = self.request(kind, "/css/eov.css")
                self.assertEqual(first[0], 200)
                self.assertEqual(second[1].get("X-BMC-Cache"), "HIT")
                self.assertEqual(first[2], second[2])
                docker("rm", "-f", f"{self.prefix}-{kind}")
                self.start_proxy(kind)
                third = self.request(kind, "/css/eov.css")
                self.assertEqual(third[1].get("X-BMC-Cache"), "HIT")
                self.assertEqual(first[2], third[2])

    def test_auth_cookies_post_dynamic_and_origin_privacy_never_hit(self):
        for kind in ("ilo", "imm"):
            self.request(kind, "/js/iLO.js")
            for headers in (
                {"Authorization": "Bearer fixture"},
                {"Cookie": "sessionKey=fixture"},
                {"Cookie": "unknown_session=fixture"},
            ):
                with self.subTest(kind=kind, headers=headers):
                    first = self.request(kind, "/js/iLO.js", headers)
                    second = self.request(kind, "/js/iLO.js", headers)
                    self.assertNotEqual(second[1].get("X-BMC-Cache"), "HIT")
                    self.assertNotEqual(first[2], second[2])
            for path in (
                "/", "/json/login_session", "/html/login.html", "/events",
                "/js/json2.js", "/js/jquery.js", "/js/jquery-ui.js", "/css/error.css",
            ):
                with self.subTest(kind=kind, path=path):
                    first = self.request(kind, path)
                    second = self.request(kind, path)
                    self.assertNotEqual(second[1].get("X-BMC-Cache"), "HIT")
                    self.assertNotEqual(first[2], second[2])
            first = self.request(kind, "/js/iLO.js", method="POST")
            second = self.request(kind, "/js/iLO.js", method="POST")
            self.assertNotEqual(second[1].get("X-BMC-Cache"), "HIT")
            self.assertNotEqual(first[2], second[2])

    def test_ilo_allows_navigation_cookie_and_ignores_static_cache_buster_only(self):
        first = self.request(
            "ilo", "/lang/en/strings.js?_=first", {"Cookie": "sessionUrl=fixture"}
        )
        second = self.request(
            "ilo", "/lang/en/strings.js?_=second", {"Cookie": "sessionUrl=other"}
        )
        self.assertEqual(second[1].get("X-BMC-Cache"), "HIT")
        self.assertEqual(first[2], second[2])
        first = self.request("ilo", "/js/not-allowlisted.js")
        second = self.request("ilo", "/js/not-allowlisted.js")
        self.assertEqual(second[1].get("X-BMC-Cache"), "BYPASS")
        self.assertNotEqual(first[2], second[2])

    def test_ilo_preserves_unlimited_firmware_uploads(self):
        response = self.request(
            "ilo", "/firmware", method="POST", data=b"x" * (1024 * 1024 + 1)
        )
        self.assertEqual(response[0], 200)
        self.assertNotEqual(response[1].get("X-BMC-Cache"), "HIT")

    def test_imm_rejects_queries_and_json_and_preserves_host_and_cookie_rewrite(self):
        for path in ("/css/eov.css?v=1", "/js/private.js"):
            first = self.request("imm", path)
            second = self.request("imm", path)
            self.assertNotEqual(second[1].get("X-BMC-Cache"), "HIT")
            self.assertNotEqual(first[2], second[2])
        response = self.request("imm", "/js/iLO.js")
        self.assertEqual(response[1].get("X-Upstream-Host"), "10.0.1.100")
        response = self.request("imm", "/js/json2.js")
        self.assertIn("HttpOnly", response[1].get("Set-Cookie"))
        self.assertNotIn("secure", response[1].get("Set-Cookie").lower())
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.ports["imm"], timeout=3
        )
        try:
            connection.request("GET", "/redirect")
            redirect = connection.getresponse()
            self.assertEqual(redirect.status, 302)
            self.assertEqual(
                redirect.getheader("Location"), "http://127.0.0.1:8070/login"
            )
            redirect.read()
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
