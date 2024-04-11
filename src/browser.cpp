#include "search.hpp"

using namespace columnproof;

extern "C" double clock_ms();

namespace {
constexpr unsigned cacheBits = 20;
Bits table[1u << cacheBits];
Search search{{table, cacheBits}};
char history[capacity + 1];
int result[26];

bool expired(void* context) { return clock_ms() >= *static_cast<double*>(context); }

int sample(Board board, int depth, int alpha, int beta) {
    Bits legal = board.drops();
    if (!legal) return 0;
    Bits wins = Board::gaps(board.turn, board.used);
    if (wins & legal) return 2000 + capacity - board.ply;
    if (!depth) {
        Bits threats = Board::gaps(board.other(), board.used);
        return 12 * (__builtin_popcountll(wins) - __builtin_popcountll(threats))
            - 60 * __builtin_popcountll(legal & threats);
    }
    int best = -3000;
    for (int col : preference) {
        Bits drop = legal & Board::column(col);
        if (!drop) continue;
        int score = -sample(board.after(drop), depth - 1, -beta, -alpha);
        if (score > best) best = score;
        if (score > alpha) alpha = score;
        if (alpha >= beta) break;
    }
    return best;
}

int pick(Board board, int depth) {
    if (board.terminal()) return -1;
    if (!depth) return recommendation(board);
    int best = -1;
    int value = -3000;
    Bits legal = board.drops();
    for (int col : preference) {
        Bits drop = legal & Board::column(col);
        if (!drop) continue;
        if (Board::aligned(board.turn | drop)) return col;
        int score = -sample(board.after(drop), depth - 1, -3000, -value);
        if (score > value) {
            value = score;
            best = col;
        }
    }
    return best;
}
}

extern "C" char* input() { return history; }

extern "C" const int* evaluate(int length, int mode, int milliseconds, int nodeLimit) {
    Board board;
    unsigned at;
    for (auto& value : result) value = 0;
    if (length < 0 || length > capacity || replay(board, history, length, at) != MoveError::none) {
        result[0] = -1;
        return result;
    }
    const auto started = clock_ms();
    double deadline = started + milliseconds;
    search.reset(static_cast<Bits>(nodeLimit), expired, &deadline);
    auto answer = analyze(search, board, mode == 0);
    if (mode != 0 && !board.terminal()) answer.best = pick(board, mode == 1 ? 2 : 6);
    if (mode == 0 && !board.terminal() && !answer.optimal) answer.best = pick(board, 5);
    result[0] = mode == 0 ? (answer.root.exact() ? 2 : 1) : 0;
    result[1] = answer.root.lower;
    result[2] = answer.root.upper;
    result[3] = answer.best + 1;
    result[4] = static_cast<int>(answer.legal);
    result[5] = static_cast<int>(answer.optimal);
    result[6] = static_cast<int>(search.nodes);
    result[7] = static_cast<int>(search.cache.hits);
    result[8] = static_cast<int>((clock_ms() - started) * 1000);
    result[9] = search.interrupted;
    for (int col = 0; col < columns; ++col) {
        result[10 + col * 2] = answer.moves[col].lower;
        result[11 + col * 2] = answer.moves[col].upper;
    }
    return result;
}
