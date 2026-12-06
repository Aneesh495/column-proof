#include "search.hpp"

#include <charconv>
#include <chrono>
#include <csignal>
#include <iostream>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>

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
    if (options.command != "query" && options.command != "solve" && options.command != "batch") {
        throw std::invalid_argument("use solve, query, or batch");
    }
    options.batch = options.command == "batch";
    bool movesSet = false;
    for (int i = 2; i < argc; ++i) {
        std::string_view arg = argv[i];
        auto value = [&]() -> std::string_view {
            if (++i == argc) throw std::invalid_argument("missing option value");
            return argv[i];
        };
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
    std::cout << "],\"candidate_proved\":" << (result.optimal ? "true" : "false")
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

static void batch(Search& search, const Options& options) {
    std::string line;
    line.reserve(capacity + 2);
    auto flush = [&] {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.size() <= capacity) query(search, options, line);
        else std::cout << "{\"error\":\"history exceeds board capacity\"}\n";
        std::cout.flush();
        line.clear();
    };
    for (int ch; !cancelled && (ch = std::cin.get()) != EOF;) {
        if (ch == '\n') flush();
        else if (line.size() < capacity + 2) line.push_back(static_cast<char>(ch));
    }
    if (!cancelled && !line.empty()) flush();
}

int main(int argc, char** argv) {
    try {
        auto options = parse(argc, argv);
        std::signal(SIGINT, interrupt);
        std::signal(SIGTERM, interrupt);
        auto entries = std::make_unique<Bits[]>(1ull << options.cache);
        Search search{{entries.get(), options.cache}};
        if (options.batch) batch(search, options);
        else query(search, options, options.moves);
    } catch (const std::exception& error) {
        std::cerr << "columnproof: " << error.what() << '\n';
        return 2;
    }
}
