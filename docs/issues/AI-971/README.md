# Locked cell doors are not recognised as walls, so prisoners behind them are visited again and again

**AI Play Issue.** `batch1_neutral_152` to `_160`, House of Dementia (`00012F53`), incident 104.

- Veyra walked to the prisoners `00092A78` and `00092A82` 14 times to talk, and ended before the locked bars each time.
- A locked door counts as a wall when it stands on a path. That was judged by the door's reference point, which is its hinge: 40.4 units from the path at door `00054C8F`, and the limit is 40. The drawn middle lies on the path.
- In 36 recordings, 28 of 47 shut doors stand on a path by their middle and only 10 by their hinge. None is lost.
- Fix: the drawn middle counts. People and things behind a locked door that she cannot open are no longer offered.
