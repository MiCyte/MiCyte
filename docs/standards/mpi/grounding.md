# Grounding — how a thing is said in rudiments

> **A draft.** A method and worked cases. It binds nothing. The base table follows it where
> the table has rows ([`msl.md`](msl.md) §7); the other cases are rows in
> [`../mss/vectors/kinds.json`](../mss/vectors/kinds.json), under *things grounded by
> reasoning*, each read back by the reference
> ([`../mss/kind.md`](../mss/kind.md)).

A datum is what it refers to and a magnitude beside each reference. To ground a thing is to
choose those references so that what the thing *is* can be read by walking down from it,
with no name consulted. This page says how the choice is made.

## 1. What there is to count in

Layer 0 holds the rudiments. Eight are the four dimensions, each twice:

| | as a **position**: which place in an order | as a **unit**: how much |
|---|---|---|
| time | a moment | a length of time |
| space | a place | a length |
| nominal | a place in a list of names: a character in a table, a node in a tree | a count of names: a bit, a byte |
| mass | a place in an order of masses | an amount of mass |

The rest are **carriers**: a thing that has a quantity the four dimensions do not name.

| `0-0-k` | Carrier | Stands for |
|---|---|---|
| 9 | gold | worth (the base labels it `fiat-currency-unit`) |
| 10 | photon | light |
| 11 | json | a file as it stands |
| 12 | octet | nothing rides it in the base |
| 13 | hydrogen | matter that vibrates |

## 2. What a magnitude says

| Where | The magnitude is |
|---|---|
| on a unit | how many of the thing below make one of this. 256 names make a byte; 1,000,000,000 nanograms make a gram |
| on a position | how many places there are, or the structure that lays them out: a tree, a line of seconds from an epoch |
| `1` | one of it |
| `0` | left open. A datum left open is a **field**, and a value fills it |

Two more forms, both already in the rows the package writes:

- **Extents nest.** A colour on a screen is three extents of 256 on the photon, one inside
  the next: a point in a cube. Its width in bits is the sum of the extents' logs, 8 + 8 + 8.
- **A pair says *with*.** A row of two pairs is so much of one thing with so much of
  another. That is how a rate is said (a metre with a second) and how a substance is (a
  mass, of gold). The row has no sign for *per* and needs none. The counted thing is
  written first and the thing it is of, or in, second at one; the order is part of the
  kind. What the second thing **is** says which was meant: a dimension's unit makes it a
  rate (so much *in* a second), a carrier makes it a substance (so much *of* gold). Both
  are read from the second thing's place in layer 0, as §1 lays it out, and from no name.
- **A carrier has no increment of its own.** Nothing says what one of gold is. So the
  count sits on a dimension's unit with the carrier at one (4600 increments of mass, of
  gold: the package's cent, [`fiat_datum.py`](../../../micyte/core/datum_ops/fiat_datum.py)),
  or on the carrier's events against a unit at one (vibrations of hydrogen, in a second).

## 3. The questions

1. **A place or an amount?** A moment is a place in time and a duration is an amount of it.
   An id is a place among names and a count is an amount.
2. **Which dimension, or which carrier?** If the quantity exists only as a property of
   something that has it, ground it on that thing. Light has colour. Matter has heat.
3. **What is the smallest step counted?** A value is a whole count, so the unit is chosen
   small enough that the values to be stored are whole: hundredths of a kelvin. The unit's
   magnitude is that step in the rudiment's own increments.
4. **Does it need a second thing to be said?** Then a row of two pairs.
5. **Leave the last magnitude open**, and read it back. The field must differ in kind from
   every field it is not, and agree with every field it is.

## 4. Worked cases

Each line is the kind as the reference writes it. `_` is the magnitude a value fills.

| Thing | Kind | Why |
|---|---|---|
| a moment | `(((time-position * …) * 0) * _)` | a place on the UTC line, counted in seconds from an epoch |
| a duration | `(((time-unit * …) * 0) * _)` | an amount of time, in seconds |
| a length | `(((space-unit * …) * 0) * _)` | an amount of space, in metres |
| a mass | `(((mass-unit * 1) * 1000000000) * _)` | grams, each a thousand million nanograms |
| a speed | `(((space-unit * …) * 1, (time-unit * …) * 1) * _)` | a metre with a second |
| a colour, in the world | `((photon * 1000000000000, (time-unit * …) * 1) * _)` | how fast its light vibrates: terahertz |
| a temperature | `((hydrogen * 208366191, (time-unit * …) * 1) * _)` | how fast matter vibrates: hundredths of a kelvin |
| a title | `(((nominal-unit * 256) * 64) * _)` | up to 64 bytes |
| an id in a tree | `(({(nominal-position * _)}) * _)` | a place in a structure of names |

A moment and a duration are counted in the same seconds and are two kinds: one is a place,
the other an amount. A colour and a temperature are one form on two carriers.

## 5. Temperature

Heat is matter in motion. The hydrogen atom, the simplest there is, stands for matter that
vibrates, as the photon stands for light.

At a temperature *T* the vibration whose one quantum carries the thermal energy has the
frequency *kT/h*. Both constants are exact since 2019 (*k* = 1.380649 × 10⁻²³ J/K,
*h* = 6.62607015 × 10⁻³⁴ J s), so one kelvin is 20,836,619,123.3 vibrations a second, and a
hundredth of a kelvin is 208,366,191 to the nearest whole one (out by 1.1 parts in 10⁹).
The base's row is that count of hydrogen with one second. A stored temperature is a count
of those steps: 29,315 is 293.15 K.

Three other ways were weighed:

| Way | Why not |
|---|---|
| the mean speed of a hydrogen atom | it goes as the square root of the temperature, so equal steps of the count would not be equal steps of heat |
| the hydrogen line at 1,420,405,751.768 a second | one quantum of it is 0.068 K, so a hundredth of a kelvin is not a whole number of them |
| a unit named `kelvin` on a rudiment of its own | it would say what the unit is called and nothing of what it is |

Degrees Celsius are the same kind counted from another zero (27,315 steps on). Which is
drawn is not in the chain.

## 6. What the chain does not say

**How a value is shown.** A title's chain says bytes. That the bytes are read as characters
of one table, ASCII and its extension, is a choice made where the abstraction was made.
Another party may ground its text on a unit of phonemes and still have it drawn in the
same letters. What is drawn belongs to a lens.

In the package today a lens is found by a field's name. Finding it by the kind is not built
([`../mss/kind.md`](../mss/kind.md) is the reading it would use).

## 7. Open in this draft

- The second and the metre are given in Planck times and Planck lengths, with the digits
  the anchors in use already carry. The magnitude of `utc-second` is carried as found and
  its derivation is not recorded.
- Nothing in a row tells *with* from *times*. A row of two pairs is read as *with* (§2);
  a product of two quantities, an area or a force, has no row yet.
- What a value group means. The package's own chains put a row of N pairs in group N. The
  farm's anchors keep a one-pair unit at `1-2-1`, and the base follows them for the second.
  The wire carries a row's pair count apart from its group
  ([`../mss/v3-document-wire.md`](../mss/v3-document-wire.md)).
- Which currency a cent is. The package's cent is a declared mass of gold and says nothing
  of a country.
- Nothing rides `octet`. Gold is labelled for what rides it.
- The base has no unit of length or of mass. They are cases here and rows nowhere.
