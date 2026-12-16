"""In-process network guard.

Call install() before anything else. After that, this Python process cannot open
connections to anything except the local machine, and cannot resolve outside
hostnames. For a guarantee that does not depend on this code, also add the
Windows Firewall rule shown in README.md.
"""
import socket

_LOOPBACK = {"127.0.0.1", "::1", "localhost", "0.0.0.0", ""}
_installed = False


class NetworkBlocked(PermissionError):
    pass


def _host_of(address):
    if isinstance(address, tuple) and address:
        return str(address[0])
    return None  # AF_UNIX / unknown: not an internet address


def install():
    global _installed
    if _installed:
        return
    _installed = True

    orig_connect = socket.socket.connect
    orig_connect_ex = socket.socket.connect_ex
    orig_getaddrinfo = socket.getaddrinfo

    def check(host):
        if host is not None and host not in _LOOPBACK and not host.startswith("127."):
            raise NetworkBlocked(f"Project Companion blocked a connection to {host}")

    def connect(self, address):
        check(_host_of(address))
        return orig_connect(self, address)

    def connect_ex(self, address):
        check(_host_of(address))
        return orig_connect_ex(self, address)

    def getaddrinfo(host, *args, **kwargs):
        if host is not None:
            check(str(host))
        return orig_getaddrinfo(host, *args, **kwargs)

    socket.socket.connect = connect
    socket.socket.connect_ex = connect_ex
    socket.getaddrinfo = getaddrinfo
