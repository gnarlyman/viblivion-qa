# H-259 · Per-frame worker wait times out repeatedly

**Harness / QA Shim. Open on builds 135 and 323.**

`L5_terra_02` started from `L5_terra_01_t00992` with the dedicated play proxy. The character followed Pinarus through the west gate of Anvil and fought the four mountain lions. Starting at frame 11122 the [worker drain](../../../tools/vib_shim/vib_sdl2_shim.cpp) in `shim.log` hit its 200 ms limit for at least 667 consecutive frames. The first timeout showed three live workers in single-handle waits and the busy trace identified worker 2. In `turns.jsonl` the 60-frame healing step at turn 390 took 12.528 wall seconds. Turn 395 took 12.551 seconds. The world continued to advance.

These are waits inside game execution. The model was not making a decision during either step. The log does not distinguish a stale wake indication from other reasons for the busy classification. Check the worker's wait generation, wake indication and handle state before changing the [drain policy](../H-170/README.md). Preserve the full wait for genuinely runnable workers. Keep this run separate from performance comparisons.

The burst ended on its own at frame 12058, after 937 consecutive timeouts. The timeouts alone accounted for at least 187.4 seconds. Turn 410 subsequently ran 120 frames in 0.278 seconds in the same process. A check of 38 recent play logs across training, guild work and Kvatch found this burst in `L5_terra_02` only. Frequency and cause remain unknown.

## Recurrence in Kvatch

Group 15, `sig_c55`, build 323 (`review115-971ad24775`), shim `play_duel2` SHA-256 prefix `756afb4bf8f4`. In `shim.log`, frames 81890–89523 inclusive hit the 200 ms drain limit on **7,634 consecutive frames**. Summing the logged waits gives 1,526.817 seconds. The other two group members had no such timeouts.

Every timeout reported `w0:1/1/1 w1:1/1/1 w2:1/1/1` (alive, in wait, handle count). All 40 captured busy stacks identified worker 2, thread 15672, with the same stack. The build's PDB resolves the game return address to `VoiceDecoder::Run+0x351`. The worker waits on `hWake` in `AudioManager.cpp` at revision `971ad24775`. The log does not record wake flags, wait generations or event state, so the reason for the busy classification remains open.

```text
ntdll.dll+0x160E44 KERNELBASE.dll+0x1BE9F SDL2.dll+0x5570 Oblivion64.exe+0x3DFCA1 SDL2.dll+0x58EE KERNEL32.DLL+0x2CD87 ntdll.dll+0xACAEC
```

In `turns.jsonl`, [turn 7404](c55_t7284.png) took 12.299 seconds for 60 requested frames of magicka recovery. By [turn 7670](c55_t7546.png) a five-world-frame swing step took 0.100 seconds and the player had 173 HP. The player died later at turn 8362. The slowdown affects wall-time comparisons. This run does not establish that the delay caused the death.
