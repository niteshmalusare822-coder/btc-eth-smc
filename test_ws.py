 
import socketio
import threading
import time
import sys

URL = "wss://stream.coindcx.com"
TEST_DURATION = 90

CHANNELS = [
    "B-BTC_USDT_1m-futures",
    "B-BTC_USDT@trades-futures",
    "B-ETH_USDT_1m-futures",
    "B-ETH_USDT@trades-futures",
]

sio = socketio.Client(
    logger=True,
    engineio_logger=False,
    reconnection=True
)

counts = {
    "connected": 0,
    "trade": 0,
    "candlestick": 0,
    "disconnect": 0,
    "errors": 0,
    "btc_events": 0,
    "eth_events": 0,
    "unidentified_events": 0,
}

lock = threading.Lock()
test_timer = None


def inspect_payload(response):
    """Identify BTC/ETH from available payload information."""

    payload_text = str(response).upper()

    if "BTC" in payload_text:
        return "btc_events"

    if "ETH" in payload_text:
        return "eth_events"

    return "unidentified_events"


def record_event(event_type, response):
    """Safely update event counters."""

    symbol_key = inspect_payload(response)

    with lock:
        counts[event_type] += 1
        counts[symbol_key] += 1


@sio.event
def connect():
    with lock:
        counts["connected"] += 1

    print("\nPASS: Engine.IO connection established", flush=True)
    print("PASS: Socket.IO namespace connected", flush=True)

    print("\n>>> Joining BTC and ETH Futures channels", flush=True)

    for channel in CHANNELS:
        try:
            sio.emit("join", {"channelName": channel})
            print(f">>> JOIN SENT: {channel}", flush=True)

        except Exception as exc:
            with lock:
                counts["errors"] += 1

            print(
                f"FAIL: Subscription emit error for {channel}: {exc}",
                flush=True
            )


@sio.on("candlestick")
def on_candle(response):
    record_event("candlestick", response)

    print(
        f">>> CANDLESTICK EVENT: {response}",
        flush=True
    )


@sio.on("new-trade")
def on_trade(response):
    record_event("trade", response)

    print(
        f">>> TRADE EVENT: {response}",
        flush=True
    )


@sio.event
def connect_error(data):
    with lock:
        counts["errors"] += 1

    print(
        f"FAIL: Connection error: {data}",
        flush=True
    )


@sio.event
def disconnect():
    with lock:
        counts["disconnect"] += 1

    print(
        ">>> WebSocket disconnected",
        flush=True
    )


def stop_test():
    print(
        "\n>>> 90-second test window completed",
        flush=True
    )

    if sio.connected:
        sio.disconnect()


def print_summary():
    print("\n========== WEBSOCKET TEST SUMMARY ==========")

    with lock:
        snapshot = counts.copy()

    for key, value in snapshot.items():
        print(f"{key}: {value}")

    print("============================================")

    return snapshot


def main():
    global test_timer

    try:
        print(
            ">>> Connecting to CoinDCX Futures WebSocket",
            flush=True
        )

        sio.connect(
            URL,
            transports=["websocket"]
        )

        if not sio.connected:
            raise RuntimeError(
                "Socket.IO connection was not established"
            )

        print(
            f"\n>>> Starting {TEST_DURATION}-second validation",
            flush=True
        )

        test_timer = threading.Timer(
            TEST_DURATION,
            stop_test
        )

        test_timer.daemon = True
        test_timer.start()

        sio.wait()

    except Exception as exc:
        with lock:
            counts["errors"] += 1

        print(
            f"FAIL: WebSocket exception: {exc}",
            flush=True
        )

    finally:
        if test_timer is not None:
            test_timer.cancel()

        if sio.connected:
            sio.disconnect()

        snapshot = print_summary()

    if (
        snapshot["connected"] < 1
        or snapshot["trade"] < 1
        or snapshot["candlestick"] < 1
    ):
        print(
            "\nFAIL: WebSocket validation failed",
            flush=True
        )
        sys.exit(1)

    print(
        "\nPASS: WebSocket trade and candle events received",
        flush=True
    )

    sys.exit(0)


if __name__ == "__main__":
    main()
