
import socketio
import threading
import time
import sys
import signal

URL = "wss://stream.coindcx.com"
TEST_DURATION = 90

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
test_finished = threading.Event()


def inspect_payload(response):
    """Identify BTC/ETH when symbol information exists in payload."""
    text = str(response).upper()

    if "BTC" in text:
        counts["btc_events"] += 1
    elif "ETH" in text:
        counts["eth_events"] += 1
    else:
        counts["unidentified_events"] += 1


@sio.event
def connect():
    with lock:
        counts["connected"] += 1

    print("PASS: Engine.IO connection established", flush=True)
    print("PASS: Namespace / is connected", flush=True)

    channels = [
        "B-BTC_USDT_1m-futures",
        "B-BTC_USDT@trades-futures",
        "B-ETH_USDT_1m-futures",
        "B-ETH_USDT@trades-futures",
    ]

    print(">>> Joining BTC and ETH channels", flush=True)

    for channel in channels:
        sio.emit("join", {"channelName": channel})
        print(f">>> JOIN SENT: {channel}", flush=True)


@sio.on("candlestick")
def on_candle(response):
    with lock:
        counts["candlestick"] += 1
        inspect_payload(response)

    print(f">>> CANDLESTICK: {response}", flush=True)


@sio.on("new-trade")
def on_trade(response):
    with lock:
        counts["trade"] += 1
        inspect_payload(response)

    print(f">>> TRADE: {response}", flush=True)


@sio.event
def connect_error(data):
    with lock:
        counts["errors"] += 1

    print(f"FAIL: Connection error: {data}", flush=True)


@sio.event
def disconnect():
    with lock:
        counts["disconnect"] += 1

    print(">>> WebSocket disconnected", flush=True)


def stop_test():
    print("\n>>> 90-second test window completed", flush=True)
    test_finished.set()

    if sio.connected:
        sio.disconnect()


def print_summary():
    print("\n========== WEBSOCKET TEST SUMMARY ==========")

    for key, value in counts.items():
        print(f"{key}: {value}")

    print("============================================")


def main():
    timer = threading.Timer(TEST_DURATION, stop_test)
    timer.daemon = True
    timer.start()

    try:
        print(">>> Connecting to CoinDCX Futures WebSocket")

        sio.connect(
            URL,
            transports=["websocket"],
            wait_timeout=20
        )

        if sio.connected:
            sio.wait()

    except Exception as exc:
        with lock:
            counts["errors"] += 1

        print(f"FAIL: WebSocket exception: {exc}", flush=True)

    finally:
        timer.cancel()

        if sio.connected:
            sio.disconnect()

        print_summary()

    if (
        counts["connected"] < 1
        or counts["trade"] < 1
        or counts["candlestick"] < 1
    ):
        print("FAIL: WebSocket validation failed")
        sys.exit(1)

    print("PASS: WebSocket trade and candle events verified")
    sys.exit(0)


if __name__ == "__main__":
    main()
