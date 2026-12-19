# AI-169 · Keep a place lookup from suggesting an unrelated quest

_Formerly H-363._

**Harness / QA Runner · fixed locally.** `L5_terra_84` at decision 2 requested Crumbling Mine and received page 9 of `field_training.txt`, Journeyman advancement. That passage mentions Desolate Mine. The recent request could then repeat for six turns, including on the viewer.

Known place names now require a whole phrase with word boundaries. Accept a named place mentioned inside an instruction. Do not silently append an unrelated next page to a location result. Keep the original ranking for general topic queries and explicit page reads. A location known to the atlas says nothing about current travel permission.

Checked against the cached build 135 atlas and recorded requests and automatic hints in `L5_terra_67`, `78`, `82`, `83`, `84` and `20261216_080944_3917`. Fourteen Crumbling Mine and six Derelict Mine matches for Journeyman fell away in the sample. Desolate Mine and Fallen Rock Cave still found passages naming them. This conservative rule can miss a paragraph that names a city and a building separately. The pilot can still search for the quest or another topic. The synthetic control in `test_play_walkthrough.py` previously returned a different place on the strength of two scattered words.
