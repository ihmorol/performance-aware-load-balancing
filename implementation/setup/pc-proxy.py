"""Internet for setup only, on the team PC (setup/pc.md).

Windows' NAT for the Multipass network sends the VM's packets out but drops the
replies, so the VM has no internet of its own. This runs a small HTTP proxy on
this Windows PC, bound to 127.0.0.1, and carries it into the VM over ssh as
http://127.0.0.1:3128. Nothing in Windows' network settings changes, and no
admin rights are needed. Run it while pc-lxd.sh installs, then stop it with
Ctrl+C: the testbed is cut off from the internet again.

    python setup/pc-proxy.py <vm address> <ssh private key>
    python setup/pc-proxy.py --check
"""

from __future__ import annotations

import socket
import subprocess
import sys
import threading
from urllib.parse import urlsplit

PORT = 3128
# Package downloads need only these; anything else is refused.
ALLOWED_PORTS = {80, 443}


def target_of(request_line: str) -> tuple[str, str, int]:
    """Method, host, and port of a proxy request line."""
    method, target, _ = request_line.split(" ", 2)
    if method == "CONNECT":
        host, _, port = target.rpartition(":")
        return method, host.strip("[]"), int(port)
    url = urlsplit(target)
    return method, url.hostname or "", url.port or 80


def pipe(source: socket.socket, sink: socket.socket) -> None:
    try:
        while data := source.recv(65536):
            sink.sendall(data)
    except OSError:
        pass
    finally:
        for end in (source, sink):
            try:
                end.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def handle(client: socket.socket) -> None:
    with client:
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = client.recv(65536)
            if not chunk:
                return
            head += chunk
        try:
            method, host, port = target_of(head.split(b"\r\n", 1)[0].decode("latin-1"))
        except ValueError:
            client.sendall(b"HTTP/1.1 400 Bad Request\r\n\r\n")
            return
        if port not in ALLOWED_PORTS:
            client.sendall(b"HTTP/1.1 403 Forbidden\r\n\r\n")
            return
        try:
            upstream = socket.create_connection((host, port), timeout=30)
        except OSError:
            client.sendall(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
            return
        with upstream:
            upstream.settimeout(None)
            if method == "CONNECT":
                client.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
                upstream.sendall(head.split(b"\r\n\r\n", 1)[1])
            else:
                # Servers must accept the absolute-form request line, so the request goes on as it is.
                # ponytail: a kept-alive connection stays on its first host; apt opens one per host.
                upstream.sendall(head)
            threading.Thread(target=pipe, args=(upstream, client), daemon=True).start()
            pipe(client, upstream)


def check() -> None:
    assert target_of("CONNECT api.snapcraft.io:443 HTTP/1.1") == ("CONNECT", "api.snapcraft.io", 443)
    assert target_of("CONNECT [2620:2d:4000::1]:443 HTTP/1.1") == ("CONNECT", "2620:2d:4000::1", 443)
    assert target_of("GET http://archive.ubuntu.com/ubuntu/dists/ HTTP/1.1") == ("GET", "archive.ubuntu.com", 80)
    assert target_of("GET http://example.org:8080/x HTTP/1.1")[2] == 8080
    print("check passed")


def main() -> None:
    if sys.argv[1:] == ["--check"]:
        check()
        return
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    vm, key = sys.argv[1:]
    server = socket.create_server(("127.0.0.1", PORT))

    def serve() -> None:
        while True:
            client, _ = server.accept()
            threading.Thread(target=handle, args=(client,), daemon=True).start()

    threading.Thread(target=serve, daemon=True).start()
    print(f"proxy on 127.0.0.1:{PORT}; tunnel into {vm} until ssh ends or Ctrl+C", flush=True)
    # -R puts the proxy on the VM's loopback only; it disappears when ssh ends.
    sys.exit(subprocess.call(["ssh", "-N", "-i", key, "-o", "ExitOnForwardFailure=yes",
                              "-o", "StrictHostKeyChecking=accept-new", "-o", "ServerAliveInterval=30",
                              "-R", f"{PORT}:127.0.0.1:{PORT}", f"ubuntu@{vm}"]))


if __name__ == "__main__":
    main()
