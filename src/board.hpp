#pragma once

namespace columnproof {

using Bits = unsigned long long;
static_assert(sizeof(Bits) == 8);
constexpr int columns = 7;
constexpr int rows = 6;
constexpr int capacity = columns * rows;
constexpr int stride = rows + 1;
constexpr int decisive = capacity + 1;

struct Board {
    Bits turn = 0;
    Bits used = 0;
    int ply = 0;

    static constexpr Bits floor = (1ull << 0) | (1ull << 7) | (1ull << 14) |
        (1ull << 21) | (1ull << 28) | (1ull << 35) | (1ull << 42);
    static constexpr Bits field = floor * 63;
    static constexpr Bits column(int index) { return 63ull << (stride * index); }
    Bits other() const { return used ^ turn; }
    Bits drops() const { return (used + floor) & field; }
    Bits key() const { return used + turn; }
    Board after(Bits drop) const { return {other(), used | drop, ply + 1}; }

    static Bits reflect(Bits bits) {
        return ((bits & 127) << 42) | ((bits & (127ull << 7)) << 28) |
            ((bits & (127ull << 14)) << 14) | (bits & (127ull << 21)) |
            ((bits >> 14) & (127ull << 14)) |
            ((bits >> 28) & (127ull << 7)) | ((bits >> 42) & 127);
    }

    static bool aligned(Bits bits) {
        constexpr int steps[] = {1, 6, 7, 8};
        for (int step : steps) {
            Bits pairs = bits & (bits >> step);
            if (pairs & (pairs >> (2 * step))) return true;
        }
        return false;
    }

    static Bits gaps(Bits stones, Bits occupied) {
        Bits spots = (stones << 1) & (stones << 2) & (stones << 3);
        constexpr int steps[] = {6, 7, 8};
        for (int step : steps) {
            Bits left = stones << step;
            Bits right = stones >> step;
            Bits leftPair = left & (left << step);
            Bits rightPair = right & (right >> step);
            spots |= (leftPair & ((left << (2 * step)) | right)) |
                (rightPair & ((right >> (2 * step)) | left));
        }
        return spots & field & ~occupied;
    }

    bool terminal() const { return ply == capacity || aligned(other()); }
};

enum class MoveError { none, invalid_column, full_column, finished };

inline MoveError play(Board& board, int col) {
    if (col < 0 || col >= columns) return MoveError::invalid_column;
    if (board.terminal()) return MoveError::finished;
    Bits square = board.drops() & Board::column(col);
    if (!square) return MoveError::full_column;
    board = board.after(square);
    return MoveError::none;
}

inline MoveError replay(Board& board, const char* moves, unsigned length, unsigned& at) {
    board = {};
    for (at = 0; at < length; ++at) {
        auto error = play(board, moves[at] - '1');
        if (error != MoveError::none) return error;
    }
    return MoveError::none;
}

}
