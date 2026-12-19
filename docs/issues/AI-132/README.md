# AI-132 · A carried key on the other side of a locked door

_Formerly H-326._

**Harness / QA Runner · fixed locally** in `esm_names.py`, `skills.py` and the clean driver. Build 135. The [red private door](locked.png) discouraged `L5_terra_43` even after the Countess gave the character a key. See `L5_terra_43_t00480`, SHA-256 prefix `8c62b0b9fa29`.

The master has 646 direct keyed references and 437 additional doors with a key on the other half. Cache v7 indexes the reciprocal case only for two real doors with XTEL links to each other, no local lock record, and a positive key on the paired side. The hint checks complete live inventory, count and name, identifies the source and leaves the warning and automatic travel policy intact. A key does not establish permission. `tests/test_play_reciprocal_key.py` includes unrelated and broken links, conflicting local records and missing keys.

`L5_terra_45` resumed the same checkpoint. It surveyed, approached `0002ACBB`, chose Activate and received the [key notice](notice.png) at decision 2. It chose OK, reached [the private area](inside.png) and saved `_45_t00008`, digest prefix `5ca8c4e578f9`. Gold stayed at 91.

Separate diagnostic sweeps under `E:/ViblivionQA/scratch_probes` used private databases. In `key_red_43_480_v1` Activate alone stopped at the key message on [Retail R3](notice_r.png) and [135 V7](notice_v.png), also R2/V5. The immediate crossing assertion failed on both engines. Controls R4/V8 and R1/V6 stayed in the Great Hall. In `key_red_43_480_v2` a subsequent OK click led [R2](inside_r.png)/[V6](inside_v.png) and R3/V5 into the destination for at least 235 paired frames. [Omissions](control.png) R1/V8 and R4/V7 stayed in the source for at least 367 paired frames. All eight Viblivion captures ran headless with HDR on, Bloom off and multisampling 0. These assisted checks give no campaign credit. Both engines require acknowledging the notice.
