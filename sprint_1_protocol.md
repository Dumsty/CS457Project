# Protocol Blueprint: Tic-Tac-Toe

**Student:** Dustin Headington | **Course:** CS 457

## 1. Overview

- **Transport:** TCP
- **Serialization:** JSON (UTF-8)
- **Framing:** newline-delimited (`\n`)
- The server holds the game state. Clients send moves and show what the server sends.
- The first client to connect is `Player_1` (`X`) and the second is `Player_2` (`O`). The server picks who moves first at random.
- Cells are `row` and `col`, each 0 to 2. Row 0 is the top row and col 0 is the left column.

## 2. Framing

TCP is a byte stream, so one `recv()` is not one message. Messages end with `\n`.

**Rules**

1. One message is one compact JSON object on one line, ending in `\n` (0x0A).
2. The receiver adds each `recv()` chunk to a per-connection buffer and removes every complete line. Leftover bytes stay in the buffer.
3. Send messages with `sendall()`.

**Receiver logic**

```text
buffer += chunk
while "\n" in buffer:
    line, buffer = buffer.split("\n", 1)
    handle(line)
```

**Wire examples** (`⏎` marks a `\n` byte)

Two messages in one `recv()`:

```text
{"msg_type":"CONNECT","player_id":"Alice","payload":{},"timestamp":1790985600}⏎{"msg_type":"DISCONNECT","player_id":"Alice","payload":{},"timestamp":1790985601}⏎
```

One message split across three `recv()` calls:

```text
recv 1: {"msg_type":"MOVE","player_id":"Player_1","payl
recv 2: oad":{"row":0,"col":2},"timestamp":1790985642}⏎{"msg_type":"DISCON
recv 3: NECT","player_id":"Player_1","payload":{},"timestamp":1790985650}⏎
```

After recv 1, nothing is ready. After recv 2, the MOVE is handled. After recv 3, the DISCONNECT is handled.

## 3. Message Format

| Field | Type | Description |
|---|---|---|
| `msg_type` | string | One of the ten types below |
| `player_id` | string | The player's alias in `CONNECT`, then `"Player_1"` or `"Player_2"`. `"SERVER"` for server messages. |
| `payload` | object | Type-specific fields (`{}` if none) |
| `timestamp` | integer | Unix seconds |

Board: 3 rows of 3 cells, `board[row][col]`, each `"X"`, `"O"`, or `"-"` (empty).

## 4. Message Types

There are ten types. `STATE_RESUME` and `OPPONENT_DISCONNECTED` were added in Sprint 5.

The samples below are indented to be easy to read. On the wire, each message is one line (see section 2).

| Type | Direction | Purpose |
|---|---|---|
| `CONNECT` | Client -> Server | Join the game |
| `LOBBY_WAIT` | Server -> Client | Tell the first player to wait |
| `GAME_START` | Server -> Client | Assign a role and say who moves first |
| `MOVE` | Client -> Server | Place a symbol on the board |
| `STATE_UPDATE` | Server -> both Clients | Send the board and whose turn it is |
| `ERROR` | Server -> one Client | Reject a bad message |
| `DISCONNECT` | Client -> Server | Leave on purpose (the opponent wins by forfeit) |
| `GAME_OVER` | Server -> both Clients | Send the result |
| `STATE_RESUME` | Server -> Client | Restore the game after a reconnect |
| `OPPONENT_DISCONNECTED` | Server -> Client | Say the game is paused for the other player |

### `CONNECT` (Client -> Server)

`player_id` is the player's alias. `payload` is `{}`.

```json
{
  "msg_type": "CONNECT",
  "player_id": "Alice",
  "payload": {},
  "timestamp": 1790985600
}
```

### `LOBBY_WAIT` (Server -> Client)

- `message` (string): display text.

```json
{
  "msg_type": "LOBBY_WAIT",
  "player_id": "SERVER",
  "payload": {
    "message": "Waiting for an opponent"
  },
  "timestamp": 1790985600
}
```

### `GAME_START` (Server -> Client)

Sent once to each player.

- `assigned_id` (string): `"Player_1"` or `"Player_2"`. Use it as `player_id` from now on.
- `symbol` (string): `"X"` or `"O"`.
- `first_turn` (string): `"Player_1"` or `"Player_2"`, chosen at random.

```json
{
  "msg_type": "GAME_START",
  "player_id": "SERVER",
  "payload": {
    "assigned_id": "Player_1",
    "symbol": "X",
    "first_turn": "Player_2"
  },
  "timestamp": 1790985612
}
```

### `MOVE` (Client -> Server)

- `row` (integer): 0 to 2.
- `col` (integer): 0 to 2.

```json
{
  "msg_type": "MOVE",
  "player_id": "Player_2",
  "payload": {
    "row": 1,
    "col": 1
  },
  "timestamp": 1790985620
}
```

### `STATE_UPDATE` (Server -> both Clients)

Sent when the game starts and after every move that does not end the game.

- `board` (3x3 array)
- `next_turn` (string): `"Player_1"` or `"Player_2"`

```json
{
  "msg_type": "STATE_UPDATE",
  "player_id": "SERVER",
  "payload": {
    "board": [
      ["-", "-", "-"],
      ["-", "O", "-"],
      ["-", "-", "-"]
    ],
    "next_turn": "Player_1"
  },
  "timestamp": 1790985620
}
```

### `ERROR` (Server -> one Client)

Sent only to the player who caused the error. The game state does not change.

- `code` (string): see section 5.
- `message` (string): display text.

```json
{
  "msg_type": "ERROR",
  "player_id": "SERVER",
  "payload": {
    "code": "OUT_OF_TURN",
    "message": "It is Player_2's turn"
  },
  "timestamp": 1790985615
}
```

### `DISCONNECT` (Client -> Server)

`payload` is `{}`. The server does not reply.

```json
{
  "msg_type": "DISCONNECT",
  "player_id": "Player_1",
  "payload": {},
  "timestamp": 1790985650
}
```

### `GAME_OVER` (Server -> both Clients)

- `outcome` (string): `"WIN"`, `"DRAW"`, or `"FORFEIT"`.
- `winner` (string or null): null on a draw.
- `board` (3x3 array): final board.
- `scores` (object): wins for each player. The winner has 1, and a draw is 0 to 0.

```json
{
  "msg_type": "GAME_OVER",
  "player_id": "SERVER",
  "payload": {
    "outcome": "WIN",
    "winner": "Player_2",
    "board": [
      ["X", "X", "O"],
      ["-", "O", "-"],
      ["O", "-", "-"]
    ],
    "scores": {
      "Player_1": 0,
      "Player_2": 1
    }
  },
  "timestamp": 1790985660
}
```

Forfeit (the opponent left):

```json
{
  "msg_type": "GAME_OVER",
  "player_id": "SERVER",
  "payload": {
    "outcome": "FORFEIT",
    "winner": "Player_2",
    "board": [
      ["X", "-", "-"],
      ["-", "O", "-"],
      ["-", "-", "-"]
    ],
    "scores": {
      "Player_1": 0,
      "Player_2": 1
    }
  },
  "timestamp": 1790985650
}
```

### `STATE_RESUME` (Server -> Client)

Sent to both players when a dropped player returns. If the other player is still away, only the returning player gets it, followed by `OPPONENT_DISCONNECTED`.

- `assigned_id` (string), `symbol` (string): the receiver's seat.
- `board` (3x3 array), `next_turn` (string): the preserved game.
- `scores` (object): wins for each player.

```json
{
  "msg_type": "STATE_RESUME",
  "player_id": "SERVER",
  "payload": {
    "assigned_id": "Player_1",
    "symbol": "X",
    "board": [["O", "-", "-"], ["-", "X", "-"], ["-", "-", "-"]],
    "next_turn": "Player_1",
    "scores": {"Player_1": 0, "Player_2": 0}
  },
  "timestamp": 1790985700
}
```

### `OPPONENT_DISCONNECTED` (Server -> Client)

- `grace_seconds` (number): how long the server holds the dropped player's seat.

```json
{
  "msg_type": "OPPONENT_DISCONNECTED",
  "player_id": "SERVER",
  "payload": {"grace_seconds": 60},
  "timestamp": 1790985690
}
```

## 5. Error Codes

| Code | When |
|---|---|
| `MALFORMED_MESSAGE` | Bad JSON, a missing or wrong-type field, an unknown `msg_type`, a wrong `player_id`, or a message that is not allowed right now |
| `OUT_OF_TURN` | `MOVE` when it is not your turn |
| `INVALID_MOVE` | `row` or `col` is not an integer from 0 to 2, or the cell is already taken |

## 6. Connection Termination and Reconnection

| What happens | What the server sees | Meaning |
|---|---|---|
| Client sends `DISCONNECT` (player typed `q`) | A `DISCONNECT` message | **Quit** |
| Client closes the socket (TCP FIN) | `recv()` returns `b""` | **Drop** |
| Client aborts (Ctrl+C sends TCP RST) | `ConnectionResetError` | **Drop** |
| Send to a closed peer | `BrokenPipeError` or `ConnectionResetError` | **Drop** |
| Link is cut (no FIN or RST) | `TimeoutError` after keepalive or user timeout, about 25 to 30 s | **Drop** |

**Rules**

1. `recv()` returning `b""` is EOF. Stop reading.
2. Wrap every `recv()` and `sendall()` and catch `ConnectionResetError`, `ConnectionAbortedError`, `BrokenPipeError`, and `TimeoutError`.
3. A failed send counts as a drop.
4. A **quit** mid-game gives the other player the win by `FORFEIT` at once.
5. A **drop** mid-game holds the board, turn, and scores for the grace period (default 60 s). The opponent gets `OPPONENT_DISCONNECTED`.
6. To reconnect, a client opens a new connection and sends `CONNECT` with the same alias. The server attaches the new socket to that seat and replies with `STATE_RESUME`. This also works if the old connection still looks alive; the server shuts the old one down.
7. If the grace period ends and the opponent is connected, the opponent wins by `FORFEIT`. If both are gone, the room resets once both grace periods have ended.
8. If a player leaves the lobby, remove them and keep waiting.
9. Aliases must be unique in the lobby; a duplicate gets `ERROR` (`MALFORMED_MESSAGE`). There is no password, so anyone who knows an alias can take that seat.
10. After `GAME_OVER`, the server closes both sockets.
