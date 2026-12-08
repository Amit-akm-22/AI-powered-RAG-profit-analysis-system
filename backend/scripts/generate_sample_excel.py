"""Generates a valid 2025 profit_data.xlsx workbook matching the exact specification."""

import argparse
from datetime import date, timedelta
from pathlib import Path

import openpyxl


def create_profit_workbook(output_path: Path, *, days: int = 365, year: int = 2025) -> Path:
    """Create profit_data.xlsx with worksheet 'Profit Records' and exact 8 columns."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Profit Records"

    headers = [
        "Record ID",
        "Date",
        "Day",
        "Month",
        "Month Number",
        "Profit",
        "Currency",
        "Category",
    ]
    ws.append(headers)

    start = date(year, 1, 1)
    for idx in range(days):
        current = start + timedelta(days=idx)
        ws.append(
            [
                f"PROFIT-{idx + 1:03d}",
                current.isoformat(),
                current.strftime("%A"),
                current.strftime("%B"),
                current.month,
                idx + 1,
                "INR",
                "Sales",
            ]
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    wb.close()
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate valid 2025 profit_data.xlsx sample workbook.")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data" / "sample_profit_data.xlsx",
        help="Destination path for generated Excel workbook.",
    )
    args = parser.parse_args()
    created = create_profit_workbook(args.output)
    print(f"Created valid Excel workbook at: {created}")


if __name__ == "__main__":
    main()
