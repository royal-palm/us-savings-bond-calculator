# U.S. Savings Bond Calculator

This Python command-line tool values a CSV inventory of U.S. savings bonds using the TreasuryDirect Savings Bond Calculator. It prints portfolio totals and writes a new CSV with details for each bond.

## Setup

You’ll need Python 3 and an internet connection to TreasuryDirect. Run the commands for your shell from the project directory.

### macOS and Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install requests python-dateutil
```

### Windows PowerShell

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install requests python-dateutil
```

## Inventory CSV format

Save this example as `bonds.csv`, or use it as a template for your inventory.

```csv
Serial #,Series,Denom,IssueDate
,EE,100,07/1993
,I,100,05/2023
```

Start with a header and add one row per bond. The script skips the header and reads the first four fields in this order.

| Column | Field | Format |
| --- | --- | --- |
| 1 | `Serial #` | Optional. Start with a letter or digit and use letters, digits, spaces, underscores, or hyphens. To leave it empty, start the row with a comma. |
| 2 | `Series` | Series code printed on the bond, such as `EE` or `I`. |
| 3 | `Denom` | Face denomination in dollars, such as `100`. Omit the dollar sign and thousands separators. |
| 4 | `IssueDate` | Issue month and year in `MM/YYYY` format, such as `07/1993`. |

Each bond row needs all four fields, including the empty serial number field when omitted. You can include additional columns after `IssueDate`. The script ignores them, so you can reuse a generated CSV as input.

> [!NOTE]
> **Bond serial numbers stay on your device.** The script copies them into the output CSV and sends blank serial number fields to TreasuryDirect. The request includes the series, denomination, issue date, and valuation month.

## Run

> [!WARNING]
> **Avoid running the calculator repeatedly in quick succession.** Each run sends a request to TreasuryDirect. The U.S. Treasury may treat a burst of requests as abusive traffic or a potential denial-of-service attempt. Space out your runs and avoid rapid automated retries.

Use this command format to value an inventory for a specific month.

```text
python calculate-savings-bonds.py <savings_bonds_inventory_csv> mm/yyyy
```

```sh
python calculate-savings-bonds.py bonds.csv 06/2023
```

The second argument is the **valuation month** in `MM/YYYY` format. The command-line help calls it `maturity_date`. If you omit it, the script uses the current month.

```sh
python calculate-savings-bonds.py bonds.csv
```

The dated example writes `bonds062023.csv` beside the input file. A successful rerun for the same input and month overwrites that file.

If TreasuryDirect reports that the valuation month is outside its supported range, rerun the command with a month in the range shown in the error.

## Example output

### Terminal

The two-bond example prints a total value of **$263.56** for June 2023. The record count includes the header row.

```text
Computing savings bonds values through 06/2023
Number of records in file: 3
Redemption values for date: 06/2023
Issue Price Total: $150.00
Interest Total: $113.56
Value Total: $263.56
YTD Interest: $3.20
Wrote csv file bonds062023.csv with data
```

### Generated CSV

In this preview of `bonds062023.csv`, whitespace-only fields appear empty.

```csv
Serial #,Series,Denom,IssueDate,NextAccrual,FinalMaturity,IssuePrice,Interest,InterestRate,Value,Note
,EE,100,07/1993,07/2023,07/2023,50.00,113.56,4.00,163.56,
,I,100,05/2023,09/2023,05/2053,100.00,0.00,4.30,100.00,NE
```
