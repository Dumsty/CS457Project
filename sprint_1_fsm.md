# FSM Specification: Tic-Tac-Toe Server

**Student:** Dustin Headington | **Course:** CS 457

## 1. State Diagram

```mermaid
stateDiagram-v2
    [*] --> INIT
    INIT --> WAITING_FOR_PLAYERS: Server Is Listening
    WAITING_FOR_PLAYERS --> WAITING_FOR_PLAYERS: First CONNECT (Send LOBBY_WAIT)
    WAITING_FOR_PLAYERS --> GAME_START: Second CONNECT
    GAME_START --> PLAYER_TURN: Pick Random First Turn
    PLAYER_TURN --> EVALUATE_MOVE: MOVE Received
    EVALUATE_MOVE --> PLAYER_TURN: Out-of-Turn or Invalid Move (Send ERROR)
    EVALUATE_MOVE --> CHECK_WIN_DRAW: Valid Move
    CHECK_WIN_DRAW --> PLAYER_TURN: No Result (Send STATE_UPDATE)
    CHECK_WIN_DRAW --> GAME_OVER: Win or Draw
    PLAYER_TURN --> GAME_OVER: Player Quits (Forfeit)
    PLAYER_TURN --> PAUSED: Player Drops
    PAUSED --> PLAYER_TURN: Both Seats Connected (Send STATE_RESUME)
    PAUSED --> GAME_OVER: Quit, or Grace Expired with Opponent Present
    PAUSED --> CLEANUP: Both Grace Periods Expired
    GAME_OVER --> CLEANUP: Send GAME_OVER
    CLEANUP --> WAITING_FOR_PLAYERS: Reset for Next Game
```

## 2. States

| State | What the server does |
|---|---|
| `INIT` | Create the room and listen on the port. |
| `WAITING_FOR_PLAYERS` | The first `CONNECT` becomes `Player_1` (`X`) and gets `LOBBY_WAIT`. The second becomes `Player_2` (`O`). |
| `GAME_START` | Pick `first_turn` at random. Send `GAME_START` to each player, then send `STATE_UPDATE` to both. |
| `PLAYER_TURN` | Wait for a `MOVE`. |
| `EVALUATE_MOVE` | Check the move (section 3). If it fails, send `ERROR` and go back to `PLAYER_TURN`. |
| `CHECK_WIN_DRAW` | Check for a win, then a draw. If neither, flip the turn and send `STATE_UPDATE`. |
| `GAME_OVER` | Send `GAME_OVER` to each player who is still connected. |
| `CLEANUP` | Close both sockets and reset the room. |
| `PAUSED` | At least one player is `TEMPORARILY_DISCONNECTED`. Hold the board, turn, and scores. A `MOVE` gets `ERROR` (`MALFORMED_MESSAGE`, not allowed right now). |

## 3. Valid Moves

The server runs these checks in order:

1. The message is well formed (otherwise `MALFORMED_MESSAGE`).
2. It is the sender's turn (otherwise `OUT_OF_TURN`).
3. `row` and `col` are integers from 0 to 2 and the cell is empty (otherwise `INVALID_MOVE`).

A valid move is placed on the board. Then the server checks the result:

- **Win:** three of the mover's symbol in a row, column, or diagonal.
- **Draw:** nine moves have been made and there is no win.
- A win is checked first, so a ninth move that completes a line is a win.

## 4. Invalid Moves

The server sends `ERROR` to the sender only and goes back to `PLAYER_TURN`. The board and the turn do not change, and the server keeps running.

| Situation | Error |
|---|---|
| `MOVE` when it is not the sender's turn | `OUT_OF_TURN` |
| `row` or `col` missing, not an integer, or outside 0 to 2 | `INVALID_MOVE` |
| Cell already taken | `INVALID_MOVE` |
| Bad JSON, a missing field, an unknown type, a wrong `player_id`, or a message that is not allowed now | `MALFORMED_MESSAGE` |

## 5. Disconnections

A **quit** is a `DISCONNECT` message. A **drop** is `recv()` returning `b""`, a socket error, or a failed send.

| State | Quit | Drop |
|---|---|---|
| `WAITING_FOR_PLAYERS` | Remove the player | Remove the player |
| `PLAYER_TURN` | `GAME_OVER` (`FORFEIT`) | Go to `PAUSED` |
| `PAUSED` | `GAME_OVER` (`FORFEIT`) | Hold that seat too, with its own grace timer |
| `GAME_START`, `EVALUATE_MOVE`, `CHECK_WIN_DRAW` | Finish the current step first, then handle as above | Same |
| `GAME_OVER`, `CLEANUP` | Ignore | Ignore |

## 6. Player Status and Reconnection

Each seat is `CONNECTED` or `TEMPORARILY_DISCONNECTED`.

```mermaid
stateDiagram-v2
    [*] --> CONNECTED: CONNECT
    CONNECTED --> TEMPORARILY_DISCONNECTED: Drop Mid-Game (start grace timer)
    TEMPORARILY_DISCONNECTED --> CONNECTED: CONNECT with Same Alias (cancel timer)
    TEMPORARILY_DISCONNECTED --> [*]: Game Ends
```

| Event while `PAUSED` | Result |
|---|---|
| Player returns, opponent connected | `STATE_RESUME` to both, go to `PLAYER_TURN` |
| Player returns, opponent away | `STATE_RESUME` and `OPPONENT_DISCONNECTED` to the returner, stay `PAUSED` |
| Player returns, opponent's grace already expired | `STATE_RESUME`, then the returner wins by `FORFEIT` |
| Grace expires, opponent connected | Opponent wins by `FORFEIT` |
| Grace expires, opponent away with time left | Keep waiting |
| Both grace periods expired | `CLEANUP` with no messages |
