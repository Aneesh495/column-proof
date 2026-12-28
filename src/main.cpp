#include "search.hpp"
#include "history.hpp"

#include <charconv>
#include <chrono>
#include <csignal>
#include <cstdio>
#include <iostream>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#include <unordered_map>

using namespace columnproof;
using Clock = std::chrono::steady_clock;
static volatile std::sig_atomic_t cancelled = 0;

struct Options {
    std::string command = "query";
    std::string moves;
    unsigned cache = 22;
    Bits nodes = std::numeric_limits<Bits>::max();
    Bits milliseconds = 30000;
    bool batch = false;
    bool valueOnly = false;
    bool tactics = false;
    bool orbits = false;
};

static void interrupt(int) { cancelled = 1; }

static bool stopped(void* context) {
    return cancelled || Clock::now() >= *static_cast<Clock::time_point*>(context);
}

static Bits number(std::string_view text) {
    Bits value;
    auto [end, error] = std::from_chars(text.data(), text.data() + text.size(), value);
    if (error != std::errc{} || end != text.data() + text.size()) {
        throw std::invalid_argument("expected an unsigned decimal integer");
    }
    return value;
}

static const char* reason(MoveError error) {
    switch (error) {
        case MoveError::invalid_column: return "invalid column";
        case MoveError::full_column: return "full column";
        case MoveError::finished: return "move after terminal position";
        default: return "unknown move error";
    }
}

static Options parse(int argc, char** argv) {
    Options options;
    if (argc > 1) options.command = argv[1];
    if (options.command != "query" && options.command != "solve" && options.command != "batch" &&
        options.command != "tactics" && options.command != "tactics-batch" &&
        options.command != "orbits" && options.command != "orbits-batch") {
        throw std::invalid_argument("use solve, query, batch, tactics, tactics-batch, orbits, or orbits-batch");
    }
    options.tactics = options.command == "tactics" || options.command == "tactics-batch";
    options.orbits = options.command == "orbits" || options.command == "orbits-batch";
    options.batch = options.command == "batch" || options.command == "tactics-batch" ||
        options.command == "orbits-batch";
    bool movesSet = false;
    for (int i = 2; i < argc; ++i) {
        std::string_view arg = argv[i];
        auto value = [&]() -> std::string_view {
            if (++i == argc) throw std::invalid_argument("missing option value");
            return argv[i];
        };
        if ((options.tactics || options.orbits) && arg.starts_with("-")) {
            throw std::invalid_argument("diagnostic needs no search options");
        }
        if (arg == "--cache") {
            auto cache = number(value());
            if (cache < 12 || cache > 27) throw std::invalid_argument("cache exponent must be 12..27");
            options.cache = static_cast<unsigned>(cache);
        } else if (arg == "--value-only" && options.batch) {
            options.valueOnly = true;
        } else if (arg == "--nodes") {
            options.nodes = number(value());
        } else if (arg == "--ms") {
            options.milliseconds = number(value());
            if (options.milliseconds > 3600000) throw std::invalid_argument("time limit must be 0..3600000 ms");
        } else if (!options.batch && !movesSet && !arg.starts_with("-")) {
            options.moves = arg;
            movesSet = true;
        } else {
            throw std::invalid_argument("unexpected argument");
        }
    }
    return options;
}

static void interval(Interval range) {
    std::cout << '[' << range.lower << ',' << range.upper << ']';
}

static void query(Search& search, const Options& options, const std::string& moves) {
    Board board;
    unsigned at;
    auto error = replay(board, moves.data(), static_cast<unsigned>(moves.size()), at);
    if (error != MoveError::none) {
        std::cout << "{\"error\":\"" << reason(error) << "\",\"ply\":" << at + 1 << "}\n";
        return;
    }

    const auto start = Clock::now();
    auto deadline = start + std::chrono::milliseconds(options.milliseconds);
    search.reset(options.nodes, stopped, &deadline);
    bool alternatives = options.command != "solve" && !options.valueOnly;
    Analysis result = analyze(search, board, alternatives);
    const auto elapsed = std::chrono::duration_cast<std::chrono::microseconds>(Clock::now() - start).count();
    const int score = result.root.lower;
    const int distance = score > 0 ? decisive - score - board.ply : decisive + score - board.ply;
    const bool exact = result.root.exact();
    bool enumerated = alternatives || board.terminal();
    for (int c = 0; c < columns; ++c) {
        if ((result.legal & (1u << c)) && !result.moves[c].exact()) enumerated = false;
    }
    std::cout << "{\"schema\":1,\"moves\":\"" << moves << "\",\"status\":\""
              << (exact ? "exact" : "bounded") << "\",\"provenance\":\"native-search\",\"range\":";
    interval(result.root);
    std::cout << ",\"wdl\":";
    if (result.root.lower > 0) std::cout << "\"win\"";
    else if (result.root.upper < 0) std::cout << "\"loss\"";
    else if (exact) std::cout << "\"draw\"";
    else std::cout << "null";
    std::cout << ",\"distance\":";
    if (exact && score) std::cout << distance;
    else std::cout << "null";
    std::cout << ",\"candidate\":";
    if (result.best >= 0) std::cout << result.best + 1;
    else std::cout << "null";
    std::cout << ",\"optimal\":[";
    bool comma = false;
    for (int c = 0; c < columns; ++c) {
        if (!(result.optimal & (1u << c))) continue;
        if (comma) std::cout << ',';
        std::cout << c + 1;
        comma = true;
    }
    std::cout << "],\"outcome_optimal\":";
    const bool complete_support = exact && enumerated;
    const auto sign = [](int v) { return (v > 0) - (v < 0); };
    const auto support = [&](bool tradeoff_only) {
        if (!complete_support) {
            std::cout << "null";
            return;
        }
        std::cout << '[';
        bool separator = false;
        for (int c = 0; c < columns; ++c) {
            if (!(result.legal & (1u << c))) continue;
            const int v = result.moves[c].lower;
            if (sign(v) != sign(score) || (tradeoff_only && v == score)) continue;
            if (separator) std::cout << ',';
            std::cout << c + 1;
            separator = true;
        }
        std::cout << ']';
    };
    support(false);
    std::cout << ",\"distance_tradeoffs\":";
    support(true);
    std::cout << ",\"candidate_proved\":" << (result.optimal ? "true" : "false")
              << ",\"alternatives_complete\":" << (enumerated ? "true" : "false")
              << ",\"movescores\":[";
    comma = false;
    for (int c = 0; c < columns; ++c) {
        if (!(result.legal & (1u << c))) continue;
        if (comma) std::cout << ',';
        std::cout << "{\"column\":" << c + 1 << ",\"range\":";
        interval(result.moves[c]);
        std::cout << '}';
        comma = true;
    }
    std::cout << "],\"nodes\":" << search.nodes << ",\"cache_hits\":" << search.cache.hits
              << ",\"cache_bytes\":" << (8ull << options.cache)
              << ",\"microseconds\":" << elapsed << ",\"stop\":";
    if (search.interrupted) {
        std::cout << (cancelled ? "\"signal\"" : search.nodes == options.nodes ? "\"node-limit\"" : "\"time-limit\"");
    } else std::cout << "null";
    std::cout << "}\n";
}

static void columnList(Bits mask) {
    std::cout << '[';
    bool comma = false;
    for (int col = 0; col < columns; ++col) {
        if (!(mask & Board::column(col))) continue;
        if (comma) std::cout << ',';
        std::cout << col + 1;
        comma = true;
    }
    std::cout << ']';
}

static void tactics(const std::string& moves) {
    Board board;
    unsigned at;
    const auto error = replay(board, moves.data(), static_cast<unsigned>(moves.size()), at);
    if (error != MoveError::none) {
        std::cout << "{\"error\":\"" << reason(error) << "\",\"ply\":" << at + 1 << "}\n";
        return;
    }
    const bool terminal = board.terminal();
    const Bits legal = terminal ? 0 : board.drops();
    const Bits wins = legal & Board::gaps(board.turn, board.used);
    const Bits safe = wins | survivingDrops(legal, Board::gaps(board.other(), board.used));
    std::cout << "{\"moves\":\"" << moves << "\",\"terminal\":"
              << (terminal ? "true" : "false") << ",\"legal\":";
    columnList(legal);
    std::cout << ",\"immediate_wins\":";
    columnList(wins);
    std::cout << ",\"non_losing\":";
    columnList(safe);
    std::cout << "}\n";
}

// Reflect a legal column only when the current colored position is fixed.
// This is a diagnostic; the search and tactical policies are unchanged.
static void actionOrbits(const std::string& moves) {
    Board board;
    unsigned at;
    const auto error = replay(board, moves.data(), static_cast<unsigned>(moves.size()), at);
    if (error != MoveError::none) {
        std::cout << "{\"error\":\"" << reason(error) << "\",\"ply\":" << at + 1 << "}\n";
        return;
    }
    const bool terminal = board.terminal();
    const Bits legal = terminal ? 0 : board.drops();
    const bool mirror = Board::reflect(board.used) == board.used &&
                        Board::reflect(board.turn) == board.turn;
    std::cout << "{\"moves\":\"" << moves << "\",\"terminal\":"
              << (terminal ? "true" : "false") << ",\"stabilizer\":" << (mirror ? 2 : 1)
              << ",\"legal\":";
    columnList(legal);
    std::cout << ",\"orbits\":[";
    unsigned visited = 0;
    int legalCount = 0;
    bool comma = false;
    for (int col = 0; col < columns; ++col) {
        if (!(legal & Board::column(col))) continue;
        ++legalCount;
        if (visited & (1u << col)) continue;
        if (comma) std::cout << ',';
        std::cout << '[' << col + 1;
        visited |= 1u << col;
        const int partner = columns - 1 - col;
        if (mirror && partner != col && (legal & Board::column(partner))) {
            std::cout << ',' << partner + 1;
            visited |= 1u << partner;
        }
        std::cout << ']';
        comma = true;
    }
    std::cout << "],\"fixed_counts\":[" << legalCount;
    if (mirror) std::cout << ',' << ((legal & Board::column(columns / 2)) ? 1 : 0);
    std::cout << "]}\n";
}

// Exact weighted breadth-first layers. For a mirror-fixed root, a reflected
// orbit has uniform labeled history mass. Store the combined mass once.
static void frontier(int argc, char** argv) {
    if (argc < 3 || argc > 4) throw std::invalid_argument("frontier DEPTH [MOVES]");
    const Bits depth = number(argv[2]);
    if (depth > 6) throw std::invalid_argument("frontier depth limit is 6");
    const std::string moves = argc == 4 ? argv[3] : "";
    Board root;
    unsigned at;
    const auto error = replay(root, moves.data(), static_cast<unsigned>(moves.size()), at);
    if (error != MoveError::none) throw std::invalid_argument(reason(error));
    const bool quotient = Board::reflect(root.used) == root.used && Board::reflect(root.turn) == root.turn;
    const auto canonical = [quotient](Board board) {
        if (quotient && Board::reflect(board.key()) < board.key())
            return Board{Board::reflect(board.turn), Board::reflect(board.used), board.ply};
        return board;
    };
    const auto orbitSize = [quotient](Board board) -> Bits {
        return quotient && Board::reflect(board.key()) != board.key() ? 2 : 1;
    };
    struct Entry { Board board; Bits count = 0; };
    std::unordered_map<Bits, Entry> layer;
    layer.emplace(root.key(), Entry{root, 1});
    std::size_t peakRepresentatives = 0;
    std::cout << "{\"layers\":[";
    for (Bits d = 0; d <= depth; ++d) {
        Bits histories = 0, positions = 0, terminalHistories = 0, terminalPositions = 0, maximum = 0;
        if (layer.size() > peakRepresentatives) peakRepresentatives = layer.size();
        std::unordered_map<Bits, Entry> next;
        for (const auto& [key, entry] : layer) {
            (void)key;
            const Bits orbit = orbitSize(entry.board);
            if (entry.count % orbit) throw std::logic_error("unequal mirror orbit mass");
            histories += entry.count;
            positions += orbit;
            const Bits labeledMass = entry.count / orbit;
            if (labeledMass > maximum) maximum = labeledMass;
            if (entry.board.terminal()) {
                terminalHistories += entry.count;
                terminalPositions += orbit;
                continue;
            }
            if (d == depth) continue;
            Bits drops = entry.board.drops();
            while (drops) {
                const Bits drop = drops & (0ull - drops);
                drops &= drops - 1;
                // Each representative drop corresponds bijectively to one
                // drop from each state in its orbit; add the combined mass.
                const Board child = canonical(entry.board.after(drop));
                auto [iter, inserted] = next.try_emplace(child.key(), Entry{child, 0});
                (void)inserted;
                iter->second.count += entry.count;
            }
        }
        if (d) std::cout << ',';
        std::cout << "{\"depth\":" << d << ",\"histories\":" << histories
                  << ",\"positions\":" << positions << ",\"terminal_histories\":" << terminalHistories
                  << ",\"terminal_positions\":" << terminalPositions << ",\"max_multiplicity\":" << maximum << '}';
        layer.swap(next);
    }
    std::cout << "],\"mirror_quotient\":" << (quotient ? "true" : "false")
              << ",\"peak_representatives\":" << peakRepresentatives << "}\n";
}


// Count distinct legal histories from the empty board to this exact
// colored game position. Unlike frontier, the target is fixed.
static void historyCount(const std::string& moves) {
    if (moves.size() > HistoryCounter::max_ply) {
        std::cout << "{\"error\":\"history count supports at most 20 plies\"}\n";
        return;
    }
    Board target;
    unsigned at;
    const auto error = replay(target, moves.data(), static_cast<unsigned>(moves.size()), at);
    if (error != MoveError::none) {
        std::cout << "{\"error\":\"" << reason(error) << "\",\"ply\":" << at + 1 << "}\n";
        return;
    }
    const auto result = HistoryCounter(target).summary();
    std::cout << "{\"moves\":\"" << moves << "\",\"histories\":" << result.total
              << ",\"first\":[";
    for (int i = 0; i < columns; ++i) {
        if (i) std::cout << ',';
        std::cout << result.first[i];
    }
    std::cout << "],\"states\":" << result.states << "}\n";
}


static void historyOrdinal(int argc, char** argv, bool rankMode) {
    if (argc != 4) throw std::invalid_argument("history-rank WITNESS WORD or history-unrank WITNESS ORDINAL");
    const std::string witness = argv[2];
    if (witness.size() > HistoryCounter::max_ply)
        throw std::invalid_argument("history ordinal supports at most 20 plies");
    Board target;
    unsigned at;
    const auto error = replay(target, witness.data(), static_cast<unsigned>(witness.size()), at);
    if (error != MoveError::none) throw std::invalid_argument(reason(error));
    HistoryCounter counter(target);
    if (rankMode) {
        const auto rank = counter.rank(argv[3]);
        if (!rank) throw std::invalid_argument("word is not a legal history of this target");
        std::cout << "{\"rank\":" << *rank << "}\n";
    } else {
        const auto word = counter.unrank(number(argv[3]));
        if (!word) throw std::invalid_argument("ordinal absent from this target");
        std::cout << "{\"history\":\"" << *word << "\"}\n";
    }
}

template <typename Handler>
static void batch(Handler handle) {
    std::string line;
    line.reserve(capacity + 2);
    auto flush = [&] {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.size() <= capacity) handle(line);
        else std::cout << "{\"error\":\"history exceeds board capacity\"}\n";
        std::cout.flush();
        line.clear();
    };
    for (int ch; !cancelled && (ch = std::cin.get()) != EOF;) {
        if (ch == '\n') flush();
        else if (line.size() < capacity + 2) line.push_back(static_cast<char>(ch));
    }
    if (!cancelled && (std::cin.bad() || std::ferror(stdin))) {
        throw std::runtime_error("cannot read batch input");
    }
    if (!cancelled && !line.empty()) flush();
}

int main(int argc, char** argv) {
    try {
        if (argc > 1 && std::string_view(argv[1]) == "frontier") { frontier(argc, argv); return 0; }
        if (argc > 1 && std::string_view(argv[1]) == "history-count") {
            if (argc > 3) throw std::invalid_argument("history-count [MOVES]");
            historyCount(argc == 3 ? argv[2] : "");
            return 0;
        }
        if (argc > 1 && std::string_view(argv[1]) == "history-count-batch") {
            if (argc != 2) throw std::invalid_argument("history-count-batch takes lines from stdin");
            batch(historyCount);
            return 0;
        }
        if (argc > 1 && (std::string_view(argv[1]) == "history-rank" ||
                         std::string_view(argv[1]) == "history-unrank")) {
            historyOrdinal(argc, argv, std::string_view(argv[1]) == "history-rank");
            return 0;
        }
        auto options = parse(argc, argv);
        std::signal(SIGINT, interrupt);
        std::signal(SIGTERM, interrupt);
        if (options.tactics) {
            if (options.batch) batch(tactics);
            else tactics(options.moves);
            return 0;
        }
        if (options.orbits) {
            if (options.batch) batch(actionOrbits);
            else actionOrbits(options.moves);
            return 0;
        }
        auto entries = std::make_unique<Bits[]>(1ull << options.cache);
        Search search{{entries.get(), options.cache}};
        if (options.batch) batch([&](const std::string& line) { query(search, options, line); });
        else query(search, options, options.moves);
    } catch (const std::exception& error) {
        std::cerr << "columnproof: " << error.what() << '\n';
        return 2;
    }
}
