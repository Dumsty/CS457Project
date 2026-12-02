# Tic-Tac-Toe over TCP

CS 457 Computer Networks project, Dustin Headington.

A two-player, turn-based Tic-Tac-Toe game with an authoritative server and console clients. A player who loses their connection can rejoin without losing the game.

## Rules

- The server picks at random who starts.
- Three of your symbol in a row, column, or diagonal wins.
- A full board with no line is a draw.
- Each match is one game.

## Requirements

- Python 3 standard library only. No packages to install.
- Linux is the target platform (the CML nodes run Alpine). Dead-link detection options that other platforms lack are skipped.

## Running

```bash
python3 server.py -p 8080
python3 client.py -i server.headington.edu -p 8080    # in the CML lab
python3 client.py -i localhost -p 8080                # local testing
```

| Program | Flag | Meaning |
|---|---|---|
| `server.py` | `-p`, `--port` | Listening port, 1024-65535 (required) |
| `server.py` | `--grace` | Seconds to hold a dropped player's seat (default 60) |
| `client.py` | `-i`, `--hostname` | Server hostname or IP (required) |
| `client.py` | `-p`, `--port` | Server port (required) |
| both | `-h`, `--help` | Help |

## Playing

- Enter your name when asked. The two players need different names.
- On your turn, type row and column, e.g. `1 2`. Row 0 is the top and column 0 is the left.
- Type `q` to quit. Your opponent wins by forfeit.

## Disconnecting and reconnecting

Ctrl+C, Ctrl+D, a closed terminal, or a lost link **does not** forfeit. The server holds the board, turn, and scores for the grace period. To return, run the client again and enter the **same name**. If you do not return in time, your opponent wins.

There is no password: anyone who enters a seated player's name takes that seat.

## Repository layout

| Path | Purpose |
|---|---|
| `server.py` | Game server |
| `client.py` | Console client |
| `protocol.py` | Message types, framing, parsing, move checks |
| `netutil.py` | Socket options for dead-link detection |
| `tests/` | Protocol unit tests and end-to-end socket tests |
| `sprint_0_sow.md` | Statement of work |
| `sprint_1_protocol.md`, `sprint_1_fsm.md` | Protocol blueprint and state machines |
| `sprint_2_concurrency.md` | Concurrency design |
| `sprint_4_network_report.md`, `sprint_4_topology.yaml` | CML topology and verification |
| `sprint_4_dns_lookup.pcap`, `images/` | DNS capture and screenshots |
| `sprint_5_report.md` | Impairment, reconnection, and retrospective report |
| `docs/ai_prompts.md` | AI prompting strategy |

## Testing

```bash
python3 -m unittest discover tests
```
