# AI-197 · Verify the price and item in a single barter exchange

_Formerly H-391._

**Harness / QA Runner.** The earlier inventory check could not follow payments across dialogue, the merchant window, a confirmation and farewell. The new `barter` case requires an observed living, nonhostile merchant, complete carried counts, matched physical clicks and one direct, unambiguous quote. Both inventory changes must agree with the price, direction and adjacent earned saves. A quantity selector, extra trades, unverified movement, a missed button, an unverified return or a mixed inventory delta stops discovery.

In `L5_terra_112`, build 135, Terra visited The Fair Deal. The [28 gold offer](offer.png) and [payment](paid.png) match `t00236` (`d4fec43b4362`) and `t00260` (`0d2361a1fc4e`). `0003801B` decreased by one and `0000000F` increased from 99 to 127. The replay checks delivered events, sustained menu and game modes and the full saved delta. It does not infer button text from replay modes.

### Development control

In private `scratch_probes/barter_120327`, [Retail #1](retail.png) and [Viblivion #5](vib.png) both showed the offer. Both use pairs (R1/V5, R4/V8) saved exactly the exchange. Neither omission pair (R2/V7, R3/V6) changed inventory. V5/V8 initially failed the delivery gate because the runner used Activate at relative frame 153 instead of the initial Ready at 63. Map the first input, still require Activate, and verify every event. Re-evaluating the eight recordings with the correct anchor passed. The ad hoc Windows stdin launcher could not start comparison workers. All eight DB rows closed and the private batch failed. This development control earns no promotion.

### Verified scenario

After the pilot closed, `play investigate --build-id 135 --compare-build-id 151 --kind barter L5_terra_112 --promote` selected the interaction automatically. Investigation `f3eea866a0f54521b6e7edf89eb078c6` registered [s_probe_barter_0000a123_0002ff54_e1fc5b6aaa](../../../scenarios/scripts/s_probe_barter_0000a123_0002ff54_e1fc5b6aaa.txt) with the digest-checked [starting save](../../../scenarios/fixtures/d4fec43b43623c759dc5889e6430a08e66bac46e0a7f010d4e558b42e88b960b.ess).

| Engine | Sales | Omissions |
| --- | --- | --- |
| [Retail](r2.png) | 2, 3 | 4, 1 |
| [135, 5a9f1a04](v6.png) | 6, 7 | 8, 5 |
| [151, 30628bd6](v12.png) | 12, 10 | 11, 9 |

Both sweeps passed. The second reused the same four Retail captures. All twelve saves were reopened and their hashes, full inventory and manifests reconciled. Each sale delivered eight clicks and left 127 gold and no ring. Every control kept one ring and 99 gold. Deliberately changing the saved gold evidence by one failed all twelve checks. An independent read also found Mercantile usage changed from 2.0 to 2.4 only on sales. This fractional increase is corroboration outside the inventory gate. All Viblivion games ran headless. All captures reported HDR on, Bloom off and multisampling 0. Image differences did not change the transaction. Neither batch left a running row.
