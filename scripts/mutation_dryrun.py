"""
A hand-run mutation dry-run over sportspicker_core.

    python scripts/mutation_dryrun.py

Plants goal-violating changes by hand, runs the core suite against each, and
reports killed versus survived. Survivors are the useful output: branches the
tests assert too loosely.

Why it exists: it is cheap insurance before spending an LLM audit. A real
`corral certify --local` run costs tokens and reports a kill-rate; this
answers "would we pass?" for free, and the first run found a genuine gap: the
sport-module fallback had no test here at all, so nothing in this suite would
have noticed it breaking.

Two of the mutants below were not written by hand at all. An adversarial
generator planted them during a real audit and this suite let both through —
a single-round contest paying nothing, and a field landing exactly on
min_participants being treated as short of it. They are here now because the
point of this file is to hold what we have learned the tests must defend, and
what we learn that way is exactly what nobody thought to plant.

What it is NOT: an independent audit. The mutants below are ones I thought of
while writing the tests, so a perfect score here says the tests cover the
failures I imagined. An adversarial generator will plant things I did not
imagine, and that is the point of running the real thing.

Every mutant is reverted before the next, and the tree is restored on the way
out even if the suite raises.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# (file, goal violated, original snippet, mutated snippet)
MUTANTS = [
    (
        "sportspicker_core/awards.py",
        "pot exactness: an all-zero field silently forfeits its pot",
        "            weights = {member: Fraction(1) for member in weights}\n        paid = _apportion(units, weights)",
        "            units = 0\n            weights = {member: Fraction(1) for member in weights}\n        paid = _apportion(units, weights)",
    ),
    (
        "sportspicker_core/awards.py",
        "pot exactness: shares no longer normalise, so the pot is not respected",
        "    quotas = {key: units * weight / total for key, weight in weights.items()}",
        "    quotas = {key: units * weight for key, weight in weights.items()}",
    ),
    (
        "sportspicker_core/awards.py",
        "the baseline stops bypassing budgets, so it measures nothing",
        "    if is_baseline:\n        paid = {",
        "    if False:\n        paid = {",
    ),
    (
        "sportspicker_core/awards.py",
        "competition ranking becomes sequential, so ties are ordered arbitrarily",
        "        if score.raw_points != previous:\n            rank = index + 1\n            previous = score.raw_points",
        "        rank = index + 1\n        previous = score.raw_points",
    ),
    (
        "sportspicker_core/awards.py",
        "ranking inverted: the worst score places first",
        "    ordered = sorted(scores, key=lambda s: s.raw_points, reverse=True)",
        "    ordered = sorted(scores, key=lambda s: s.raw_points)",
    ),
    (
        "sportspicker_core/awards.py",
        "min_participants counts pickers rather than scorers",
        "    scoring = sum(1 for s in scores if s.raw_points > 0)",
        "    scoring = len(scores)",
    ),
    (
        "sportspicker_core/awards.py",
        "min_participants void and scale swapped",
        '    if mode == "void":\n        return _from_units(0)',
        '    if mode != "void":\n        return _from_units(0)',
    ),
    (
        "sportspicker_core/awards.py",
        # This used to remove the zero-rounds guard. Apportioning over no
        # rounds already yields nothing, so that mutant became equivalent; the
        # boundary that can still go wrong is a negative count passing quietly.
        "a negative round count pays nothing instead of being refused",
        "    if round_count < 0:\n        raise ValueError",
        "    if False:\n        raise ValueError",
    ),
    (
        "sportspicker_core/awards.py",
        "pot exactness: a single-round contest pays nothing at all",
        "    if round_count == 0:\n        return ()",
        "    if round_count <= 1:\n        return ()",
    ),
    (
        "sportspicker_core/awards.py",
        "a field exactly on min_participants is treated as short of it",
        "    if scoring >= minimum:",
        "    if scoring > minimum:",
    ),
    (
        "sportspicker_core/awards.py",
        "pot exactness: the leftover ten-thousandths are dropped, so a round pays short",
        "    for key in by_remainder[:leftover]:",
        "    for key in by_remainder[:0]:",
    ),
    (
        "sportspicker_core/awards.py",
        "leftover units go to the lowest id rather than the largest remainder",
        "    by_remainder = sorted(quotas, key=lambda key: (-(quotas[key] - shares[key]), key))",
        "    by_remainder = sorted(quotas)",
    ),
    (
        "sportspicker_core/awards.py",
        "a weight for someone outside the field is accepted, so the pot pays short",
        "    if strangers:",
        "    if False:",
    ),
    (
        "sportspicker_core/awards.py",
        "a negative weight is accepted and takes from everyone else's share",
        "    if value < 0:",
        "    if False:",
    ),
    (
        "sportspicker_core/awards.py",
        "a float amount is converted instead of refused",
        "    if isinstance(value, bool) or not isinstance(value, (int, str, Decimal)):",
        "    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):",
    ),
    (
        "sportspicker_core/strategies/builtin.py",
        "a negative tail_value is accepted, handing members beyond the table negative weight",
        "            or not math.isfinite(tail) or tail < 0):",
        "            or not math.isfinite(tail)):",
    ),
    (
        "sportspicker_core/strategies/builtin.py",
        "tied members no longer share the combined value of their positions",
        "            for score in tied:\n                weights[score.membership_id] = pot / len(tied)",
        "            for score in tied:\n                weights[score.membership_id] = pot",
    ),
    (
        "sportspicker_core/strategies/builtin.py",
        "places beyond the points table score full marks instead of the tail",
        "            return float(table[position]) if position < len(table) else tail",
        "            return float(table[position]) if position < len(table) else float(table[0])",
    ),
    (
        "sportspicker_core/strategies/builtin.py",
        "equal weighting credits members who did not score",
        '        return {s.membership_id: (1.0 if s.raw_points > 0 else 0.0) for s in scores}',
        '        return {s.membership_id: 1.0 for s in scores}',
    ),
    (
        "sportspicker_core/engines/binary.py",
        "a drawn match no longer credits everyone",
        "        if is_tie:",
        "        if False:",
    ),
    (
        "sportspicker_core/engines/binary.py",
        "the tiebreaker becomes signed, so overshooting beats undershooting",
        "            tiebreaker_score = (\n                abs(pick.predicted_home_score - home_score)\n                + abs(pick.predicted_away_score - away_score)\n            )",
        "            tiebreaker_score = (\n                (pick.predicted_home_score - home_score)\n                + (pick.predicted_away_score - away_score)\n            )",
    ),
    (
        "sportspicker_core/engines/base.py",
        "a pick naming a team outside the match is scored instead of refused",
        "        if team_id is not None and team_id not in match.team_ids:",
        "        if False:",
    ),
    (
        "sportspicker_core/engines/base.py",
        "an object merely shaped like a pick is accepted in place of a PickInput",
        "        if not isinstance(pick, PickInput):",
        "        if False:",
    ),
    (
        "sportspicker_core/engines/mma.py",
        "a fight with no result scores zero for everyone instead of raising",
        "        if not isinstance(result, FightResult):\n            raise ValueError(",
        "        if not isinstance(result, FightResult):\n            return ScoringResult(is_correct=False, points_earned=0)\n            raise ValueError(",
    ),
    (
        "sportspicker_core/engines/mma.py",
        "a jackpot pays the same as a single bonus",
        "        if correct_method and correct_round:\n            points = _JACKPOT",
        "        if correct_method and correct_round:\n            points = 2",
    ),
    (
        "sportspicker_core/engines/mma.py",
        "a fight that goes the distance pays for calling its last round",
        '            "decision" not in (predicted_method, method)',
        '            "decision" != predicted_method',
    ),
    (
        "sportspicker_core/engines/mma.py",
        "a decision pick's round is scored",
        '            "decision" not in (predicted_method, method)',
        '            "decision" != method',
    ),
    (
        "sportspicker_core/engines/mma.py",
        "a missed all in keeps what the pick would have earned",
        "points_earned=2 * _JACKPOT if won else 0)",
        "points_earned=2 * _JACKPOT if won else result.points_earned)",
    ),
    (
        "sportspicker_core/engines/mma.py",
        "TKO stops being treated as KO, so correct method picks score less",
        '        if method in ("ko", "tko", "ko/tko"):\n            return "ko"',
        '        if method in ("ko", "ko/tko"):\n            return "ko"',
    ),
    (
        "sportspicker_core/budgets.py",
        "a contest with no budget is quietly worth nothing instead of refused",
        "        if entry.budget is None:\n            raise ValueError(",
        "        if entry.budget is None:\n            resolved[entry.contest_id] = Decimal(0)\n            continue\n            raise ValueError(",
    ),
    (
        "sportspicker_core/budgets.py",
        "a contest with no budget quietly takes a constant instead of being refused",
        "        if entry.budget is None:\n            raise ValueError(",
        "        if entry.budget is None:\n            resolved[entry.contest_id] = Decimal(1000)\n            continue\n            raise ValueError(",
    ),
    (
        "sportspicker_core/budgets.py",
        "two entries for one contest are summed rather than corrected",
        "        resolved[entry.contest_id] = to_amount(",
        "        resolved[entry.contest_id] = resolved.get(entry.contest_id, 0) + to_amount(",
    ),
    (
        "sportspicker_core/registry.py",
        "all() reports no registered sports at all",
        "        return list(self._modules.values())",
        "        return []",
    ),
    (
        "sportspicker_core/registry.py",
        "all() hands out the live collection instead of a copy",
        "        return list(self._modules.values())",
        "        return self._modules.values()",
    ),
    (
        "sportspicker_core/registry.py",
        "unregistering one sport clears every other registration",
        "        return self._modules.pop(slug, None)",
        "        removed = self._modules.pop(slug, None)\n        self._modules.clear()\n        return removed",
    ),
    (
        "sportspicker_core/registry.py",
        "an unregistered sport scores as binary instead of being refused",
        "        try:\n            return self._modules[slug]\n        except KeyError:",
        "        try:\n            return self._modules[slug]\n        except KeyError:\n            from .engines import BinaryScoringEngine\n            return SportModule(slug=slug, display_name=slug, engine=BinaryScoringEngine())",
    ),
    (
        "sportspicker_core/registry.py",
        "registering a slug twice quietly replaces the first module",
        "        if module.slug in self._modules and not replace:",
        "        if False:",
    ),
    (
        "sportspicker_core/awards.py",
        "a minimum without a mode quietly scales the pot",
        '    mode = params.get("min_participants_mode")\n',
        '    mode = params.get("min_participants_mode", "scale")\n',
    ),
    (
        "sportspicker_core/strategies/builtin.py",
        "a rank config without tail_value is scored as if it said zero",
        '    if "tail_value" not in params:',
        "    if False:",
    ),
    (
        "sportspicker_core/formats.py",
        "confidence: a wrong pick is paid its stake",
        "        result, points_earned=confidence if result.is_correct else 0\n",
        "        result, points_earned=confidence\n",
    ),
    (
        "sportspicker_core/formats.py",
        "confidence: a weighted engine's points are multiplied quietly",
        "    if result.points_earned not in (0, 1):",
        "    if result.points_earned not in range(-10, 10):",
    ),
    (
        "sportspicker_core/formats.py",
        "confidence: one value staked on two games",
        "    if repeated:\n",
        "    if False:\n",
    ),
    (
        "sportspicker_core/formats.py",
        "confidence: a stake above the round's game count is accepted",
        "v < 1 or v > game_count}",
        "v < 1 or v > game_count + 1}",
    ),
    (
        "sportspicker_core/formats.py",
        "confidence: a stake of zero is accepted",
        "v < 1 or v > game_count}",
        "v < 0 or v > game_count}",
    ),
    (
        "sportspicker_core/formats.py",
        "confidence: a non-positive stake is scored",
        "    if confidence < 1:\n",
        "    if confidence < 0:\n",
    ),
    (
        "sportspicker_core/spreads.py",
        "spread: a push is wrong for everyone instead of right",
        "    if margin == 0:\n        is_correct = True\n",
        "    if margin == 0:\n        is_correct = False\n",
    ),
    (
        "sportspicker_core/spreads.py",
        "spread: the line handicaps the away side, so favourites flip",
        "    margin = outcome.home.score + home_spread - outcome.away.score",
        "    margin = outcome.home.score - home_spread - outcome.away.score",
    ),
    (
        "sportspicker_core/spreads.py",
        "spread: the engine's winner verdict stands, so the line is ignored",
        "    return dataclasses.replace(result, is_correct=is_correct, points_earned=int(is_correct))",
        "    return result",
    ),
    (
        "sportspicker_core/spreads.py",
        "spread: a weighted engine's result is handicapped quietly",
        '    _check_unit_result(result, "picks against the spread")\n',
        "",
    ),
    (
        "sportspicker_core/spreads.py",
        "spread: a fight is handicapped as if it had a points margin",
        "    if outcome.detail is not None:\n",
        "    if False:\n",
    ),
    (
        "sportspicker_core/spreads.py",
        "spread: a quarter-point line is accepted",
        "    if home_spread % _HALF != 0:\n",
        "    if False:\n",
    ),
    (
        "sportspicker_core/spreads.py",
        "spread: a float line is accepted",
        "isinstance(home_spread, bool) or not isinstance(home_spread, Decimal)",
        "isinstance(home_spread, bool)",
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: a tie survives, as the winner engine would have it',
        '    if picked_team_id is None or winner is None:\n        right = False',
        '    if picked_team_id is None or winner is None:\n        right = result.is_correct',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: a tie survives in a loser pool',
        '    if picked_team_id is None or winner is None:\n        right = False',
        '    if picked_team_id is None:\n        right = False',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: a loser pick is read as a winner pick',
        '    elif side is WIN:',
        '    elif True:',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: a pick with no team named is right on the loser side',
        '    if picked_team_id is None or winner is None:\n        right = False',
        '    if winner is None:\n        right = False',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: a loss is not counted toward lives',
        '    losses += sum(v is ELIMINATED for v in slots)',
        '    losses += 0',
    ),
    (
        'sportspicker_core/survivor.py',
        "survivor: the round that puts a member out drops that round's wins",
        '    return wins, losses, losses >= lives',
        '    return (wins - sum(v is SURVIVED for v in slots) if losses >= lives else wins), losses, losses >= lives',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: a pending second slot completes the round',
        '            if PENDING in slots:',
        '            if slots[0] is PENDING:',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: lives are off by one (a member is out only past their last life)',
        '    return wins, losses, losses >= lives',
        '    return wins, losses, losses > lives',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: zero lives is accepted',
        'or lives < 1:',
        'or lives < 0:',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: a round with no verdicts is read as nothing happening',
        '    if not slots:\n        raise ValueError(',
        '    if False:\n        raise ValueError(',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: a no contest counts as a win',
        '    wins += sum(v is SURVIVED for v in slots)',
        '    wins += sum(v in (SURVIVED, NO_CONTEST) for v in slots)',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: a no contest costs a life',
        '    losses += sum(v is ELIMINATED for v in slots)',
        '    losses += sum(v in (ELIMINATED, NO_CONTEST) for v in slots)',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: a no contest holds the round open',
        '            if PENDING in slots:',
        '            if PENDING in slots or NO_CONTEST in slots:',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: a pending slot of a member who went out this round is ignored',
        '            if PENDING in slots:\n                pending = True',
        '            if PENDING in slots and not out:\n                pending = True',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: an eliminated member keeps counting rounds',
        '            if member in out_in:\n                continue\n',
        '            if False:\n                continue\n',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: a pending pick counts as decided',
        '                pending = True\n',
        '                pending = False\n',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: the pool is decided while a pick is still pending',
        '        if complete_so_far and len(entered) - len(out_in) <= 1:',
        '        if len(entered) - len(out_in) <= 1:',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: a pool of one is won before a round is played',
        '    if decided_in is None and complete_so_far and rounds:',
        '    if decided_in is None and complete_so_far:',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: rounds after the decision keep counting',
        '        if decided_in is not None:\n            continue\n',
        '        if False:\n            continue\n',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: a team is used twice',
        '    if team_id in set(used_team_ids):',
        '    if False:',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: an entrant with no verdict is skipped, not refused',
        '        if missing:\n',
        '        if False:\n',
    ),
    (
        'sportspicker_core/survivor.py',
        "survivor: a weighted engine's result is read as a survivor pick",
        '    _check_unit_result(result, "survivor picks")\n',
        '',
    ),
    (
        'sportspicker_core/survivor.py',
        'survivor: a fight is read by its scores',
        '    if outcome.detail is not None:\n',
        '    if False:\n',
    ),
    (
        'sportspicker_core/survivor.py',
        "history: a member's loss is not read",
        '        if out:\n            out_in = index\n',
        '        if False:\n            out_in = index\n',
    ),
    (
        'sportspicker_core/survivor.py',
        'history: rounds after the loss keep counting',
        '        if out_in is not None:\n            continue\n',
        '        if False:\n            continue\n',
    ),
    (
        'sportspicker_core/survivor.py',
        'history: an unknown verdict is read as one',
        '        if not isinstance(verdict, Verdict):\n            raise ValueError',
        '        if False:\n            raise ValueError',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — the tree: a bracket with a game in it twice is accepted',
        '        if slot.id in by_id:\n            return f"slot {slot.id} is in the bracket twice"',
        '        if False:\n            return f"slot {slot.id} is in the bracket twice"',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — the tree: a skipped round is accepted',
        '    if rounds != list(range(len(rounds))):',
        '    if False:',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — the tree: a team seeded into two games is accepted',
        '            if side.team in seeded:',
        '            if False:',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — the tree: a game may wait on a game of its own round',
        '        if feeder.round >= round_:',
        '        if feeder.round > round_:',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — the tree: one winner goes on to two games',
        '        if feeder.id in fed:',
        '        if False:',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — the tree: a bracket with two finals is accepted',
        '    if len(finals) != 1:',
        '    if len(finals) < 1:',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — re-seeding: one place of a pool is in two games',
        '                if side.place in places[pool.id]:',
        '                if False:',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — re-seeding: a place past the entrants is accepted',
        '                if side.place >= len(pool.entrants):',
        '                if False:',
    ),
    (
        'sportspicker_core/brackets.py',
        "brackets — re-seeding: a pool fills a round that is not its own",
        '                if pool.round != slot.round:',
        '                if False:',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — re-seeding: a place of a pool is left out of every game',
        '        if missing:\n            return f"place {missing[0]}',
        '        if False:\n            return f"place {missing[0]}',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — re-seeding: a team with no seed can reach a pool',
        '        if unseeded:',
        '        if False:',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — re-seeding: two teams in a pool share a seed',
        '            if seed in taken:',
        '            if False:',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — re-seeding: a pool ranks its entrants worst first',
        '        known = sorted((t for t in teams if t is not None), key=pool.seeds.__getitem__)',
        '        known = sorted((t for t in teams if t is not None), key=pool.seeds.__getitem__, reverse=True)',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — re-seeding: a place is filled before the teams that could still arrive are known',
        '        return settled[side.place] if side.place < len(settled) else None',
        '        return known[side.place] if side.place < len(known) else None',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — standing: a pick reads as open in a game whose known teams do not include it',
        '    if None not in teams[slot_id] and team not in teams[slot_id]:\n        return OUT',
        '    if False:\n        return OUT',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — results: a team that was never in the game can be recorded as its winner',
        '    if team not in teams:',
        '    if False:',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — results: a game can be decided before both its teams are known',
        '    if None in teams:\n        return f"the teams in slot',
        '    if False:\n        return f"the teams in slot',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — results: a corrected result leaves the later results that depended on it standing',
        '            del standing[slot.id]',
        '            pass',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — results: a later result survives its earlier game being withdrawn',
        '        if None in teams or standing[slot.id] not in teams:',
        '        if standing[slot.id] not in teams:',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — picks: a member may pick a team their own bracket never sent to that game',
        '        if team not in reachable:',
        '        if False:',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — picks: a pick for a game that is not in the bracket is accepted',
        '        if slot is None:\n            errors[slot_id] = f"slot {slot_id} is not in the bracket"\n            continue',
        '        if slot is None:\n            continue',
    ),
    (
        'sportspicker_core/brackets.py',
        "brackets — scoring: a wrong pick earns the round's points",
        '    return round_points if picked == winner else 0',
        '    return round_points if picked == winner else round_points',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — scoring: an undecided game already scores, as a miss',
        '    if winner is None:\n        return None\n    return round_points',
        '    if winner is None:\n        return 0\n    return round_points',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — scoring: a round may be worth nothing',
        '    if points < 1:',
        '    if points < 0:',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — scoring: the suggested points stop doubling',
        '    return [first * 2 ** n for n in range(rounds)]',
        '    return [first * (n + 1) for n in range(rounds)]',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — standing: a right pick reads as wrong, and a wrong one as right',
        '        return RIGHT if winners[slot_id] == team else WRONG',
        '        return WRONG if winners[slot_id] == team else RIGHT',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — standing: a pick of a team already knocked out still reads as open',
        '    return OUT if lost else OPEN',
        '    return OPEN',
    ),
    (
        'sportspicker_core/brackets.py',
        'brackets — standing: a team reads as out for a game it won',
        '    lost = any(team in teams[decided] and winner != team for',
        '    lost = any(team in teams[decided] for',
    ),
    (
        "sportspicker_core/formats.py",
        "pick any N: a short round asks for more games than it has",
        "    return min(picks_per_round, game_count)",
        "    return picks_per_round",
    ),
    (
        "sportspicker_core/formats.py",
        "best bets: a wrong one is paid",
        "points_earned=points if result.is_correct else 0)",
        "points_earned=points)",
    ),
    (
        "sportspicker_core/formats.py",
        "best bets: one worth a plain pick is accepted",
        "    if points < 2:",
        "    if points < 1:",
    ),
    (
        "sportspicker_core/drops.py",
        "dropped rounds: they drop as soon as that many have finished, leaving nothing",
        "    if len(rounds) <= drop:",
        "    if len(rounds) < drop:",
    ),
    (
        "sportspicker_core/drops.py",
        "dropped rounds: wins no longer settle equal points",
        "(rounds[i].points, rounds[i].wins, i)",
        "(rounds[i].points, i)",
    ),
    (
        "sportspicker_core/drops.py",
        "dropped rounds: the later of two equal rounds goes",
        "(rounds[i].points, rounds[i].wins, i)",
        "(rounds[i].points, rounds[i].wins, -i)",
    ),
    (
        "sportspicker_core/drops.py",
        "dropped rounds: the best rounds go instead of the worst",
        "sorted(worst[:drop])",
        "sorted(worst[-drop:])",
    ),
]


def run_suite() -> bool:
    """
    True when the core suite passes.

    Each run compiles into its own empty bytecode cache. Python trusts a
    cached .pyc whose source has the same size and the same mtime to the
    second, and a mutant is often the same size as the line it replaces and
    written back within the second. Sharing the repo's __pycache__, a run
    could import the previous mutant instead of the code on disk (a false
    kill, or a false survivor), and the restored tree could keep a mutant's
    .pyc for the next ordinary test run, which is how it was found
    (2026-11-27: test_a_value_below_one_is_refused failed after a dry run).
    """
    with tempfile.TemporaryDirectory(prefix="mutation-pycache-") as cache:
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "tests_core", "-q", "-x", "-p", "no:warnings",
             "-p", "no:cacheprovider"],
            cwd=REPO, capture_output=True, text=True,
            env={**os.environ, "PYTHONPYCACHEPREFIX": cache},
        )
    return result.returncode == 0


def main():
    killed, survived = [], []

    for path, goal, original, mutated in MUTANTS:
        target = REPO / path
        source = target.read_text()
        if original not in source:
            print(f"SKIP  (snippet not found) {goal}")
            continue

        target.write_text(source.replace(original, mutated, 1))
        try:
            passed = run_suite()
        finally:
            target.write_text(source)

        if passed:
            survived.append((path, goal))
            print(f"SURVIVED  {goal}")
        else:
            killed.append((path, goal))
            print(f"killed    {goal}")

    total = len(killed) + len(survived)
    print(f"\nkill rate: {len(killed)}/{total} = {len(killed) / total:.2f}")
    if survived:
        print("\nsurvivors — branches the tests assert too loosely:")
        for path, goal in survived:
            print(f"  {path}: {goal}")


main()
