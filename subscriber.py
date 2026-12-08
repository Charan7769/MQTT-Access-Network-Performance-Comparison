import json
import time
import csv
import os
import paho.mqtt.client as mqtt

# ==========================================
# MQTT SETTINGS
# ==========================================

BROKER = "127.0.0.1"
PORT = 1883

REQUEST_TOPIC = "edge/network/request"
RESPONSE_TOPIC = "edge/network/response"

# ==========================================
# EXPERIMENT SETTINGS
# ==========================================

TOTAL_MESSAGES = 120
MESSAGE_INTERVAL = 1.0

RESULTS_FOLDER = "results"
OUTPUT_FILE = os.path.join(
    RESULTS_FOLDER,
    "hotspot_rtt_results.csv"
)

# ==========================================
# TEST DATA
# ==========================================

send_times = {}
results = []

responses_received = 0


# ==========================================
# MQTT CONNECT
# ==========================================

def on_connect(client, userdata, flags, reason_code, properties):

    if reason_code == 0:

        print("Connected to MQTT broker.")

        result = client.subscribe(
            RESPONSE_TOPIC,
            qos=0
        )

        if result[0] == mqtt.MQTT_ERR_SUCCESS:

            print(
                f"Subscribed to: {RESPONSE_TOPIC}"
            )

        else:

            print("Subscription failed.")

        print()
        print("=" * 55)
        print("MQTT WIFI RTT TEST CONTROLLER")
        print("=" * 55)
        print()
        print(f"Messages: {TOTAL_MESSAGES}")
        print(f"Interval: {MESSAGE_INTERVAL} second")
        print()
        print("Phone automatic reply should be enabled.")
        print()


    else:

        print(
            f"MQTT connection failed: {reason_code}"
        )


# ==========================================
# RECEIVE RESPONSE
# ==========================================

def on_message(client, userdata, message):

    global responses_received

    try:

        data = json.loads(
            message.payload.decode()
        )

        sequence = data.get("sequence")

        if sequence not in send_times:

            print(
                f"Received unknown response: {sequence}"
            )

            return

        receive_time = time.perf_counter()

        send_time = send_times[sequence]

        rtt_ms = (
            receive_time - send_time
        ) * 1000

        responses_received += 1

        results.append({
            "sequence": sequence,
            "rtt_ms": rtt_ms,
            "status": "received"
        })

        print(
            f"Response {sequence:03d} | "
            f"RTT = {rtt_ms:.3f} ms"
        )

    except Exception as e:

        print(
            f"Error processing response: {e}"
        )


# ==========================================
# SAVE RESULTS
# ==========================================

def save_results():

    os.makedirs(
        RESULTS_FOLDER,
        exist_ok=True
    )

    received_sequences = {
        item["sequence"]
        for item in results
    }

    all_results = []

    for sequence in range(
        1,
        TOTAL_MESSAGES + 1
    ):

        matching = [
            item
            for item in results
            if item["sequence"] == sequence
        ]

        if matching:

            all_results.append(
                matching[0]
            )

        else:

            all_results.append({
                "sequence": sequence,
                "rtt_ms": "",
                "status": "lost"
            })

    with open(
        OUTPUT_FILE,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=[
                "sequence",
                "rtt_ms",
                "status"
            ]
        )

        writer.writeheader()
        writer.writerows(all_results)

    received = len(received_sequences)

    lost = TOTAL_MESSAGES - received

    loss_percentage = (
        lost / TOTAL_MESSAGES
    ) * 100

    latencies = [
        item["rtt_ms"]
        for item in results
    ]

    print()
    print("=" * 55)
    print("EXPERIMENT COMPLETED")
    print("=" * 55)

    print(
        f"Messages sent    : {TOTAL_MESSAGES}"
    )

    print(
        f"Responses received: {received}"
    )

    print(
        f"Messages lost    : {lost}"
    )

    print(
        f"Message loss     : {loss_percentage:.2f}%"
    )

    if latencies:

        average_rtt = (
            sum(latencies)
            / len(latencies)
        )

        minimum_rtt = min(latencies)
        maximum_rtt = max(latencies)

        print(
            f"Average RTT      : {average_rtt:.3f} ms"
        )

        print(
            f"Minimum RTT      : {minimum_rtt:.3f} ms"
        )

        print(
            f"Maximum RTT      : {maximum_rtt:.3f} ms"
        )

    print()
    print(
        f"Results saved to: {OUTPUT_FILE}"
    )


# ==========================================
# RUN EXPERIMENT
# ==========================================

def run_experiment(client):

    print()
    print("Starting Wi-Fi RTT experiment...")
    print("Please do not change the network.")
    print()

    # Give the phone a moment to be ready
    time.sleep(3)

    for sequence in range(
        1,
        TOTAL_MESSAGES + 1
    ):

        payload = json.dumps({
            "sequence": sequence
        })

        send_times[sequence] = (
            time.perf_counter()
        )

        result = client.publish(
            REQUEST_TOPIC,
            payload,
            qos=0
        )

        if result.rc == mqtt.MQTT_ERR_SUCCESS:

            print(
                f"Sent request {sequence:03d}"
            )

        else:

            print(
                f"Failed to send request "
                f"{sequence:03d}"
            )

        time.sleep(
            MESSAGE_INTERVAL
        )


# ==========================================
# MAIN
# ==========================================

def main():

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id="wifi-rtt-controller"
    )

    client.on_connect = on_connect
    client.on_message = on_message

    try:

        client.connect(
            BROKER,
            PORT,
            60
        )

    except Exception as e:

        print(
            f"Could not connect to MQTT broker: {e}"
        )

        return

    client.loop_start()

    try:

        # Wait for MQTT connection/subscription
        time.sleep(2)

        run_experiment(client)

        # Allow final responses to arrive
        print()
        print(
            "Waiting for remaining responses..."
        )

        time.sleep(5)

    except KeyboardInterrupt:

        print()
        print("Experiment stopped by user.")

    finally:

        client.loop_stop()
        client.disconnect()

    save_results()


if __name__ == "__main__":
    main()