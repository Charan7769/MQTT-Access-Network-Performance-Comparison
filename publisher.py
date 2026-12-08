import json
import time
import os
import threading
import paho.mqtt.client as mqtt

# ==============================
# MQTT Configuration
# ==============================

BROKER = "127.0.0.1"
PORT = 1883
TOPIC = "edge/network/latency"

# Experiment settings
DURATION_SECONDS = 120
MESSAGE_INTERVAL = 1
METADATA_FILE = os.path.join("results", "experiment_metadata.json")

connection_ready = threading.Event()
connection_succeeded = False


def on_connect(client, userdata, flags, reason_code, properties):
    global connection_succeeded

    if reason_code == 0:
        print("Connected to MQTT broker.")
        connection_succeeded = True
    else:
        print(f"MQTT connection failed. Reason code: {reason_code}")

    connection_ready.set()


def save_experiment_metadata(total_sent):
    os.makedirs("results", exist_ok=True)

    metadata = {
        "status": "completed",
        "total_messages_sent": total_sent
    }

    with open(METADATA_FILE, "w", encoding="utf-8") as file:
        json.dump(metadata, file, indent=2)


def main():
    os.makedirs("results", exist_ok=True)
    if os.path.exists(METADATA_FILE):
        os.remove(METADATA_FILE)

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"latency-publisher-{os.getpid()}"
    )
    client.on_connect = on_connect

    print("Connecting to MQTT broker...")

    try:
        client.connect(BROKER, PORT, 60)
    except Exception as e:
        print(f"Could not connect to MQTT broker: {e}")
        return

    client.loop_start()

    if not connection_ready.wait(timeout=5) or not connection_succeeded:
        print("MQTT connection was not confirmed within 5 seconds.")
        client.loop_stop()
        client.disconnect()
        return

    print(f"Publishing to: {TOPIC}")
    print(f"Duration: {DURATION_SECONDS} seconds")
    print(f"Interval: {MESSAGE_INTERVAL} second")
    print("-" * 50)

    start_time = time.time()
    sequence = 1
    total_sent = 0

    try:
        while time.time() - start_time < DURATION_SECONDS:

            send_timestamp = time.time()

            message = {
                "sequence": sequence,
                "send_timestamp": send_timestamp
            }

            payload = json.dumps(message)

            result = client.publish(TOPIC, payload)

            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                total_sent += 1
                print(
                    f"Sent message {sequence} | "
                    f"timestamp={send_timestamp:.6f}"
                )
            else:
                print(
                    f"Failed to send message {sequence} | "
                    f"error={result.rc}"
                )

            sequence += 1

            time.sleep(MESSAGE_INTERVAL)

    except KeyboardInterrupt:
        print("\nPublisher stopped by user.")

    finally:
        client.loop_stop()
        client.disconnect()

        save_experiment_metadata(total_sent)

    print("-" * 50)
    print("Publisher experiment completed.")
    print(f"Messages sent: {total_sent}")
    print(f"Send metadata saved to: {METADATA_FILE}")


if __name__ == "__main__":
    main()