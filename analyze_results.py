import os
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BASE_DIR / "results"
GRAPHS_DIR = RESULTS_DIR / "graphs"

INPUT_FILES = {
    "Wi-Fi": RESULTS_DIR / "wifi_rtt_results.csv",
    "Mobile Hotspot": RESULTS_DIR / "hotspot_rtt_results.csv",
}
REQUIRED_COLUMNS = {"sequence", "rtt_ms", "status"}


def load_csv(path):
    """Load one experiment CSV and fail clearly when it is unavailable."""
    if not path.exists():
        raise FileNotFoundError(f"Required input file is missing: {path}")
    if path.stat().st_size == 0:
        raise ValueError(f"Input file is empty: {path}")

    try:
        data = pd.read_csv(path)
    except Exception as error:
        raise ValueError(f"Could not read CSV file {path}: {error}") from error

    if data.empty:
        raise ValueError(f"Input CSV contains no rows: {path}")
    return data


def validate_data(data, network):
    """Validate schema, statuses, sequence values, and RTT observations."""
    missing_columns = REQUIRED_COLUMNS - set(data.columns)
    if missing_columns:
        raise ValueError(
            f"{network} CSV is missing required columns: "
            f"{', '.join(sorted(missing_columns))}"
        )

    data = data.copy()
    data["status"] = data["status"].astype("string").str.strip().str.lower()
    invalid_statuses = sorted(set(data["status"].dropna()) - {"received", "lost"})
    if invalid_statuses:
        raise ValueError(
            f"{network} CSV contains invalid status values: {invalid_statuses}"
        )

    data["sequence"] = pd.to_numeric(data["sequence"], errors="coerce")
    if data["sequence"].isna().any() or (data["sequence"] % 1 != 0).any():
        raise ValueError(f"{network} CSV contains invalid sequence numbers.")
    data["sequence"] = data["sequence"].astype(int)
    if (data["sequence"] <= 0).any():
        raise ValueError(f"{network} CSV contains non-positive sequence numbers.")
    if data["sequence"].duplicated().any():
        raise ValueError(f"{network} CSV contains duplicate sequence numbers.")

    data["rtt_ms"] = pd.to_numeric(data["rtt_ms"], errors="coerce")
    received = data["status"] == "received"
    if data.loc[received, "rtt_ms"].isna().any():
        raise ValueError(
            f"{network} CSV contains received rows with invalid RTT values."
        )
    if (data.loc[received, "rtt_ms"] < 0).any():
        raise ValueError(f"{network} CSV contains negative received RTT values.")
    if data.loc[data["status"] == "lost", "rtt_ms"].notna().any():
        raise ValueError(
            f"{network} CSV contains RTT values for rows marked as lost."
        )

    expected_sequences = set(range(1, len(data) + 1))
    actual_sequences = set(data["sequence"])
    missing_sequences = sorted(expected_sequences - actual_sequences)
    if missing_sequences:
        raise ValueError(
            f"{network} CSV has missing sequence rows: {missing_sequences}"
        )

    return data.sort_values("sequence").reset_index(drop=True)


def calculate_statistics(data):
    """Calculate statistics using only rows marked as received."""
    valid_rtt = data.loc[data["status"] == "received", "rtt_ms"].dropna()
    total = len(data)
    received = len(valid_rtt)
    lost = int((data["status"] == "lost").sum())

    if received == 0:
        raise ValueError("An experiment contains no valid received RTT observations.")

    return {
        "Total Messages": total,
        "Received": received,
        "Lost": lost,
        "Loss (%)": (lost / total) * 100,
        "Average RTT (ms)": valid_rtt.mean(),
        "Minimum RTT (ms)": valid_rtt.min(),
        "Maximum RTT (ms)": valid_rtt.max(),
        "Median RTT (ms)": valid_rtt.median(),
        "Std Dev (ms)": valid_rtt.std(ddof=1) if received > 1 else 0.0,
        "95th Percentile RTT (ms)": np.percentile(valid_rtt, 95),
    }


def save_figure(fig, stem):
    fig.tight_layout()
    fig.savefig(GRAPHS_DIR / f"{stem}.png", dpi=300, bbox_inches="tight")
    fig.savefig(GRAPHS_DIR / f"{stem}.svg", format="svg", bbox_inches="tight")
    plt.close(fig)


def add_bar_labels(ax, bars, values, decimals=3, suffix=""):
    for bar, value in zip(bars, values):
        ax.annotate(
            f"{value:.{decimals}f}{suffix}",
            xy=(bar.get_x() + bar.get_width() / 2, bar.get_height()),
            xytext=(0, 4),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=9,
        )


def create_average_rtt_chart(stats):
    networks = list(stats)
    values = [stats[network]["Average RTT (ms)"] for network in networks]
    fig, ax = plt.subplots(figsize=(8, 5))
    bars = ax.bar(networks, values)
    add_bar_labels(ax, bars, values)
    ax.set_title("Average MQTT RTT: Wi-Fi vs Mobile Hotspot")
    ax.set_xlabel("Network Type")
    ax.set_ylabel("Average RTT (ms)")
    ax.grid(axis="y", alpha=0.3)
    save_figure(fig, "average_rtt_comparison")


def create_rtt_statistics_chart(stats):
    networks = list(stats)
    metrics = [
        "Average RTT (ms)",
        "Minimum RTT (ms)",
        "Maximum RTT (ms)",
        "Median RTT (ms)",
    ]
    labels = ["Average", "Minimum", "Maximum", "Median"]
    x = np.arange(len(networks))
    width = 0.19
    fig, ax = plt.subplots(figsize=(10, 6))
    for index, (metric, label) in enumerate(zip(metrics, labels)):
        values = [stats[network][metric] for network in networks]
        bars = ax.bar(x + (index - 1.5) * width, values, width, label=label)
        add_bar_labels(ax, bars, values, decimals=1)
    ax.set_title("MQTT RTT Statistical Comparison")
    ax.set_xlabel("Network Type")
    ax.set_ylabel("RTT (ms)")
    ax.set_xticks(x, networks)
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    save_figure(fig, "rtt_statistics_comparison")


def create_message_loss_chart(stats):
    networks = list(stats)
    values = [stats[network]["Loss (%)"] for network in networks]
    fig, ax = plt.subplots(figsize=(8, 5))
    bars = ax.bar(networks, values)
    add_bar_labels(ax, bars, values, decimals=2, suffix="%")
    ax.set_title("MQTT Message Loss Comparison")
    ax.set_xlabel("Network Type")
    ax.set_ylabel("Message Loss (%)")
    ax.set_ylim(0, max(max(values) * 1.25, 1))
    ax.grid(axis="y", alpha=0.3)
    save_figure(fig, "message_loss_comparison")


def create_rtt_variation_chart(data_by_network):
    fig, ax = plt.subplots(figsize=(11, 6))
    for network, data in data_by_network.items():
        received = data[data["status"] == "received"]
        ax.plot(
            received["sequence"],
            received["rtt_ms"],
            marker="o",
            markersize=2.5,
            linewidth=1,
            label=network,
        )
    ax.set_title("MQTT RTT Variation Across 120 Messages")
    ax.set_xlabel("Message Sequence")
    ax.set_ylabel("MQTT RTT (ms)")
    ax.set_xlim(1, 120)
    ax.set_xticks(range(1, 121, 10))
    ax.legend()
    ax.grid(alpha=0.3)
    save_figure(fig, "rtt_variation_120_messages")


def create_rtt_distribution_chart(data_by_network):
    values = [
        data.loc[data["status"] == "received", "rtt_ms"].to_numpy()
        for data in data_by_network.values()
    ]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.boxplot(values, labels=list(data_by_network), showmeans=True)
    ax.set_title("MQTT RTT Distribution Comparison")
    ax.set_ylabel("RTT (ms)")
    ax.grid(axis="y", alpha=0.3)
    save_figure(fig, "rtt_distribution_comparison")


def create_summary_table(stats):
    summary = pd.DataFrame.from_dict(stats, orient="index")
    summary.index.name = "Network"
    summary = summary.reset_index()
    summary.to_csv(GRAPHS_DIR / "mqtt_network_summary.csv", index=False)
    print("\nSummary table:")
    print(summary.to_string(index=False, float_format=lambda value: f"{value:.3f}"))
    return summary


def lower_measured(stats, metric):
    networks = list(stats)
    values = [stats[network][metric] for network in networks]
    if values[0] == values[1]:
        return "both networks had the same measured value"
    return f"{networks[int(values[1] < values[0])]} had the lower measured value"


def create_text_summary(stats):
    wifi = stats["Wi-Fi"]
    hotspot = stats["Mobile Hotspot"]
    average_difference = wifi["Average RTT (ms)"] - hotspot["Average RTT (ms)"]
    average_percentage = abs(average_difference) / min(
        wifi["Average RTT (ms)"], hotspot["Average RTT (ms)"]
    ) * 100

    lower_average = "Wi-Fi" if average_difference < 0 else "Mobile Hotspot"
    higher_average = "Mobile Hotspot" if lower_average == "Wi-Fi" else "Wi-Fi"
    loss_statement = (
        "Both networks achieved 0% message loss in this 120-message experiment."
        if wifi["Loss (%)"] == 0 and hotspot["Loss (%)"] == 0
        else f"Measured message loss was {wifi['Loss (%)']:.2f}% for Wi-Fi and "
        f"{hotspot['Loss (%)']:.2f}% for Mobile Hotspot."
    )

    lines = [
        "MQTT Access-Network Experiment Summary",
        "========================================",
        "",
        "1. Experiment overview",
        "This case study compared application-level MQTT Round-Trip Time (RTT) "
        "over Wi-Fi and Mobile Hotspot using the Windows laptop as the MQTT broker "
        "and edge gateway. Each experiment contained 120 request/response "
        "sequences.",
        "",
        "2. Wi-Fi results",
        f"Total messages: {wifi['Total Messages']}",
        f"Received: {wifi['Received']}",
        f"Lost: {wifi['Lost']}",
        f"Message loss: {wifi['Loss (%)']:.2f}%",
        f"Average RTT: {wifi['Average RTT (ms)']:.3f} ms",
        f"Minimum RTT: {wifi['Minimum RTT (ms)']:.3f} ms",
        f"Maximum RTT: {wifi['Maximum RTT (ms)']:.3f} ms",
        f"Median RTT: {wifi['Median RTT (ms)']:.3f} ms",
        f"Standard deviation: {wifi['Std Dev (ms)']:.3f} ms",
        f"95th percentile RTT: {wifi['95th Percentile RTT (ms)']:.3f} ms",
        "",
        "3. Mobile Hotspot results",
        f"Total messages: {hotspot['Total Messages']}",
        f"Received: {hotspot['Received']}",
        f"Lost: {hotspot['Lost']}",
        f"Message loss: {hotspot['Loss (%)']:.2f}%",
        f"Average RTT: {hotspot['Average RTT (ms)']:.3f} ms",
        f"Minimum RTT: {hotspot['Minimum RTT (ms)']:.3f} ms",
        f"Maximum RTT: {hotspot['Maximum RTT (ms)']:.3f} ms",
        f"Median RTT: {hotspot['Median RTT (ms)']:.3f} ms",
        f"Standard deviation: {hotspot['Std Dev (ms)']:.3f} ms",
        f"95th percentile RTT: {hotspot['95th Percentile RTT (ms)']:.3f} ms",
        "",
        "4. Comparison",
        f"Under the conditions of this experiment, the measured average MQTT RTT "
        f"for {lower_average} was lower than {higher_average} by "
        f"{abs(average_difference):.3f} ms ({average_percentage:.2f}% relative to "
        f"the lower measured average).",
        f"The measured average RTT difference was {average_difference:.3f} ms "
        "(Wi-Fi minus Mobile Hotspot).",
        f"Minimum RTT difference was "
        f"{wifi['Minimum RTT (ms)'] - hotspot['Minimum RTT (ms)']:.3f} ms "
        "(Wi-Fi minus Mobile Hotspot).",
        f"Maximum RTT difference was "
        f"{wifi['Maximum RTT (ms)'] - hotspot['Maximum RTT (ms)']:.3f} ms "
        "(Wi-Fi minus Mobile Hotspot).",
        f"Median RTT difference was "
        f"{wifi['Median RTT (ms)'] - hotspot['Median RTT (ms)']:.3f} ms "
        "(Wi-Fi minus Mobile Hotspot).",
        f"Standard deviation difference was "
        f"{wifi['Std Dev (ms)'] - hotspot['Std Dev (ms)']:.3f} ms "
        "(Wi-Fi minus Mobile Hotspot).",
        f"95th percentile difference was "
        f"{wifi['95th Percentile RTT (ms)'] - hotspot['95th Percentile RTT (ms)']:.3f} ms "
        "(Wi-Fi minus Mobile Hotspot).",
        f"Under the conditions of this experiment, {lower_measured(stats, 'Maximum RTT (ms)')} "
        "for maximum RTT.",
        f"Under the conditions of this experiment, {lower_measured(stats, 'Std Dev (ms)')} "
        "for standard deviation.",
        f"Under the conditions of this experiment, {lower_measured(stats, '95th Percentile RTT (ms)')} "
        "for the 95th percentile RTT.",
        loss_statement,
        "",
        "5. Methodology note",
        "RTT is application-level MQTT Round-Trip Time measured with "
        "time.perf_counter(). It represents the request path from the laptop to "
        "the MQTT broker, to the phone, and back through the broker to the laptop, "
        "and may include MQTT and application processing time. It is not pure "
        "one-way network latency. These observations apply only to the hardware, "
        "location, network conditions, and test period used in this experiment; "
        "they do not establish that Wi-Fi or Mobile Hotspot is universally faster.",
    ]
    (GRAPHS_DIR / "experiment_summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def create_combined_report_figure(data_by_network, stats):
    networks = list(stats)
    fig, axes = plt.subplots(2, 2, figsize=(15, 10))

    average_values = [stats[network]["Average RTT (ms)"] for network in networks]
    bars = axes[0, 0].bar(networks, average_values)
    add_bar_labels(axes[0, 0], bars, average_values)
    axes[0, 0].set_title("A. Average RTT")
    axes[0, 0].set_ylabel("RTT (ms)")
    axes[0, 0].grid(axis="y", alpha=0.3)

    metrics = ["Average RTT (ms)", "Minimum RTT (ms)", "Maximum RTT (ms)", "Median RTT (ms)"]
    labels = ["Average", "Minimum", "Maximum", "Median"]
    x = np.arange(len(networks))
    width = 0.19
    for index, (metric, label) in enumerate(zip(metrics, labels)):
        values = [stats[network][metric] for network in networks]
        bars = axes[0, 1].bar(x + (index - 1.5) * width, values, width, label=label)
        add_bar_labels(axes[0, 1], bars, values, decimals=1)
    axes[0, 1].set_title("B. RTT Statistics")
    axes[0, 1].set_ylabel("RTT (ms)")
    axes[0, 1].set_xticks(x, networks)
    axes[0, 1].legend(fontsize=8)
    axes[0, 1].grid(axis="y", alpha=0.3)

    loss_values = [stats[network]["Loss (%)"] for network in networks]
    bars = axes[1, 0].bar(networks, loss_values)
    add_bar_labels(axes[1, 0], bars, loss_values, decimals=2, suffix="%")
    axes[1, 0].set_title("C. Message Loss")
    axes[1, 0].set_ylabel("Message Loss (%)")
    axes[1, 0].set_ylim(0, max(max(loss_values) * 1.25, 1))
    axes[1, 0].grid(axis="y", alpha=0.3)

    for network, data in data_by_network.items():
        received = data[data["status"] == "received"]
        axes[1, 1].plot(received["sequence"], received["rtt_ms"], linewidth=1, label=network)
    axes[1, 1].set_title("D. RTT Variation")
    axes[1, 1].set_xlabel("Message Sequence")
    axes[1, 1].set_ylabel("RTT (ms)")
    axes[1, 1].set_xlim(1, 120)
    axes[1, 1].legend(fontsize=8)
    axes[1, 1].grid(alpha=0.3)

    fig.suptitle("MQTT Network Experiment Comparison", fontsize=16)
    save_figure(fig, "mqtt_network_comparison_report")


def main():
    GRAPHS_DIR.mkdir(parents=True, exist_ok=True)
    data_by_network = {}
    stats = {}

    for network, path in INPUT_FILES.items():
        data_by_network[network] = validate_data(load_csv(path), network)
        stats[network] = calculate_statistics(data_by_network[network])

    create_average_rtt_chart(stats)
    create_rtt_statistics_chart(stats)
    create_message_loss_chart(stats)
    create_rtt_variation_chart(data_by_network)
    create_rtt_distribution_chart(data_by_network)
    create_summary_table(stats)
    create_text_summary(stats)
    create_combined_report_figure(data_by_network, stats)

    generated_files = sorted(path.name for path in GRAPHS_DIR.iterdir() if path.is_file())
    print("\n" + "=" * 60)
    print("MQTT NETWORK EXPERIMENT ANALYSIS COMPLETE")
    print("=" * 60)
    print("\nInput files:")
    print("- results/wifi_rtt_results.csv")
    print("- results/hotspot_rtt_results.csv")
    print("\nGenerated files:")
    for filename in generated_files:
        print(f"- results/graphs/{filename}")
    print("\nFinal measured results:")
    for network, values in stats.items():
        print(f"{network}:")
        print(f"  Total messages: {values['Total Messages']}")
        print(f"  Received: {values['Received']}")
        print(f"  Lost: {values['Lost']}")
        print(f"  Loss: {values['Loss (%)']:.2f}%")
        print(f"  Average RTT: {values['Average RTT (ms)']:.3f} ms")
        print(f"  Minimum RTT: {values['Minimum RTT (ms)']:.3f} ms")
        print(f"  Maximum RTT: {values['Maximum RTT (ms)']:.3f} ms")
        print(f"  Median RTT: {values['Median RTT (ms)']:.3f} ms")
        print(f"  Standard deviation: {values['Std Dev (ms)']:.3f} ms")
        print(f"  95th percentile RTT: {values['95th Percentile RTT (ms)']:.3f} ms")
    print("\n" + "=" * 60)
    print("Run command:")
    print("cd C:\\AI-EDGE")
    print("python analyze_results.py")
    print("=" * 60)


if __name__ == "__main__":
    main()
