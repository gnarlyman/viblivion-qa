**AI Play Issue (harness).** When enemies block the map at the start of a long journey, she walks the whole way.

- **Seen:** `vanilla_new_knight_057` step 726, from Malada to the Imperial City: 182,000 units on foot in about 9 minutes. The three who had waylaid her blocked the map.
- **Cause:** `preparation.ride` looked at the map at most four times for one request, 4,000 units apart. All four were over in the first 60 seconds, near the three. After that nobody looked again, though later stretches were free of enemies (at 442 s, for one).
- **How often:** 122 walks of more than 30,000 units and 90 s in four days (617 sessions), 7 hours together; 70 of them past enemies, 4.7 hours. Not all of these had the map refused four times: that was not counted.
- **Fix:** no limit on the number of looks. Each refusal doubles the way to the next one (4,000, 8,000, 16,000 and so on), so even a very long way costs only a few looks. As before she looks only while no enemy is about.
