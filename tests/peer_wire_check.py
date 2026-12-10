"""Exercise the real crawler with synthetic loopback peers; no BTG network traffic."""
import hashlib
import socket
import struct
import subprocess
import sys
import threading
import time

MAGIC = bytes.fromhex("e1476d44")


def message(command, payload=b""):
    checksum = hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    return MAGIC + command.encode().ljust(12, b"\0") + struct.pack("<I", len(payload)) + checksum + payload


def address(ip):
    return struct.pack("<Q", 9) + b"\0" * 10 + b"\xff\xff" + socket.inet_aton(ip) + struct.pack(">H", 8338)


def version(protocol):
    agent = b"/BTG:0.17.1/"
    payload = struct.pack("<iQq", protocol, 9, int(time.time()))
    payload += address("127.0.0.1") * 2 + struct.pack("<Q", 1)
    payload += bytes([len(agent)]) + agent + struct.pack("<i", 100)
    return message("version", payload)


def addr(ips):
    return message("addr", bytes([len(ips)]) + b"".join(struct.pack("<I", int(time.time())) + address(ip) for ip in ips))


def check(executable, name, messages, count, expect_getaddr):
    received = bytearray()
    failures = []
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        server.settimeout(5)
        port = server.getsockname()[1]

        def peer():
            try:
                connection, _ = server.accept()
                with connection:
                    connection.settimeout(2)
                    received.extend(connection.recv(65536))
                    connection.sendall(messages)
                    while True:
                        try:
                            data = connection.recv(65536)
                        except socket.timeout:
                            break
                        if not data:
                            break
                        received.extend(data)
            except Exception as exc:
                failures.append(exc)

        worker = threading.Thread(target=peer)
        worker.start()
        result = subprocess.run([executable, str(port)], capture_output=True, text=True, timeout=8)
        worker.join(timeout=5)
        assert not worker.is_alive() and not failures, (name, failures)
    assert result.returncode == 0, (name, result.stderr)
    assert "harvested={}".format(count) in result.stdout, (name, result.stdout)
    assert (b"getaddr\0" in received) == expect_getaddr, (name, received)
    assert "9.9.9.9" not in result.stdout, (name, result.stdout)
    print("PASS:", name)


if __name__ == "__main__":
    probe = sys.argv[1]
    check(probe, "addr before rejected version", addr(["9.9.9.9"]) + version(70015), 0, False)
    check(probe, "verack before version", message("verack"), 0, False)
    check(probe, "70015 rejected", version(70015) + message("verack") + addr(["9.9.9.9"]), 0, False)
    check(probe, "70016 accepted, early addr ignored", addr(["9.9.9.9"]) + version(70016) + message("verack") + addr(["8.8.8.8", "1.1.1.1"]), 2, True)
