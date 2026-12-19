# AI-275: road signs named after towns looked like the town

_Formerly H-471._

**Domain:** Harness / QA Runner & Scripts / AI play survey
**Status:** Harness fix in place; live check pending.

## Finding

The user saw Haiku "poking around that signpost for ages". In Haiku v17ak
(`20261218_202744_4ef3`) at t46-t52, `survey Chorrol` returned live row `i: 1`, an `ACTI` named
"Chorrol" (ref `0006557C`, about 6700 away). That is the road sign outside the town: a sign's
activator is named after the place it points to. Haiku went back and forth between `travel`,
`go_to` and `rejoin_path` on it, getting `arrived_no_target` each time. Later `repeated_stuck`
hints named the sign (`00065579`).

## Fix

- `vision._live`: an `ACTI` whose name is a known place (`World.known_place`) becomes
  `Road sign: <place>`, with `signpost: true` and a note that it is not the place itself.
- `survey` sorts sign rows after every other result. `compact` now keeps `note`.
- Test: `test_a_road_sign_named_after_a_town_is_labelled_and_ranked_last`.

Live check: Haiku v17am `20261218_205320_2746`.

## Follow-up: signs in nearby and target too (Haiku v17aq)

The first fix relabelled survey hits only. Haiku v17aq (`20261218_214615_eac6`, t120-t141) still saw
the sign arms `Cheydinhal` (`00065580`), `Bruma` (`0006557F`) and `Chorrol` (`0006557D`) about 72
units away in `nearby` and as its `target`, and kept walking back to them.

- `PlaySession._label_road_signs` names ACTI rows called after a known place as `Road sign: X`, with
  `signpost` and a note, in `target` and `nearby` on every observation.
- `PlaySession._road_sign_target` refuses `go_to` and `activate` on a labelled sign, and `travel`
  refuses a survey hit marked `signpost`.
- Test: `test_road_signs_are_labelled_in_nearby_and_cannot_be_walked_to`. Restarted as Haiku v17ar
  `20261218_220823_e802`, from `20261218_212928_d095_t00658` (v17aq made no save).

## Follow-up: city signs are matched by name (Haiku v17ar)

The relabel still missed Haiku v17ar (`20261218_220823_e802`, t42-t59). It travelled 450 units to
the `SkinGrad` sign arm (`0006556A`, base `CitySignsSkinGrad`), went back with rejoin_path, and
did that again about eight times. `World.known_place` is false for most cities: Skingrad, Bruma,
Chorrol, Cheydinhal, Leyawiin, Imperial City and Anvil (Bravil and Kvatch are true). This is an
open bug in `World.known_place`, which other callers rely on too.

- `vision.is_road_sign` now also matches an ACTI named exactly after one of the nine cities, ignoring
  case. All `CitySigns*` activators carry the bare city name.
- Restarted as Haiku v17as `20261218_222110_f87b` and DeepSeek v15bq `20261218_222110_b2fe`.
