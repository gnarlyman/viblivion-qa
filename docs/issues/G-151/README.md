# G-151 — Sky motion steps at accelerated timescales

- Game candidate / Rendering / Sky
- **Open** on [#115](https://github.com/new-coke/viblivion/pull/115).
- `hunt115c.txt` · V#12150/12153/12158 vs V#12151/12154/12157

With timescale 3000 the sky and sun stepped at 60 Hz on `ea6d9bc`. Later sky interpolation needs a repeat of the accelerated-time test.

Build 270 called `appCalendar.Update` inside the simulation tick. At 240 FPS with timescale 3000, the mean difference between pictures two frames apart alternated between 0.017 and 0.27–0.30. Main `04cedf5` gave a steady 0.15. The stepping was invisible at the normal timescale.

Local script `E:\ViblivionQA\scratch\hunt115\hunt115c.txt` (`skyts`). Check sky colour separately from the celestial transforms interpolated in `b6d8b94`.
