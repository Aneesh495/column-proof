// Independent threshold checker. Uses byte lanes, absolute colors and a
// first-player predicate. It never includes the solver or its bitboard type.
#include <array>
#include <bit>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
using U64 = std::uint64_t;
using Clock = std::chrono::steady_clock;
constexpr U64 feet = 0x0001010101010101;
constexpr U64 tiles = feet * 63;
constexpr int full = 42;
constexpr int origin = 43;
constexpr std::array<int, 4> directions{1, 7, 8, 9};
constexpr std::array<int, 7> centerOut{3, 4, 2, 5, 1, 6, 0};

bool four(U64 color) {
    for (int step : directions) {
        U64 diagonal = color & (color >> step);
        if (diagonal & (diagonal >> (step + step))) return true;
    }
    return false;
}

U64 threat(U64 color) {
    U64 result = 0;
    for (int step : directions) {
        U64 east = color << step;
        U64 west = color >> step;
        U64 inner = east & west;
        result |= (inner & ((east << step) | (west >> step))) |
                  (east & (east << step) & (east << (2 * step))) |
                  (west & (west >> step) & (west >> (2 * step)));
    }
    return result & tiles;
}

struct BudgetExceeded : std::runtime_error {
    using std::runtime_error::runtime_error;
};

struct State {
    U64 first = 0;
    U64 second = 0;
    int used = 0;
    U64 occupied() const { return first | second; }
    U64 floorDrops() const { return (occupied() + feet) & tiles; }
    State drop(U64 bit) const {
        State child = *this;
        if (used % 2) child.second |= bit;
        else child.first |= bit;
        ++child.used;
        return child;
    }
};

State witness(const std::string& history) {
    State state;
    for (char column : history) {
        if (column < '1' || column > '7' || four(state.first) || four(state.second))
            throw std::runtime_error("malformed or post-terminal witness");
        U64 bit = state.floorDrops() & (U64{63} << (8 * (column - '1')));
        if (!bit) throw std::runtime_error("unplayable witness");
        state = state.drop(bit);
    }
    return state;
}

int integer(const std::string& token) {
    int value{};
    auto [end, ec] = std::from_chars(token.data(), token.data() + token.size(), value);
    if (ec != std::errc{} || end != token.data() + token.size())
        throw std::runtime_error("expected integer");
    return value;
}

class ThresholdChecker {
    std::vector<U64> table;
    unsigned addressBits;
    Clock::time_point deadline;
    int goal = 0;
    U64 nodeLimit = std::numeric_limits<U64>::max();

    bool compare(bool firstWon, int ply) const {
        return (firstWon ? origin - ply : ply - origin) >= goal;
    }

    bool visit(State s) {
        if (nodes == nodeLimit)
            throw BudgetExceeded("checker node budget exceeded");
        if (((++nodes) & 65535) == 0 && Clock::now() >= deadline)
            throw BudgetExceeded("checker time budget exceeded");
        bool firstToMove = s.used % 2 == 0;
        U64 own = firstToMove ? s.first : s.second;
        U64 rival = firstToMove ? s.second : s.first;
        U64 occupied = s.occupied();
        U64 available = s.floorDrops();
        if (!available) return goal <= 0;
        if (threat(own) & available) return compare(firstToMove, s.used + 1);

        // Resolve absolute terminal schedules that cannot meet the claim.
        int soonestFirst = s.used + (firstToMove ? 3 : 2);
        int soonestSecond = s.used + (firstToMove ? 2 : 3);
        if (goal > 0 && (soonestFirst > full || origin - soonestFirst < goal)) return false;
        if (goal <= 0 && (soonestSecond > full || soonestSecond - origin >= goal)) return true;

        U64 waiting = threat(rival) & ~occupied;
        U64 immediate = available & waiting;
        U64 choices = available;
        if (immediate) {
            if (std::has_single_bit(immediate)) choices = immediate;
            else return compare(!firstToMove, s.used + 2);
        }
        choices &= ~(waiting >> 1);
        if (!choices) return compare(!firstToMove, s.used + 2);

        U64 code = occupied + s.first;
        U64 mirror = __builtin_bswap64(code) >> 8;
        U64 key = code < mirror ? code : mirror;
        U64& entry = table[(key * 0x517cc1b727220a95ULL) >> (64 - addressBits)];
        const U64 claim = key | (U64(goal + 64) << 56);
        if ((entry & ~(U64{1} << 63)) == claim) return (entry >> 63) != 0;
        if (code == mirror) choices &= 0xffffffff;

        std::array<U64, 7> order{};
        std::array<int, 7> weight{};
        unsigned count = 0;
        for (int col : centerOut) {
            U64 move = choices & (U64{63} << (8 * col));
            if (!move) continue;
            int rank = std::popcount(threat(own | move) & ~(occupied | move));
            unsigned i = count++;
            for (; i && rank > weight[i - 1]; --i) {
                order[i] = order[i - 1];
                weight[i] = weight[i - 1];
            }
            order[i] = move;
            weight[i] = rank;
        }
        bool holds = !firstToMove;
        for (unsigned i = 0; i < count; ++i) {
            if (visit(s.drop(order[i])) == firstToMove) {
                holds = firstToMove;
                break;
            }
        }
        entry = claim | (U64(holds) << 63);
        return holds;
    }

public:
    U64 nodes = 0;

    explicit ThresholdChecker(unsigned bits) : table(U64{1} << bits), addressBits(bits) {}

    bool prove(const std::string& history, int threshold, int milliseconds,
               U64 nodeBudget = std::numeric_limits<U64>::max()) {
        auto s = witness(history);
        nodes = 0;
        nodeLimit = nodeBudget;
        goal = threshold;
        deadline = Clock::now() + std::chrono::milliseconds(milliseconds);
        if (four(s.first)) return compare(true, s.used);
        if (four(s.second)) return compare(false, s.used);
        if (s.used == full) return goal <= 0;
        return visit(s);
    }
};
}

int main(int argc, char** argv) {
    try {
        const bool bounded = argc == 5 && std::string(argv[3]) == "--report-unknown";
        if (argc != 3 && !bounded)
            throw std::runtime_error("usage: columnproof-check CACHE_BITS MS [--report-unknown NODES] (witness and threshold on stdin)");
        U64 nodeBudget = std::numeric_limits<U64>::max();
        if (bounded) {
            std::string word = argv[4];
            auto [end, ec] = std::from_chars(word.data(), word.data() + word.size(), nodeBudget);
            if (ec != std::errc{} || end != word.data() + word.size() || nodeBudget > 1000000000ULL)
                throw std::runtime_error("node limit out of range");
        }
        int bits = integer(argv[1]);
        int milliseconds = integer(argv[2]);
        if (bits < 12 || bits > 27 || milliseconds < 1 || milliseconds > 3600000)
            throw std::runtime_error("limits out of range");
        ThresholdChecker engine(static_cast<unsigned>(bits));
        std::string history;
        std::string goal;
        while (std::cin >> history) {
            // A history without its threshold is a truncated record, not the end of input.
            if (!(std::cin >> goal))
                throw std::runtime_error("incomplete record: history without a threshold");
            int threshold = integer(goal);
            if (threshold < -43 || threshold > 43 || history.size() > 42)
                throw std::runtime_error("claim out of range");
            const auto start = Clock::now();
            try {
                bool result = engine.prove(history == "." ? "" : history, threshold, milliseconds, nodeBudget);
                auto us = std::chrono::duration_cast<std::chrono::microseconds>(Clock::now() - start).count();
                std::cout << result << ' ' << engine.nodes << ' ' << us << std::endl;
            } catch (const BudgetExceeded&) {
                if (!bounded) throw;
                auto us = std::chrono::duration_cast<std::chrono::microseconds>(Clock::now() - start).count();
                // An interrupted claim is neither true nor false. Completed
                // subclaims remain valid and the next record gets fresh limits.
                std::cout << "? " << engine.nodes << ' ' << us << std::endl;
            }
        }
        // A failed history read is only acceptable at end of input; anything else is leftover text.
        if (!std::cin.eof())
            throw std::runtime_error("unreadable input");
    } catch (const std::exception& e) {
        std::cerr << "columnproof-check: " << e.what() << '\n';
        return 2;
    }
}
