"""Plain-language descriptions of the 4 incident hypotheses."""

HYPOTHESES: dict[str, dict] = {
    "db_pool_exhaustion": {
        "description": "All database connections in the service pool are busy, causing requests to wait or fail.",
        "supporting_signals": [
            "Logs about full database pool, saturated connections, or waiting on DB leases",
            "Active DB connections at pool limit alongside rising error rate and latency",
        ],
        "contradicting_signals": [
            "Low active DB connections and normal error rate",
        ],
    },
    "downstream_timeout": {
        "description": "An external dependency or payment gateway is taking too long to reply and timing out.",
        "supporting_signals": [
            "Logs about slow or stalled external gateway, card processor, or third-party RPC calls",
            "High dependency latency alongside elevated request latency and errors",
        ],
        "contradicting_signals": [
            "Low dependency latency showing fast replies from external services",
        ],
    },
    "memory_leak": {
        "description": "Service memory usage keeps climbing without freeing objects, causing slowdowns or OOM risk.",
        "supporting_signals": [
            "Logs about rising heap, high RSS memory, GC thrashing, or out-of-memory pressure",
            "Memory usage far above baseline alongside climbing latency",
        ],
        "contradicting_signals": [
            "Memory usage staying flat near normal baseline",
        ],
    },
    "bad_deployment": {
        "description": "A recent code or configuration release introduced a broken setting or invalid endpoint.",
        "supporting_signals": [
            "Logs about startup config failures, broken gateway URLs, or errors right after a release",
            "Recent deployment showing invalid config diffs and immediate spike in error rate",
        ],
        "contradicting_signals": [
            "Recent deployment only changed documentation with no config changes",
        ],
    },
}
