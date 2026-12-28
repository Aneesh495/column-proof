#pragma once

#include "board.hpp"
#include <array>
#include <stdexcept>
#include <optional>
#include <string>
#include <string_view>
#include <unordered_map>

namespace columnproof {

// A fixed colored target lets us discard every drop that is not part of
// the target or whose color disagrees with the next player. Each prefix
// has exactly the same future choices regardless of its own history.
// 7^20 bounds the number of possible histories well below 2^64.
class HistoryCounter {
    Board target_;
    Bits first_;
    bool mirror_;
    std::unordered_map<Bits, Bits> memo_;

    Bits candidates(const Board& prefix) const {
        if (prefix.terminal() || prefix.ply >= target_.ply) return 0;
        const Bits color = prefix.ply % 2 == 0 ? first_ : target_.used ^ first_;
        return prefix.drops() & target_.used & color;
    }

    Bits mass(const Board& prefix) {
        if (prefix.ply == target_.ply)
            return prefix.used == target_.used && prefix.turn == target_.turn ? 1 : 0;
        const Bits key = prefix.key();
        const Bits reflected = mirror_ ? Board::reflect(key) : key;
        const Bits canonical = reflected < key ? reflected : key;
        const auto found = memo_.find(canonical);
        if (found != memo_.end()) return found->second;
        Bits total = 0;
        Bits drops = candidates(prefix);
        while (drops) {
            const Bits drop = drops & (0ull - drops);
            drops &= drops - 1;
            total += mass(prefix.after(drop));
        }
        memo_.emplace(canonical, total);
        return total;
    }

public:
    static constexpr int max_ply = 20;

    explicit HistoryCounter(Board target) : target_(target),
        first_(target.ply % 2 == 0 ? target.turn : target.other()),
        mirror_(Board::reflect(target.used) == target.used && Board::reflect(target.turn) == target.turn) {
        if (target.ply < 0 || target.ply > max_ply)
            throw std::invalid_argument("history count supports at most 20 plies");
    }

    struct Summary {
        Bits total;
        std::array<Bits, columns> first;
        std::size_t states;
    };

    // Lexicographic order over the column digits 1..7. The count of
    // completions after each earlier digit is its entire ordinal block.
    std::optional<std::string> unrank(Bits ordinal) {
        Board prefix;
        if (ordinal >= mass(prefix)) return std::nullopt;
        std::string word;
        while (prefix.ply < target_.ply) {
            const Bits drops = candidates(prefix);
            bool chosen = false;
            for (int c = 0; c < columns; ++c) {
                const Bits drop = drops & Board::column(c);
                if (!drop) continue;
                const Board next = prefix.after(drop);
                const Bits count = mass(next);
                if (ordinal < count) {
                    word.push_back(static_cast<char>('1' + c));
                    prefix = next;
                    chosen = true;
                    break;
                }
                ordinal -= count;
            }
            if (!chosen) return std::nullopt;
        }
        return ordinal == 0 ? std::optional<std::string>(word) : std::nullopt;
    }

    std::optional<Bits> rank(std::string_view word) {
        if (word.size() != static_cast<std::size_t>(target_.ply)) return std::nullopt;
        Board prefix;
        Bits ordinal = 0;
        for (char digit : word) {
            if (digit < '1' || digit > '7') return std::nullopt;
            const int selected = digit - '1';
            const Bits drops = candidates(prefix);
            const Bits requested = drops & Board::column(selected);
            if (!requested) return std::nullopt;
            for (int c = 0; c < selected; ++c) {
                const Bits drop = drops & Board::column(c);
                if (drop) ordinal += mass(prefix.after(drop));
            }
            prefix = prefix.after(requested);
            if (mass(prefix) == 0) return std::nullopt;
        }
        if (prefix.used != target_.used || prefix.turn != target_.turn) return std::nullopt;
        return ordinal;
    }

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
