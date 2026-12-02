"""Socket options shared by the client and the server (Sprint 5)."""

import socket
import struct

KEEPALIVE_IDLE = 10         # idle seconds before the first probe
KEEPALIVE_INTERVAL = 5      # seconds between probes
KEEPALIVE_COUNT = 3         # unanswered probes before giving up
USER_TIMEOUT_MS = 30000     # how long sent data may stay unacknowledged


def tune(sock):
    """Detect dead links and send small messages immediately.

    A cut link sends no FIN or RST, so recv() would block forever.
    Keepalive covers an idle connection; TCP_USER_TIMEOUT covers one with
    unacknowledged data. Options the platform lacks are skipped.
    """
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    for name, value in (("TCP_KEEPIDLE", KEEPALIVE_IDLE),
                        ("TCP_KEEPINTVL", KEEPALIVE_INTERVAL),
                        ("TCP_KEEPCNT", KEEPALIVE_COUNT),
                        ("TCP_USER_TIMEOUT", USER_TIMEOUT_MS)):
        if hasattr(socket, name):
            sock.setsockopt(socket.IPPROTO_TCP, getattr(socket, name), value)


def abort_on_close(sock):
    """Make the next close() send RST instead of FIN (SO_LINGER, 0 s)."""
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER,
                        struct.pack("ii", 1, 0))
    except OSError:
        pass
