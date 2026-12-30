#pragma once
#include "board.hpp"

namespace columnproof {

constexpr int preference[] = {3, 2, 4, 1, 5, 0, 6};

struct Interval {
    int lower;
    int upper;
    bool exact() const { return lower == upper; }
};

struct Transpositions {
    static constexpr Bits keyMask = (1ull << 49) - 1;
    Bits* entries;
    unsigned exponent;
    Bits hits = 0;

    Bits& slot(Bits key) const {
        // Mix both initially zero high bits and nearby keys before selecting a slot.
        return entries[(key * 0x9e3779b97f4a7c15ull) >> (64 - exponent)];
    }

    Interval bounds(Bits key) {
        Bits word = slot(key);
        if (!word || (word & keyMask) != key) return {-63, 63};
        ++hits;
        return {int((word >> 49) & 127) - 64, int(word >> 56) - 64};
    }

    void record(Bits key, Interval range, int threshold, bool proved) const {
        if (proved) range.lower = threshold;
        else range.upper = threshold - 1;
        slot(key) = key | (Bits(range.lower + 64) << 49) | (Bits(range.upper + 64) << 56);
    }
};

using Stop = bool (*)(void*);

// Drops that give the opponent no immediate alignment. Callers handle wins
// for the side to move separately, because those end the game before a reply.
inline Bits survivingDrops(Bits legal, Bits threats) {
    const Bits forced = threats & legal;
    if (forced & (forced - 1)) return 0;
    return (forced ? forced : legal) & ~(threats >> 1);
}

struct Search {
    Transpositions cache;
    Bits nodes = 0;
    Bits limit = 0;
    Stop stop = nullptr;
    void* context = nullptr;
    bool interrupted = false;

    void reset(Bits budget, Stop callback = nullptr, void* data = nullptr) {
        nodes = 0;
        cache.hits = 0;
        limit = budget;
        stop = callback;
        context = data;
        interrupted = false;
    }

    bool childAtLeast(Board board, int threshold) {
        if (Board::aligned(board.other())) return board.ply - decisive >= threshold;
        return atLeast(board, threshold);
    }

    bool atLeast(Board board, int threshold, int* exactScore = nullptr) {
        if (nodes == limit || ((nodes & 4095) == 0 && stop && stop(context))) {
            interrupted = true;
            return false;
        }
        ++nodes;
        Bits legal = board.drops();
        if (!legal) {
            if (exactScore) *exactScore = 0;
            return threshold <= 0;
        }
        const Bits us = board.turn;
        const Bits them = board.other();
        const Bits wins = Board::gaps(us, board.used);
        if (legal & wins) {
            const int score = capacity - board.ply;
            if (exactScore) *exactScore = score;
            return threshold <= score;
        }

        // A surviving drop postpones the earliest loss by two more plies.
        Bits threats = Board::gaps(them, board.used);
        Bits candidates = survivingDrops(legal, threats);
        if (!candidates) {
            const int score = -(capacity - board.ply - 1);
            if (exactScore) *exactScore = score;
            return threshold <= score;
        }

        // With immediate wins ruled out, the first possible win is three plies
        // away. If there are fewer remaining plies, the ceiling is a draw.
        const int remaining = capacity - board.ply;
        const int upper = remaining > 2 ? remaining - 2 : 0;
        const int lower = remaining > 3 ? 3 - remaining : 0;
        if (exactScore && upper == lower) *exactScore = upper;
        if (threshold > upper) return false;
        if (threshold <= lower) return true;

        const Bits key = board.key();
        const Bits reflected = Board::reflect(key);
        const Bits canonical = reflected < key ? reflected : key;
        Interval known = cache.bounds(canonical);
        if (threshold <= known.lower) return true;
        if (threshold > known.upper) return false;

        struct Candidate { Bits drop; int threats; };
        Candidate ordered[columns];
        int count = 0;
        if (key == reflected) candidates &= 0x0fffffffull;
        // A single surviving drop has no ordering decision; skip its threat score.
        const bool rankDrops = (candidates & (candidates - 1)) != 0;
        for (int col : preference) {
            const Bits drop = candidates & Board::column(col);
            if (!drop) continue;
            const int weight = rankDrops ? __builtin_popcountll(Board::gaps(us | drop, board.used | drop)) : 0;
            int position = count++;
            while (position > 0 && ordered[position - 1].threats < weight) {
                ordered[position] = ordered[position - 1];
                --position;
            }
            ordered[position] = {drop, weight};
        }
        for (int i = 0; i < count; ++i) {
            bool refutation = atLeast(board.after(ordered[i].drop), 1 - threshold);
            if (interrupted) return false;
            if (!refutation) {
                cache.record(canonical, known, threshold, true);
                return true;
            }
        }
        cache.record(canonical, known, threshold, false);
        return false;
    }

    Interval value(Board board) {
        if (Board::aligned(board.other())) {
            const int score = board.ply - decisive;
            return {score, score};
        }
        if (board.ply == capacity) return {0, 0};
        Interval score{board.ply + 1 - capacity, capacity - board.ply};
        // Resolve the sign first. Restrict subsequent windows to attainable
        // terminal plies for the winning color.
        // The sign probe can also establish the complete score through a
        // terminal tactical witness. Reuse it instead of revisiting the same
        // node for every binary threshold. It still consumes one search visit
        // and respects cancellation before inspecting the position.
        int terminalScore = decisive;
        if (atLeast(board, 1, &terminalScore)) score.lower = 1;
        else if (!interrupted) score.upper = 0;
        if (interrupted) return score;
        if (terminalScore != decisive) return {terminalScore, terminalScore};
        if (score.upper == 0) {
            if (atLeast(board, 0)) return {0, 0};
            if (interrupted) return score;
            score.upper = -1;
        }
        const int parity = (board.ply + (score.lower > 0 ? 0 : 1)) & 1;
        if ((score.lower & 1) != parity) ++score.lower;
        if ((score.upper & 1) != parity) --score.upper;
        while (!score.exact()) {
            const int choices = (score.upper - score.lower) / 2;
            const int threshold = score.lower + 2 * ((choices + 1) / 2);
            const bool passed = atLeast(board, threshold);
            if (interrupted) break;
            if (passed) score.lower = threshold;
            else score.upper = threshold - 2;
        }
        return score;
    }
};

inline int recommendation(Board board) {
    int best = -1;
    int bestWeight = -32768;
    Bits legal = board.drops();
    const Bits us = board.turn;
    const Bits them = board.other();
    const Bits theirGaps = Board::gaps(them, board.used);
    for (int col : preference) {
        Bits drop = legal & Board::column(col);
        if (!drop) continue;
        if (Board::aligned(us | drop)) return col;
        Board next = board.after(drop);
        int weight = __builtin_popcountll(Board::gaps(us | drop, next.used)) * 8;
        if (next.drops() & theirGaps) weight -= 1000;
        if (weight > bestWeight) {
            bestWeight = weight;
            best = col;
        }
    }
    return best;
}

struct Analysis {
    Interval root;
    Interval moves[columns];
    int best;
    unsigned legal;
    unsigned optimal;
};

inline Analysis analyze(Search& engine, Board board, bool alternatives) {
    Analysis result{};
    for (auto& interval : result.moves) interval = {-63, 63};
    result.best = board.terminal() ? -1 : recommendation(board);
    Bits drops = board.terminal() ? 0 : board.drops();
    for (int col = 0; col < columns; ++col) {
        const Bits drop = drops & Board::column(col);
        if (drop) result.legal |= 1u << col;
    }
    result.root = engine.value(board);
    if (engine.interrupted || !drops) return result;

    // An exact loss at the earliest possible opponent win means every
    // legal drop gives that opponent a decisive reply. Any surviving drop
    // would postpone the loss by at least two plies (or draw), contradicting
    // the exact value. Reuse the proof for complete move support without
    // re-entering the threshold search or consuming the remaining budget.
    if (result.root.exact() && result.root.lower < 0 &&
        result.root.lower == board.ply + 1 - capacity) {
        if (alternatives) {
            result.optimal = result.legal;
            for (int col = 0; col < columns; ++col) {
                if (result.legal & (1u << col)) result.moves[col] = result.root;
            }
        } else {
            result.optimal = 1u << result.best;
            result.moves[result.best] = result.root;
        }
        return result;
    }

    // Find a proved candidate before spending time on the other columns.
    int queue[columns];
    int size = 0;
    queue[size++] = result.best;
    for (int col : preference) {
        if (col != result.best && (result.legal & (1u << col))) queue[size++] = col;
    }
    for (int i = 0; i < size; ++i) {
        int col = queue[i];
        Board child = board.after(drops & Board::column(col));
        const bool worse = engine.childAtLeast(child, 1 - result.root.lower);
        if (engine.interrupted) return result;
        if (worse) continue;
        result.optimal = 1u << col;
        result.best = col;
        result.moves[col] = result.root;
        break;
    }
    if (!alternatives) return result;
    for (int i = 0; i < size; ++i) {
        const int col = queue[i];
        if (result.optimal & (1u << col)) continue;
        const Bits drop = drops & Board::column(col);
        Interval child = engine.value(board.after(drop));
        auto& range = result.moves[col];
        range = {-child.upper, -child.lower};
        if (range.lower == result.root.lower) result.optimal |= 1u << col;
        if (engine.interrupted) break;
    }
    return result;
}

}
