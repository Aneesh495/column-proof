#pragma once

#include "board.hpp"
#include <array>
#include <stdexcept>
#include <unordered_map>

namespace columnproof {

// A fixed colored target lets us discard every drop that is not part of
// the target or whose color disagrees with the next player. Each prefix
// has exactly the same future choices regardless of its own history.
// 7^20 bounds the number of possible histories well below 2^64.
class HistoryCounter {
    Board target_;
    Bits first_;
    std::unordered_map<Bits, Bits> memo_;

    Bits candidates(const Board& prefix) const {
        if (prefix.terminal() || prefix.ply >= target_.ply) return 0;
        const Bits color = prefix.ply % 2 == 0 ? first_ : target_.used ^ first_;
        return prefix.drops() & target_.used & color;
    }

    Bits mass(const Board& prefix) {
        if (prefix.ply == target_.ply)
            return prefix.used == target_.used && prefix.turn == target_.turn ? 1 : 0;
        const auto found = memo_.find(prefix.key());
        if (found != memo_.end()) return found->second;
        Bits total = 0;
        Bits drops = candidates(prefix);
        while (drops) {
            const Bits drop = drops & (0ull - drops);
            drops &= drops - 1;
            total += mass(prefix.after(drop));
        }
        memo_.emplace(prefix.key(), total);
        return total;
    }

public:
    static constexpr int max_ply = 20;

    explicit HistoryCounter(Board target) : target_(target),
        first_(target.ply % 2 == 0 ? target.turn : target.other()) {
        if (target.ply < 0 || target.ply > max_ply)
            throw std::invalid_argument("history count supports at most 20 plies");
    }

    struct Summary {
        Bits total;
        std::array<Bits, columns> first;
        std::size_t states;
    };

    Summary summary() {
        const Board empty;
        const Bits total = mass(empty);
        std::array<Bits, columns> first{};
        const Bits drops = candidates(empty);
        for (int c = 0; c < columns; ++c) {
            const Bits drop = drops & Board::column(c);
            if (drop) first[c] = mass(empty.after(drop));
        }
        return {total, first, memo_.size()};
    }
};

}
