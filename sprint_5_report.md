# Sprint 5 Report: Link Degradation, Reconnection, and Retrospective

**Student:** Dustin Headington | **Course:** CS 457

# Part A: Impairment & Stateful Reconnection Testing

## A.1 CML Link Condition Parameters

| Setting | Required | Applied |
|---|---|---|
| Link | Gi0/3 or a client link | DH-R1 Gi0/3 <-> DH-Server eth0 |
| Latency | 100-250 ms round trip | 100 ms |
| Jitter | 20 ms | 20 ms |
| Packet loss | 5-10% | 7% |
| Bandwidth | not required | 0 (no limit) |

![CML link condition](images/s5_link_condition.png)

### Measured effect

From DH-Client1 (192.168.10.2), across R1 to DH-Server (192.168.20.100):

```text
DH-Client1:~$ ping -4 -c 20 server.headington.edu
PING server.headington.edu (192.168.20.100): 56 data bytes
...
--- server.headington.edu ping statistics ---
20 packets transmitted, 16 packets received, 20% packet loss
round-trip min/avg/max = 178.753/208.097/237.486 ms
```

| Measure | Value | Explanation |
|---|---|---|
| Round-trip time | min 178.8, avg 208.1, max 237.5 ms | Inside the 100-250 ms target. The 100 ms delay is applied in each direction, so a round trip is about 200 ms; jitter spreads it by roughly ±20-30 ms. |
| Loss | 4 of 20 (20%) | An echo crosses the impaired link twice, so 7% per direction gives about 13% expected round-trip loss. Losing 4 of 20 is within normal variation for so few samples. |

Missing sequence numbers 7, 10, 15 and 17 are the lost echoes.

### DNS note

Plain `ping server.headington.edu` failed with `bad address`, although `nslookup` returned 192.168.20.100. BusyBox `ping` also asks for an IPv6 (AAAA) record; R1 has none and answers NXDOMAIN, which `ping` treats as failure. `ping -4` and Python's `socket.gethostbyname()`, which `client.py` uses, both request only IPv4 and resolve correctly. Before the test, the client also had to renew its DHCP lease with `udhcpc -i eth0` because it booted before R1 was ready.

## A.2 Wireshark Link Degradation Analysis

Capture file: `sprint_5_degraded_network.pcap`, taken on the DH-R1 Gi0/3 <-> DH-Server link with the impairment active. It holds 134 frames over 152 s (00:16:48 to 00:19:20 UTC): one complete game including Alice's drop and reconnect. Use the display filter `tcp.port == 8080` to hide the DHCP and CDP background traffic.

Two TCP connections carry the game at first, Bob `192.168.11.2:33628` and Alice `192.168.10.2:38908`; after the reconnect Alice uses port `58694`. Every game message is a single small segment (77-234 bytes), so one lost segment shows up directly as a delayed board update.

Frame numbers and labels below are as shown by Wireshark 4.2.

### Retransmissions (`tcp.analysis.retransmission`)

![Retransmissions](images/s5_retransmission.png)

| Frame | Time (s) | Direction | Message | Original | Resent after |
|---|---|---|---|---|---|
| 65 | 75.755 | Bob -> Server | `MOVE` (1, 1), seq 78, 94 bytes. Wireshark: **TCP Spurious Retransmission** | 61 | 681 ms |
| 67 | 76.233 | Server -> Bob | `STATE_UPDATE`, seq 589, 159 bytes. Wireshark: **TCP Retransmission** | 64 | 504 ms |
| 115 | 123.796 | Server -> Alice | `STATE_UPDATE`, seq 693, 159 bytes. Wireshark: **TCP Retransmission** | 112 | 578 ms |

**Frames 61-68.** Bob sent `MOVE` (1, 1) in frame 61. The server processed it at once; Alice's `STATE_UPDATE` (frame 62) went out 123 ms later. The server's update to Bob, which also carried the ACK for his move, was lost, so neither side heard back. Each retransmitted after its own timeout: the server resent the update (frame 64, 654 ms after Bob's move), and Bob resent his `MOVE` (frame 65, 681 ms after the original). Wireshark marks frame 65 *spurious* because the server had already acknowledged those bytes in frame 64; the ACK simply had not reached Bob yet. The server answered the duplicate with a duplicate ACK (frame 66), resent the update once more (frame 67), and Bob's ACK in frame 68 closed the exchange. Bob saw the board about 0.6 s after Alice did. The server's own log shows the move once, at 00:18:03, so TCP hid the loss from the game.

**Frames 112-116.** The server's `STATE_UPDATE` to Alice after her move was not acknowledged and was resent 578 ms later (frame 115); her ACK arrived 699 ms after the first copy.

Each timeout is 500-700 ms although the measured round trip is about 100-200 ms. Linux requires a minimum retransmission timeout of 200 ms and adds a margin for the variation in round-trip time, which the 20 ms jitter increases.

### Duplicate ACKs and out-of-order segments (`tcp.analysis.duplicate_ack`, `tcp.analysis.out_of_order`)

![Duplicate ACKs](images/s5_dup_ack.png)

| Frame | Time (s) | Direction | What happened |
|---|---|---|---|
| 26, 27 | 46.105, 46.121 | Server -> Alice | The server sent `GAME_START` (seq 1) before `STATE_UPDATE` (seq 145), but jitter delayed `GAME_START` so it appears after the update. Wireshark labels frame 26 **TCP Previous segment not captured** and frame 27 **TCP Out-Of-Order**. |
| 29 | 46.214 | Alice -> Server | **TCP Dup ACK 22#1**: Alice still acknowledges only byte 1 and adds a SACK block for 145-304, telling the server she has the update but not the earlier bytes. Frame 30 then ACKs everything up to 304. |
| 66 | 75.858 | Server -> Bob | **TCP Dup ACK 64#1** with a D-SACK block (SACK 78-172), sent when Bob's retransmitted `MOVE` (frame 65) arrived although the server already had it. |

The client's receive buffer reassembled the stream in order before Python read it, so the line framing in `protocol.py` saw `GAME_START` then `STATE_UPDATE` as sent.

Wireshark also flags frames 50 (**Dup ACK 25#1**) and 99 (**Dup ACK 98#1**). These are repeated ACKs with no new data during idle periods, not responses to a lost game message. Frames 34-52 and 106-109 are TCP **keepalives** ("TCP Keep-Alive" / "TCP Keep-Alive ACK"), sent every 10 s while a connection is idle because `netutil.py` sets `TCP_KEEPIDLE=10`; they deliberately repeat an acknowledged byte and are not caused by loss.

### Timeouts and RTT delay (`tcp.analysis.ack_rtt > 0.1`)

![RTT delay](images/s5_rtt.png)

| Data frame | ACK frame | Message | ACK RTT |
|---|---|---|---|
| 11 | 13 | Bob `CONNECT` | 119 ms |
| 23 | 25 | Alice `CONNECT` | 95 ms |
| 28 | 31 | `STATE_UPDATE` to Bob | 123 ms |
| 53 | 55 | Alice `MOVE` (0, 2) | 127 ms |
| 61 | 64 | Bob `MOVE` (1, 1) | 654 ms (lost reply, see above) |
| 64 | 68 | `STATE_UPDATE` to Bob (retransmitted as 67) | 590 ms |
| 79 | 81 | Alice reconnect `CONNECT` | 104 ms |
| 112 | 116 | `STATE_UPDATE` to Alice | 699 ms (retransmitted) |

28 frames match this filter. Without loss, a segment is acknowledged about 100-150 ms after it crosses the capture point, matching the 100 ms latency and 20 ms jitter applied to this link; a full client-server round trip crosses it twice, giving the ~208 ms measured with `ping`. When a segment is lost, the wait grows to about 650-700 ms because TCP must time out and resend. Players notice this as a board that updates noticeably late.

The three-way handshakes (frames 9-10, 20-21, 76-77) each take 85-120 ms between SYN and SYN-ACK at this point.

### Reconnection on the wire

| Frame | Time (s) | Event |
|---|---|---|
| 72 | 84.489 | Alice's client sends **RST** (Ctrl+C with `SO_LINGER` 0). No `DISCONNECT` message, so this is a drop, not a quit. |
| 73 | 84.614 | Server sends `OPPONENT_DISCONNECTED` (`grace_seconds` 60) to Bob |
| 76-78 | 93.328-93.547 | New handshake from Alice on port 58694 |
| 79 | 93.565 | Alice sends `CONNECT` with the same alias |
| 80, 82 | 93.655, 93.693 | `STATE_RESUME` to Bob and Alice with the preserved board, `next_turn` and scores |
| 118-126 | 127.76-128.04 | `GAME_OVER` to both, then the server closes both connections with FIN |

## A.3 Stateful Reconnection Console Logs

Recorded in CML with the link condition from A.1 active on Gi0/3. Bob (DH-Client2, 192.168.11.2) joined first and became `Player_1` (X); Alice (DH-Client1, 192.168.10.2) became `Player_2` (O), and the server chose her to move first. After two moves, Alice pressed Ctrl+C. She relaunched the client 9 seconds later, entered the same name, and the game continued to a win for Bob.

### Timeline

| Time | Event |
|---|---|
| 00:17:56 | Alice plays (0, 2) |
| 00:18:03 | Bob plays (1, 1) |
| 00:18:12 | Alice presses Ctrl+C; server gets `ConnectionResetError`, marks her `TEMPORARILY_DISCONNECTED`, logs the preserved board, turn and scores, and enters `PAUSED` |
| 00:18:21 | Alice reconnects from a new port (38908 -> 58694); server reattaches her seat, sends `STATE_RESUME` to both, returns to `PLAYER_TURN` |
| 00:18:31 | Alice plays (2, 1): still her turn, as before the drop |
| 00:18:44 | Alice tries (0, 2) again; server sends `INVALID_MOVE` and the board does not change |
| 00:18:55 | Bob plays (0, 0) and wins with the 0,0 / 1,1 / 2,2 diagonal; score 1-0 |

### Server (DH-Server, 192.168.20.100)

```text
DH-Server:~/CS457Project-main$ python3 -u server.py -p 8080 2>&1 | tee server.log
00:16:53 Server listening on 0.0.0.0:8080
00:16:53 [FSM] INIT -> WAITING_FOR_PLAYERS
00:17:24 Connection from 192.168.11.2:33628
00:17:24 'Bob' joined as Player_1 (X)
00:17:34 Connection from 192.168.10.2:38908
00:17:34 'Alice' joined as Player_2 (O)
00:17:34 [FSM] WAITING_FOR_PLAYERS -> GAME_START
00:17:34 First turn: Player_2
00:17:34 [FSM] GAME_START -> PLAYER_TURN
00:17:56 [FSM] PLAYER_TURN -> EVALUATE_MOVE
00:17:56 Player_2 (O) played (0, 2)
00:17:56 [FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
00:17:56 [FSM] CHECK_WIN_DRAW -> PLAYER_TURN
00:18:03 [FSM] PLAYER_TURN -> EVALUATE_MOVE
00:18:03 Player_1 (X) played (1, 1)
00:18:03 [FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
00:18:03 [FSM] CHECK_WIN_DRAW -> PLAYER_TURN
00:18:12 recv() from 192.168.10.2:38908 raised ConnectionResetError: [Errno 104] Connection reset by peer
00:18:12 Player_2 ('Alice') is TEMPORARILY_DISCONNECTED; holding the game for 60 s
00:18:12 Preserved: board=[['-', '-', 'O'], ['-', 'X', '-'], ['-', '-', '-']] next_turn=Player_2 scores={'Player_1': 0, 'Player_2': 0}
00:18:12 [FSM] PLAYER_TURN -> PAUSED
00:18:12 Closed connection from 192.168.10.2:38908
00:18:21 Connection from 192.168.10.2:58694
00:18:21 Player_2 ('Alice') reconnected; board=[['-', '-', 'O'], ['-', 'X', '-'], ['-', '-', '-']] next_turn=Player_2 scores={'Player_1': 0, 'Player_2': 0}
00:18:21 [FSM] PAUSED -> PLAYER_TURN
00:18:31 [FSM] PLAYER_TURN -> EVALUATE_MOVE
00:18:31 Player_2 (O) played (2, 1)
00:18:31 [FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
00:18:31 [FSM] CHECK_WIN_DRAW -> PLAYER_TURN
00:18:38 [FSM] PLAYER_TURN -> EVALUATE_MOVE
00:18:38 Player_1 (X) played (2, 2)
00:18:38 [FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
00:18:38 [FSM] CHECK_WIN_DRAW -> PLAYER_TURN
00:18:44 [FSM] PLAYER_TURN -> EVALUATE_MOVE
00:18:44 ERROR INVALID_MOVE -> client: Cell (0, 2) is already taken
00:18:44 [FSM] EVALUATE_MOVE -> PLAYER_TURN
00:18:51 [FSM] PLAYER_TURN -> EVALUATE_MOVE
00:18:51 Player_2 (O) played (2, 0)
00:18:51 [FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
00:18:51 [FSM] CHECK_WIN_DRAW -> PLAYER_TURN
00:18:55 [FSM] PLAYER_TURN -> EVALUATE_MOVE
00:18:55 Player_1 (X) played (0, 0)
00:18:55 [FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
00:18:55 [FSM] CHECK_WIN_DRAW -> GAME_OVER
00:18:55 Game over: WIN, winner=Player_1, scores={'Player_1': 1, 'Player_2': 0}
00:18:55 [FSM] GAME_OVER -> CLEANUP
00:18:55 [FSM] CLEANUP -> WAITING_FOR_PLAYERS
00:18:55 Closed connection from 192.168.11.2:33628
00:18:55 Closed connection from 192.168.10.2:58694
```

### Client 1 (Alice): play, then abrupt drop

```text
DH-Client1:~/CS457Project-main$ python3 client.py -i server.headington.edu -p 8080
Resolved server.headington.edu -> 192.168.20.100
Enter your name: Alice
Connected to server.headington.edu:8080

========================================
GAME START - you are Player_2 (O)
You move first.
========================================

       0   1   2
   0     |   |  
      ---+---+---
   1     |   |  
      ---+---+---
   2     |   |  

>>> Your turn (O). Enter row and column, e.g. '1 2' (q to quit):
02
Please type two numbers: row then column, e.g. '0 2'.
0 2

       0   1   2
   0     |   | O
      ---+---+---
   1     |   |  
      ---+---+---
   2     |   |  

... Waiting for Player_1 (X) to move...

       0   1   2
   0     |   | O
      ---+---+---
   1     | X |  
      ---+---+---
   2     |   |  

>>> Your turn (O). Enter row and column, e.g. '1 2' (q to quit):
^C
Connection dropped.
Disconnected from the server.
To resume, run the client again and enter the same name.
```

### Client 1 (Alice): relaunch, `STATE_RESUME`, game continues

```text
DH-Client1:~/CS457Project-main$ python3 client.py -i server.headington.edu -p 8080
Resolved server.headington.edu -> 192.168.20.100
Enter your name: Alice
Connected to server.headington.edu:8080

========================================
GAME RESUMED - you are Player_2 (O)
Score: Player_1 (X): 0  |  Player_2 (O, you): 0
========================================

       0   1   2
   0     |   | O
      ---+---+---
   1     | X |  
      ---+---+---
   2     |   |  

>>> Your turn (O). Enter row and column, e.g. '1 2' (q to quit):
2 1

       0   1   2
   0     |   | O
      ---+---+---
   1     | X |  
      ---+---+---
   2     | O |  

... Waiting for Player_1 (X) to move...

       0   1   2
   0     |   | O
      ---+---+---
   1     | X |  
      ---+---+---
   2     | O | X

>>> Your turn (O). Enter row and column, e.g. '1 2' (q to quit):
0 2
[ERROR] INVALID_MOVE: Cell (0, 2) is already taken
>>> Your turn (O). Enter row and column, e.g. '1 2' (q to quit):
2 0

       0   1   2
   0     |   | O
      ---+---+---
   1     | X |  
      ---+---+---
   2   O | O | X

... Waiting for Player_1 (X) to move...

       0   1   2
   0   X |   | O
      ---+---+---
   1     | X |  
      ---+---+---
   2   O | O | X

========================================
GAME OVER - Player_1 (X) wins. Better luck next time.
Score: Player_1 (X): 1  |  Player_2 (O, you): 0
========================================
DH-Client1:~/CS457Project-main$
```

### Client 2 (Bob): paused, resumed, wins

```text
DH-Client2:~/CS457Project-main$ python3 client.py -i server.headington.edu -p 8080
Resolved server.headington.edu -> 192.168.20.100
Enter your name: Bob  
Connected to server.headington.edu:8080
[LOBBY] Waiting for Player_2 to join...

========================================
GAME START - you are Player_1 (X)
Player_2 (O) moves first.
========================================

       0   1   2
   0     |   |  
      ---+---+---
   1     |   |  
      ---+---+---
   2     |   |  

... Waiting for Player_2 (O) to move...

       0   1   2
   0     |   | O
      ---+---+---
   1     |   |  
      ---+---+---
   2     |   |  

>>> Your turn (X). Enter row and column, e.g. '1 2' (q to quit):
1 1

       0   1   2
   0     |   | O
      ---+---+---
   1     | X |  
      ---+---+---
   2     |   |  

... Waiting for Player_2 (O) to move...
[PAUSED] Opponent disconnected. Waiting up to 60 seconds for them to return...

========================================
GAME RESUMED - you are Player_1 (X)
Score: Player_1 (X, you): 0  |  Player_2 (O): 0
========================================

       0   1   2
   0     |   | O
      ---+---+---
   1     | X |  
      ---+---+---
   2     |   |  

... Waiting for Player_2 (O) to move...

       0   1   2
   0     |   | O
      ---+---+---
   1     | X |  
      ---+---+---
   2     | O |  

>>> Your turn (X). Enter row and column, e.g. '1 2' (q to quit):
2 2

       0   1   2
   0     |   | O
      ---+---+---
   1     | X |  
      ---+---+---
   2     | O | X

... Waiting for Player_2 (O) to move...

       0   1   2
   0     |   | O
      ---+---+---
   1     | X |  
      ---+---+---
   2   O | O | X

>>> Your turn (X). Enter row and column, e.g. '1 2' (q to quit):
0 0

       0   1   2
   0   X |   | O
      ---+---+---
   1     | X |  
      ---+---+---
   2   O | O | X

========================================
GAME OVER - You win!
Score: Player_1 (X, you): 1  |  Player_2 (O): 0
========================================
DH-Client2:~/CS457Project-main$
```

### What this shows

- **No crash or room deletion:** the server caught `ConnectionResetError` (Ctrl+C sends TCP RST) and kept running.
- **State preserved:** the board `[['-','-','O'],['-','X','-'],['-','-','-']]`, `next_turn=Player_2` and scores 0-0 were held in memory and logged at both the drop and the reconnect.
- **Opponent notified:** Bob saw `[PAUSED] Opponent disconnected. Waiting up to 60 seconds...`.
- **Seamless resumption:** both clients printed `GAME RESUMED` with the identical board, the turn still belonged to Alice, and play continued to a normal finish with the score updated to 1-0.
- **Validation still works after resuming:** a move on a taken cell got `INVALID_MOVE` without changing the board.
- The match is a single game, so the score is 0-0 at the moment of the drop; it updates when the game ends.

## A.4 Design and Testing

| Concern | Handling |
|---|---|
| Client drops | Seat marked `TEMPORARILY_DISCONNECTED`, room `PAUSED`, 60 s grace period |
| Link cut silently | TCP keepalive and a 30 s `TCP_USER_TIMEOUT`; a reconnect also replaces a stale socket |
| Intentional quit | `q` sends `DISCONNECT` and forfeits |
| Old timer fires after a reconnect | Timer rechecks status and drop count under the lock |
| Small messages | `TCP_NODELAY`, so Nagle's algorithm does not delay them |

The automated tests (25, all passing on localhost) cover resume after FIN and after RST, moves while paused, grace expiry, both players dropping, takeover of a stale socket, and duplicate names. They do not cover a real cut link. The CML capture shows the keepalive settings active (probes every 10 s on idle connections, frames 34-52), but the full cut-link timeout was not tested.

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

### What went right

Overall this project went pretty smoothly, and a big reason for that was using AI (Claude) throughout. Since I wrote the protocol blueprint and FSM first, I had a clear contract to hand it, and it could turn that into working code pretty quickly. That let me spend more of my time testing and understanding how things worked instead of fighting with syntax.

- **Planning first paid off.** Having the protocol and state machine written down before any code meant the server and client always agreed on what messages looked like.
- **Simple message format.** Using one line of JSON per message made everything easy to read, both in the console logs and in Wireshark. I could literally see the MOVE and STATE_UPDATE messages in the packet capture.
- **Threads and one lock.** One thread per player with a single lock kept turns and the board in sync without any weird race conditions showing up during testing.
- **The network setup.** Having one router handle routing, DHCP and DNS for all three subnets kept the CML topology simple, with no static routes needed.
- **Reconnection worked under bad conditions.** Even with 100 ms of latency and 7% packet loss, I could Ctrl+C a client in the middle of a game, rejoin with the same name, and pick up right where I left off.
- **Testing.** The automated tests caught problems before I ever got into CML, and AI made it quick to add tests for the new reconnect cases.

### What could be improved

Using AI made most of this straightforward, but there were still a few hiccups along the way:

- **Ctrl+C counted as quitting.** The original client sent a DISCONNECT message on Ctrl+C, so an abrupt exit looked the same as choosing to quit. That had to be changed so Ctrl+C just drops the connection and the game waits.
- **CML quirks.** The clients sometimes booted before the router was ready, so they didn't get an address until I renewed DHCP. Pinging the server by name also failed at first because ping asked for an IPv6 address, even though DNS was working fine. And the CML console would drop lines if I pasted more than one command at a time.
- **Identity is just a name.** Anyone who knows a player's name could take their seat. A simple session token would fix this.
- **Future ideas.** Multiple game rooms, best-of-three matches with a running score, and encrypting the connection.

## Video

[Video walkthrough (sprint_5_video_walkthrough.mp4)](sprint_5_video_walkthrough.mp4): 10 minutes, 1080p, H.264/AAC, narrated in my own voice. Part 1 (about 5 min) covers the network and Wireshark traces; Part 2 (about 5 min) is the gameplay and disconnect/reconnect demo.
