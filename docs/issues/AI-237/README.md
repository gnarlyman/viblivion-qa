# AI-237 · Verify the intended listener before a targeted Charm

_Formerly H-431._

**Harness / QA Runner, build 135.** A pick can still name a nearby actor off the centre of the view. A moving listener can also walk away while a spell is being selected. A successful menu click proves neither contact nor a useful conversation.

The optional `charm` action requires a live friendly listener in aim and a known single-target Charm with no area effect. Check the selection from complete spell data, check resources, face the actor and check again after a second of simulation. Cancel if the pick changes. A single cast returns `cast_unconfirmed`. The model decides whether to initiate dialogue and verifies the response.

* Early scripted experiments at `L5_terra_131_t00730` missed off centre (`L5_charm431_test`) or lost the listener after aiming (`L5_charm431_aim`). The latter script opened a door with its subsequent unconditional activation. The shorter motion checks in `L5_charm431_motion` and `L5_charm431_still` also lost the actor. None established testimony. With the longer check `L5_charm431_moving` [cancelled at the door](door.png) before casting. No automatic activation.
* From `L5_terra_132_t00764` (`e6481fdc6851`) in the private quarters, `L5_charm431_omit` got [a refusal](refused.png) on Gather Clues. With Charm, `L5_charm431_steady` showed [contact](contact.png) and [a statement](reply.png) from the same speaker on the same topic. These scripted checks carry no campaign credit.
* From that same save Terra independently chose Charm at decision 1, Activate at 2 and Gather Clues at 3 in `L5_terra_135`. The earned `t00063` (`1c8c88fc364e`) added stage 30 to the prior entries ending at 22. Orok’s account appears in the save. This verifies one interaction, without establishing quest completion or a reusable power charge.

The action was previously unknown. `tests/test_play_care.py` covers the positive flow and invalid targets, selection and motion controls. No game defect or Retail comparison claimed.
