# AI-459: A reward from a talk stays in the pack

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`life_01_035`, decisions 194 to 199. Rosentia Gallenus gave the Ring of Eidolon's Edge in a talk. The model opened the inventory, chose a
tab, scrolled, put the ring on and closed the inventory. Nothing there was a choice: no other ring was worn.

## Cause

Rings, amulets and better armor go on by themselves after a search or a purchase. After a talk they did not.

## Fix

`ask` ends with the same step, when no enemy is near, and says what was put on. Where two amulets compete for one place, the choice stays
with the model.

`loot._Search.dress`, `talk.ask`. Test: `tests/test_play_talk.py`.
