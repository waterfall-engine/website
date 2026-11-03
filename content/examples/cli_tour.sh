#!/bin/bash
# The command line: the same calls as the examples, from a terminal (guide
# section 14), and the state database's own commands (Appendix A). Each
# command's output is cut to its first lines.
#
#     REMIC_HOME=/path/to/home bash examples/cli_tour.sh
cd "$(dirname "$0")/.." || exit 1
R="python3 -m remic"
run() { echo; echo "\$ $*"; "$@" 2>/dev/null | head -n "${N:-12}"; }

run $R lookup 3136BWZ66                                    # deal, class and group of a CUSIP
run $R page 3136BWZ66                                      # the class page; a deal id gives the deal page
N=22 run $R collateral FNM:2021-011                        # every group's collateral; --json for the dict
run $R components 3136BRWW3                                # the collateral components a speed can be set on
run $R speeds FNM:2021-011                                 # own, cohort and own-pool speeds
run $R cashflow 3136BWZ66 --settle 2026-11-02 --cpr 8      # dated rows; --psa, --smm, --json; --index SOFR30A=3.65 for a floater
run $R price_yield 3136BWZ66 --settle 2026-11-02 --cpr 8 --price 100.5
run $R yield_table 3136BWZ66 --settle 2026-11-02 --cpr 4,8,15,25 --price 100.5
run $R indices FNM:2024-003                                # the indices a deal needs, required and optional
N=30 run $R rules                                          # the payment-date and accrual rules
run $R tree FRE:5615 --depth 2                             # a re-REMIC tree as text; edges for JSON
run $R holders 3137HB6F6                                   # the re-REMIC groups holding a class
run $R validation FRE:4452                                 # validated groups; a CUSIP gives the class's WAL comparison
run $R leaves 3136BRWW3                                    # a re-REMIC group's leaf groups and shares
run python3 -m statedb status                              # the files on hand, per family, and the latest month of each
