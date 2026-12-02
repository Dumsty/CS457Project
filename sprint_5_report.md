# Sprint 5 Report: Link Degradation, Reconnection, and Retrospective

**Student:** Dustin Headington | **Course:** CS 457

# Part A: Impairment & Stateful Reconnection Testing

## A.1 CML Link Condition Parameters

> **TODO:** add the screenshot and the values you applied.

| Setting | Required | Applied |
|---|---|---|
| Link | Gi0/3 or a client link | TODO |
| Round-trip latency | 100-250 ms | TODO |
| Jitter | 20 ms | TODO |
| Packet loss | 5-10% | TODO |
| Measured ping RTT / loss | | TODO |

![CML link condition](images/s5_link_condition.png)

## A.2 Wireshark Link Degradation Analysis

Capture file: `sprint_5_degraded_network.pcap`

### Retransmissions (`tcp.analysis.retransmission`)

![Retransmissions](images/s5_retransmission.png)

TCP resends a segment when it is not acknowledged, either after the retransmission timer expires or after repeated duplicate ACKs.

> **TODO:** give frame numbers, sequence numbers, direction, which game message was resent, and the delay since the original.

### Duplicate ACKs and out-of-order segments (`tcp.analysis.duplicate_ack`, `tcp.analysis.out_of_order`)

![Duplicate ACKs](images/s5_dup_ack.png)

When a segment is missing and later data arrives, the receiver repeats the ACK for the last byte it has in order.

> **TODO:** give frame numbers, the repeated ACK number, and the missing segment. Note any out-of-order frames.

### Timeouts and RTT delay (`tcp.analysis.ack_rtt > 0.1`)

![RTT delay](images/s5_rtt.png)

> **TODO:** give example frame pairs with their delta times, and compare them with the configured latency.

## A.3 Stateful Reconnection Console Logs

> **These logs are from a localhost run with no link impairment. TODO: replace them with the output from your CML run.**

Alice made a move, Bob replied, Alice pressed Ctrl+C, then relaunched and entered the same name.

### Server: disconnect, preserved state, reattach

```text
15:24:21 Server listening on 0.0.0.0:8765
15:24:21 [FSM] INIT -> WAITING_FOR_PLAYERS
15:24:23 Connection from 127.0.0.1:39950
15:24:23 'Alice' joined as Player_1 (X)
15:24:24 Connection from 127.0.0.1:53494
15:24:24 'Bob' joined as Player_2 (O)
15:24:24 [FSM] WAITING_FOR_PLAYERS -> GAME_START
15:24:24 First turn: Player_1
15:24:24 [FSM] GAME_START -> PLAYER_TURN
15:24:25 [FSM] PLAYER_TURN -> EVALUATE_MOVE
15:24:25 Player_1 (X) played (1, 1)
15:24:25 [FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
15:24:25 [FSM] CHECK_WIN_DRAW -> PLAYER_TURN
15:24:26 [FSM] PLAYER_TURN -> EVALUATE_MOVE
15:24:26 Player_2 (O) played (0, 0)
15:24:26 [FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
15:24:26 [FSM] CHECK_WIN_DRAW -> PLAYER_TURN
15:24:27 recv() from 127.0.0.1:39950 raised ConnectionResetError: [Errno 104] Connection reset by peer
15:24:27 Player_1 ('Alice') is TEMPORARILY_DISCONNECTED; holding the game for 60 s
15:24:27 Preserved: board=[['O', '-', '-'], ['-', 'X', '-'], ['-', '-', '-']] next_turn=Player_1 scores={'Player_1': 0, 'Player_2': 0}
15:24:27 [FSM] PLAYER_TURN -> PAUSED
15:24:27 Closed connection from 127.0.0.1:39950
15:24:30 Connection from 127.0.0.1:53502
15:24:30 Player_1 ('Alice') reconnected; board=[['O', '-', '-'], ['-', 'X', '-'], ['-', '-', '-']] next_turn=Player_1 scores={'Player_1': 0, 'Player_2': 0}
15:24:30 [FSM] PAUSED -> PLAYER_TURN
```

Ctrl+C makes the client close with a TCP RST, so the server gets `ConnectionResetError`. A killed process or closed terminal usually sends FIN instead, which appears as end-of-stream and is handled the same way. A cut link appears as `TimeoutError`.

### Client 1: abrupt drop

```text
>>> Your turn (X). Enter row and column, e.g. '1 2' (q to quit):
^C
Connection dropped.
Disconnected from the server.
To resume, run the client again and enter the same name.
```

### Client 1: relaunch and `STATE_RESUME`

```text
Resolved localhost -> 127.0.0.1
Enter your name: Alice
Connected to localhost:8765

========================================
GAME RESUMED - you are Player_1 (X)
Score: Player_1 (X, you): 0  |  Player_2 (O): 0
========================================

       0   1   2
   0   O |   |  
      ---+---+---
   1     | X |  
      ---+---+---
   2     |   |  

>>> Your turn (X). Enter row and column, e.g. '1 2' (q to quit):
```

### Client 2: paused, then resumed

```text
[PAUSED] Opponent disconnected. Waiting up to 60 seconds for them to return...

========================================
GAME RESUMED - you are Player_2 (O)
Score: Player_1 (X): 0  |  Player_2 (O, you): 0
========================================

       0   1   2
   0   O |   |  
      ---+---+---
   1     | X |  
      ---+---+---
   2     |   |  

... Waiting for Player_1 (X) to move...
```

The board, turn, and score match before and after. A match is a single game, so the score is 0-0 until it ends.

## A.4 Design and Testing

| Concern | Handling |
|---|---|
| Client drops | Seat marked `TEMPORARILY_DISCONNECTED`, room `PAUSED`, 60 s grace period |
| Link cut silently | TCP keepalive and a 30 s `TCP_USER_TIMEOUT`; a reconnect also replaces a stale socket |
| Intentional quit | `q` sends `DISCONNECT` and forfeits |
| Old timer fires after a reconnect | Timer rechecks status and drop count under the lock |
| Small messages | `TCP_NODELAY`, so Nagle's algorithm does not delay them |

The automated tests (25, all passing on localhost) cover resume after FIN and after RST, moves while paused, grace expiry, both players dropping, takeover of a stale socket, and duplicate names. They do not cover a real cut link, so the keepalive and user timeout settings are untested.

# Part B: Architectural Choices & Retrospective

## B.1 Concurrency Model: Threads vs. Selectors

I use one thread per client with one shared room protected by one `threading.Lock`.

| Factor | Threads (chosen) | `selectors` |
|---|---|---|
| Code shape | Each client is a simple blocking loop | One event loop with per-socket state and callbacks |
| Memory overhead | A stack per thread; negligible for 2 players | Lower per connection |
| Context switching | Present, negligible at this scale; threads mostly block on I/O | None between connections |
| Synchronization | Needs a lock around shared state | Not needed with a single thread |
| State isolation | Each worker has its own receive buffer; the room is shared | Buffers kept per socket by hand |
| Grace timers | `threading.Timer` plus a check under the lock | Computed as the `select()` timeout |
| Blocking sends | A slow `sendall()` under the lock can delay the other player | Needs non-blocking writes and output buffers |
| Scalability | Poor for thousands of clients | Much better |

The server runs one two-player game, so readability matters more than scalability. Reconnection showed the cost of threads: timers and stale workers can race with a new connection, which required the checks described in the concurrency design. A queue per client with its own sender thread would remove sends from the critical section; at a few hundred bytes per message I did not add it.

## B.2 Libraries

All are from the Python standard library.

| Library | Used for | Why |
|---|---|---|
| `socket` | TCP connections, DNS lookup, socket options | Direct control of the transport the protocol is built on |
| `threading` | Worker threads, lock, grace timers, client input thread | Matches the chosen concurrency model |
| `json` | Message serialization | Readable in Wireshark, no schema tooling |
| `argparse` | Command-line flags | Validation and `-h` for free |
| `logging` | Timestamped server logs | Shows FSM transitions and disconnects |
| `struct` | Packing `SO_LINGER` | Needed to send RST on Ctrl+C |
| `random` | Choosing the first player | Sufficient for a game |
| `time` | Message timestamps | Required by the message format |
| `sys` | Exit codes, standard input and output | Script behavior |
| `unittest`, `subprocess`, `os` | Tests against a real server process | No test dependencies |

`selectors` is not used, for the reasons in B.1.

## B.3 Retrospective

> **TODO:** this is a draft based on the repository. Rewrite it with your own experience before submitting.

### What went right

- Writing the protocol and FSM first gave the code a clear contract.
- Keeping framing and validation in `protocol.py`, with no sockets, made it easy to test.
- Newline-delimited JSON is easy to read in logs and captures.
- A single lock kept turn checks and board updates consistent.
- One router with three connected subnets needed no static routes.

### What could be improved

- Reconnection was not in the original design. Forfeit-on-disconnect had to become pause-and-resume, changing the protocol, FSM, server, and client.
- The client sent `DISCONNECT` on Ctrl+C, which made an abrupt exit look like a deliberate quit.
- The original plan had two routers; the delivered topology has one.
- Identity is only the alias. A session token returned at game start would stop seat takeover.
- Future features: multiple rooms, best-of-N matches with running scores, and TLS.

## Video

> **TODO:** link to `sprint_5_video_walkthrough.mp4`.
