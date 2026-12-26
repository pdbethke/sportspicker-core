# Changelog

Versions follow [semantic versioning](https://semver.org/); before 1.0, a
minor version may break the API, and each one that does says so. Releases are
tagged `vX.Y.Z` on this repository. The package is not published to PyPI;
depend on a tag's archive, for example
`sportspicker-core @ https://github.com/pdbethke/sportspicker-core/archive/refs/tags/v0.4.0.tar.gz`.

## 0.4.0

### Breaking

Survivor pools; every caller changes.

- `rounds_survived` is gone from `SurvivorStanding` and `SurvivorHistory`.
  They carry `wins` and `losses` instead; a member's score is `wins`,
  including the wins in the round that put them out.
- `survivor_result(..., *, side)` takes a required `SurvivorSide`.
- `survivor_history(rounds, *, lives)` and `survivor_pool(entrants, rounds, *,
  lives)` take a required `lives`, and each round is a sequence of verdicts
  (one per pick) rather than a single verdict. A one-pick, one-life pool
  passes `(verdict,)` and `lives=1`.

### Added

- `SurvivorSide`, `WIN` and `LOSE`: a survivor pool can pick a team to lose
  outright ("last loser") as well as to win. A tie is wrong on either side.
- Lives: a member is out in the first round where their ELIMINATED verdicts
  reach `lives`. `lives` below 1 raises `ValueError`.
- `NO_CONTEST`: the verdict of a pick on a game that will not be played. It
  costs no life and is not a win; callers used to pass `SURVIVED`, which now
  means the pick won.
- Several picks a round: a round is complete when nobody who was still in at
  its start has a PENDING verdict in it.

- `picks_asked`: how many picks a round takes when a contest asks for some of
  its games rather than all.
- `best_bet_points`: a marked pick pays more when right, and nothing when wrong.
- `dropped_rounds` and `RoundTotal`: which of a member's rounds leave a
  contest's total when it forgives the worst ones.

### Also in this version

- `brackets.py`: a bracket can re-seed between rounds. A `Pool` fills one
  round's slots from its entrants (seeded teams or earlier winners) ranked
  by its seeds once all are known; a side `Slot.from_pool(pool, place)` holds
  the place-th best seed left. `top_against_bottom(n)` gives the usual
  pairing of places. Every bracket function takes slots and pools together;
  a fixed tree has no pools and behaves as before.
- `brackets.py`: a knockout tree a member fills in whole. A `Slot` is one game
  whose sides are a seeded team or the winner of an earlier slot, so byes are
  carried. `bracket_error` says whether slots make one whole tree;
  `slot_teams` and `winner_error` say who is in a game and who can win it;
  `stale_winners` names the results a correction leaves hanging;
  `bracket_pick_errors` holds a member's picks to their own tree;
  `bracket_points` and `pick_state` say what a pick earned and how it stands;
  `doubling_points` is the usual per-round suggestion.
- `missed.py`: what a member who did not pick gets. `auto_pick_side` names the
  side an auto-pick takes (home, away, the favourite on the line, or a random
  side that never changes for the same seed) or None when there is none;
  `fill_confidence` gives auto-picks the lowest unused stakes;
  `replacement_points` is the round's lowest score less a penalty, never below
  zero.
- MMA: a decision has no round to call, because it always ends in the last
  one. A decision called right earns 2, not the 5-point jackpot, and no round
  scores when a fight goes the distance, whatever method was picked. Calling
  a finish in its round still earns 5.
- `all_in_points(result, match)`: what a fight pick earns when its member
  staked it whole: 10 if the winner, method and round are all right, 0 if
  anything is wrong. A draw or no contest still credits everyone 1.
- `survivor_history(verdicts)` reads one member's run from their own
  verdicts: out in the first round they were eliminated, with the rounds
  they survived before it. It answers "is this member still in?", which a
  pool of one cannot: `survivor_pool` decides a pool of one in the first
  round its member survives, and reads nothing after. `SurvivorHistory`
  holds the answer.

## 0.3.0 — breaking

Values the library used to choose on its callers' behalf must now be given.

- An unregistered sport raises `UnknownSportError` (a `LookupError`) from
  `sport_registry.get()` and `engine_for()`. It used to score as binary.
- `SportModule(engine=...)` is required and must be a scoring engine; a
  winner-pick sport passes `BinaryScoringEngine()`. The unused `importer`
  field is gone.
- `SportModuleRegistry.register(module, *, replace=False)`: registering a slug
  that is already registered raises `ValueError` unless `replace=True`. It
  used to log a warning and replace.
- `resolve_budgets(entries)`: every entry must carry a budget; a missing one
  raises `ValueError` naming the contest. `DEFAULT_CONTEST_BUDGET` is removed,
  and so is the `default=` parameter.
- A `min_participants` greater than zero needs `min_participants_mode`
  (`"scale"` or `"void"`). `effective_pot`, `award_round` and strategy
  validation raise `ValueError` without it; it used to mean `"scale"`.
  `min_participants_mode(params)` is exported. An absent or zero
  `min_participants` still means no minimum.
- The `rank` strategy requires `tail_value` in its params, at validation and
  when weighing. It used to mean `0`.
- `ScoringResult.tiebreaker_score` has no default; pass `None` for no
  tiebreaker.
- The boundary tests find the package from the test file rather than the
  working directory, fail if they find no source files, and refuse any read
  of the clock in the library.

## 0.2.0 — breaking

- Awards and pots are exact `Decimal`s in ten-thousandths, apportioned by
  largest remainder (ties to the lowest membership id; leftover budget units
  to the earliest rounds). `Award.points_awarded`, `effective_pot`,
  `resolve_budgets` and `DEFAULT_CONTEST_BUDGET` are `Decimal` (were `float`).
- `round_pots(budget, round_count)` is new; `pot_for` now takes the round's
  index, `pot_for(budget, round_count, round_index)`, because the leftover
  units make a round's pot depend on its position. A negative round count is
  refused.
- `to_amount(value, what)` is new: amounts are an int, str or `Decimal`; a
  float, a negative or a value finer than a ten-thousandth is refused.
- `award_round(..., *, is_baseline)` is keyword-only with no default, and it
  refuses weights for members outside the field, negative or non-finite
  weights, and repeated members. The rank strategy refuses a negative
  `tail_value`.
- Engines take `score_pick(PickInput, MatchOutcome)`: frozen dataclasses
  (`Side`, `MatchOutcome`, `PickInput`, and MMA's `FightResult`) in place of
  objects shaped like a Django model. The `get_match_winner`,
  `get_match_scores`, `get_home_team` and `get_away_team` helpers are gone;
  `MatchOutcome` answers those itself. A malformed input raises instead of
  scoring zero.
- `SportModule` gains `detail_type`, the dataclass a sport's detail is passed
  as; it must be declared together with `detail_attr`.

## 0.1.0

The first version: scoring engines for winner picks and MMA, the `rank`,
`share`, `equal` and `raw` normalization strategies, the award arithmetic
that makes a contest contribute exactly its budget, contest budgets with a
shared default, and the sport module registry. No dependencies outside the
standard library, enforced by a test.

Changes made while the version stayed at 0.1.0 include: tests for the two
faults an audit found (a single-round contest paying nothing, and a field
exactly on `min_participants` read as short of it); tests that the budget
default is worth something and that the `default` parameter is used; tests for
the registry's `all()`; and CI that runs the suite and the mutation dry run.
