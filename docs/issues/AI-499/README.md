# AI-499: Who has the key

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

Shara had seen that the door in Sancre Tor needs Warden Kastav's Key. Beside his bones she decided "rather than spending more time on his
remains" to go elsewhere (`shara_after_064`, decision 1).

## Fix

The note at a locked door now says who has its key by the game data: "Warden Kastav had it and lies dead near here", or his name if he is
not near. It knows a carrier for 297 of the 394 keys that open a door.

`locks.py` (`whereabouts`), `session.py`. Tests: `tests/test_play_locks.py`.
