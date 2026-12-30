# A shop that sells the thing under a slightly different name says "not on their shelves"

**AI Play / trade.** Seen in `batch1_knight_137` (build 407), raw incident #84.

Urzara asked Nilphas Omellian for the "Battlehorn Castle Barracks" and the "Battlehorn Castle Training Room". Both
are for sale there as "Battlehorn Barracks" and "Battlehorn Training Room". The answer was "not on their shelves",
the shop was marked as sold out of them, and the next try went to another merchant.

`buy` looks through the whole stock anyway. It now tells the goods that go by nearly that name.
