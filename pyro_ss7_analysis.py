"""
Pyro Internship Assignment — Part D, Questions 13 and 14
Reads ota_report_sample.csv, prints delivery slot statistics, saves ota_slots.png,
and provides TBCD encode/decode functions.

Run:
    python pyro_ss7_analysis.py
or:
    python pyro_ss7_analysis.py path/to/ota_report_sample.csv
Dependency for chart:
    pip install matplotlib
"""
import csv
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # allows chart generation without a display
import matplotlib.pyplot as plt

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
SLOTS = [
    ("0-5 min", 0, 300),
    ("5-10 min", 300, 600),
    ("10-15 min", 600, 900),
    ("15-60 min", 900, 3600),
    ("over 60 min", 3600, None),
]


def parse_time(value):
    """Return a datetime or None when the CSV field is blank."""
    if value is None or not value.strip():
        return None
    return datetime.strptime(value.strip(), TIME_FORMAT)


def get_slot(seconds):
    """Use half-open intervals: 0-5 means 0 <= time < 5 minutes."""
    for label, lower, upper in SLOTS:
        if seconds >= lower and (upper is None or seconds < upper):
            return label
    return None


def load_records(csv_file):
    """Read CSV rows and group records by TIMSI."""
    grouped = defaultdict(list)
    with open(csv_file, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {"TIMSI", "MSG_SEQ", "CDT", "MDT", "DLR_STATUS"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise ValueError("CSV must contain TIMSI, MSG_SEQ, CDT, MDT and DLR_STATUS columns.")

        for line_number, row in enumerate(reader, start=2):
            try:
                timsi = (row.get("TIMSI") or "").strip()
                status = (row.get("DLR_STATUS") or "").strip().upper()
                if not timsi:
                    raise ValueError("TIMSI is blank")
                cdt = parse_time(row.get("CDT"))
                mdt = parse_time(row.get("MDT"))
                if cdt is None:
                    raise ValueError("CDT is blank")
                if status not in {"DELIVERED", "FAILED"}:
                    raise ValueError("DLR_STATUS must be DELIVERED or FAILED")
                grouped[timsi].append({
                    "cdt": cdt,
                    "mdt": mdt,
                    "status": status,
                })
            except (ValueError, TypeError) as exc:
                print(f"Skipping invalid CSV row {line_number}: {exc}", file=sys.stderr)
    return grouped


def calculate_timsi_durations(grouped):
    """
    Calculate from the earliest CDT to the latest non-NULL MDT per TIMSI.
    A TIMSI is counted as delivered only if it has a DELIVERED row and an MDT.
    """
    results = []
    never_delivered = []
    for timsi, messages in sorted(grouped.items()):
        first_cdt = min(message["cdt"] for message in messages)
        mdts = [message["mdt"] for message in messages if message["mdt"] is not None]
        last_mdt = max(mdts) if mdts else None
        has_delivery = any(message["status"] == "DELIVERED" for message in messages)

        if not has_delivery or last_mdt is None:
            never_delivered.append(timsi)
            continue

        seconds = int((last_mdt - first_cdt).total_seconds())
        if seconds < 0:
            print(f"Warning: negative duration for TIMSI {timsi}; check source timestamps.",
                  file=sys.stderr)
            continue
        results.append({"TIMSI": timsi, "seconds": seconds, "minutes": seconds / 60.0})
    return results, never_delivered


def make_slot_table(deliveries):
    """Return counts, percentages and cumulative percentages for delivered TIMSIs."""
    counts = {label: 0 for label, _, _ in SLOTS}
    for item in deliveries:
        label = get_slot(item["seconds"])
        if label is not None:
            counts[label] += 1

    total = sum(counts.values())
    table = []
    cumulative = 0.0
    for label, _, _ in SLOTS:
        count = counts[label]
        percentage = (count * 100.0 / total) if total else 0.0
        cumulative += percentage
        table.append({
            "slot": label,
            "count": count,
            "percentage": percentage,
            "cumulative": cumulative,
        })
    return table


def print_results(deliveries, never_delivered, slot_table):
    print("\nDelivery time by TIMSI (first CDT to last MDT)")
    print(f"{'TIMSI':<18} {'Seconds':>8} {'Minutes':>10}")
    for item in deliveries:
        print(f"{item['TIMSI']:<18} {item['seconds']:>8} {item['minutes']:>10.2f}")

    print("\nSlot table (percentages use successfully delivered TIMSIs as denominator)")
    print(f"{'Slot':<14} {'TIMSIs':>7} {'Percentage':>12} {'Cumulative %':>14}")
    for row in slot_table:
        print(f"{row['slot']:<14} {row['count']:>7} "
              f"{row['percentage']:>11.2f}% {row['cumulative']:>13.2f}%")

    print("\nNever delivered:")
    if never_delivered:
        for timsi in never_delivered:
            print(f"- {timsi}")
    else:
        print("- None")


def save_chart(slot_table, output_path):
    """Save the slot percentages as a PNG bar chart."""
    labels = [row["slot"] for row in slot_table]
    percentages = [row["percentage"] for row in slot_table]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    bars = ax.bar(labels, percentages)
    ax.set_title("OTA Delivery Time by Slot")
    ax.set_xlabel("Delivery time slot")
    ax.set_ylabel("Share of delivered TIMSIs (%)")
    ax.set_ylim(0, max(10, max(percentages, default=0) * 1.2))
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.bar_label(bars, fmt="%.2f%%", padding=3)
    fig.tight_layout()
    fig.savefig(output_path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def decode_tbcd(hex_string):
    """
    Decode TBCD: each byte stores the low nibble first, then the high nibble.
    Hex may contain spaces. F is accepted only as the final high-nibble filler.
    """
    compact = "".join(hex_string.split()).upper()
    if not compact or len(compact) % 2:
        raise ValueError("TBCD hex must contain a non-empty, even number of hex characters.")

    digits = []
    for index in range(0, len(compact), 2):
        byte = int(compact[index:index + 2], 16)
        low = byte & 0x0F
        high = (byte >> 4) & 0x0F

        if low > 9:
            raise ValueError(f"Invalid TBCD digit nibble: {low:X}")
        digits.append(str(low))

        if high == 0xF:
            if index != len(compact) - 2:
                raise ValueError("F filler is allowed only in the final high nibble.")
            continue
        if high > 9:
            raise ValueError(f"Invalid TBCD digit nibble: {high:X}")
        digits.append(str(high))
    return "".join(digits)


def encode_tbcd(digits):
    """Encode decimal digits to TBCD hex, adding F as the final filler if needed."""
    digits = str(digits).strip()
    if not digits or not digits.isdigit():
        raise ValueError("TBCD input must contain decimal digits only.")

    encoded = []
    for index in range(0, len(digits), 2):
        low_digit = digits[index]
        high_digit = digits[index + 1] if index + 1 < len(digits) else "F"
        # TBCD stores the first digit in the low nibble and the next in the high nibble.
        encoded.append(f"{int(high_digit, 16) << 4 | int(low_digit):02X}")
    return " ".join(encoded)


def main():
    default_csv = Path(__file__).with_name("ota_report_sample.csv")
    csv_file = Path(sys.argv[1]) if len(sys.argv) > 1 else default_csv
    if not csv_file.exists():
        raise SystemExit(
            f"CSV file not found: {csv_file}\n"
            "Put ota_report_sample.csv beside this script or pass its path as an argument."
        )

    grouped = load_records(csv_file)
    deliveries, never_delivered = calculate_timsi_durations(grouped)
    slot_table = make_slot_table(deliveries)
    print_results(deliveries, never_delivered, slot_table)

    chart_path = Path.cwd() / "ota_slots.png"
    save_chart(slot_table, chart_path)
    print(f"\nChart saved to: {chart_path.resolve()}")

    sample_hex = "00 01 01 21 43 65 87 F9"
    decoded = decode_tbcd(sample_hex)
    encoded = encode_tbcd("001010123456789")
    print("\nTBCD check")
    print(f'decode_tbcd("{sample_hex}") -> "{decoded}"')
    print(f'encode_tbcd("001010123456789") -> "{encoded}"')


if __name__ == "__main__":
    main()
