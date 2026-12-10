import argparse
import csv
import math
import os
import re
import tempfile
import sys
from datetime import date
from html.entities import name2codepoint
from html.parser import HTMLParser
import datetime
from dateutil.relativedelta import relativedelta

import requests

TREASURY_DIRECT_URL = "https://www.treasurydirect.gov/BC/SBCPrice"
MONTH_PATTERN = re.compile(r"(?:0[1-9]|1[0-2])/[0-9]{4}")


# See https://docs.python.org/3/library/html.parser.html
class MyHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.start_hdn = False
        self.error = False
        self.errormessage = ''
        self.errorendtag = False
        self.table = []

    def handle_starttag(self, tag, attrs):
        # print("Start tag:", tag)
        for attr in attrs:
            # print("     attr:", attr)
            if tag == "fieldset" and attr[0] == "class" and attr[1] == "hdn":
                self.start_hdn = True
            if tag == "div" and attr[0] == "class" and attr[1] == "errormessage":
                self.error = True

        if self.start_hdn and tag == "input":
            attributes = dict(attrs)
            if attributes.get("name") and attributes.get("value") is not None:
                self.table.append((attributes["name"], attributes["value"]))

    def handle_endtag(self, tag):
        # print("End tag  :", tag)
        if tag == "fieldset" and self.start_hdn:
            self.start_hdn = False
        elif tag == "div" and self.error:
            self.errorendtag = True

    def handle_data(self, data):
        # print("Data     :", data)
        if self.error and not self.errorendtag:
            self.errormessage += data

    def handle_comment(self, data):
        # print("Comment  :", data)
        pass

    def handle_entityref(self, name):
        c = chr(name2codepoint[name])
        # print("Named ent:", c)

    def handle_charref(self, name):
        if name.startswith('x'):
            c = chr(int(name[1:], 16))
        else:
            c = chr(int(name))
        # print("Num ent  :", c)

    def handle_decl(self, data):
        pass
        # print("Decl     :", data)


class SavingsBondCalculator:
    ytd_interest_sum = 0.0

    @staticmethod
    def submit_bond_totals(current_date, serial_number_list, issue_date_list, series_list,
                           denomination_list, issue_price_list, interest_list, ytd_interest_list,
                           value_list, interest_rate_list, next_accrual_date_list, maturity_date_list,
                           note_list):
        label_list = ["SerialNumList", "SeriesList", "DenominationList", "IssueDateList", "NextAccrualDateList",
                      "MaturityDateList", "IssuePriceList", "InterestList", "YTDInterestList", "InterestRateList", "ValueList", "NoteList"]
        payload = {"RedemptionDate": current_date,
                   "btnUpdate.x": "GO TO SAVINGS BOND CALCULATOR",
                   "SerialNumList": " ;" * len(serial_number_list),
                   "IssueDateList": ''.join(issue_date_list),
                   "SeriesList": ''.join(series_list),
                   "DenominationList": ''.join(denomination_list),
                   "IssuePriceList": ''.join(issue_price_list),
                   "InterestList": ''.join(interest_list),
                   "YTDInterestList": ''.join(ytd_interest_list),
                   "ValueList": ''.join(value_list),
                   "InterestRateList": ''.join(interest_rate_list),
                   "NextAccrualDateList": ''.join(next_accrual_date_list),
                   "MaturityDateList": ''.join(maturity_date_list),
                   "NoteList": ''.join(note_list),
                   "OldRedemptionDate": ''.join(maturity_date_list),  # " ;" - same as
                   "ViewPos": "1",
                   "ViewType": "Partial",
                   "Version": "6"}
        num_bonds = len(serial_number_list)
        if not num_bonds:
            raise ValueError("The inventory contains no bonds.")

        res = requests.post(TREASURY_DIRECT_URL, data=payload, timeout=(5, 30), allow_redirects=False)
        res.raise_for_status()
        if res.status_code != 200:
            raise ValueError(f"TreasuryDirect returned unexpected HTTP status {res.status_code}.")
        parser = MyHTMLParser()
        parser.feed(res.text)
        parser.close()
        if parser.error:
            raise ValueError(" ".join("".join(c for c in parser.errormessage
                                              if c.isprintable() or c.isspace()).split()))

        keyvalue = {
            name: value[:-1].split(";")
            for name, value in parser.table
            if value.endswith(";")
        }
        if any(len(keyvalue.get(label, [])) != num_bonds for label in label_list):
            raise ValueError("TreasuryDirect returned incomplete data for the inventory.")

        for label, pattern in (
            ("SeriesList", r"[A-Za-z0-9]+"),
            ("DenominationList", r"[0-9]+"),
            ("NoteList", r"[ A-Za-z0-9]*"),
        ):
            if any(not re.fullmatch(pattern, value) for value in keyvalue[label]):
                raise ValueError(f"TreasuryDirect returned an unexpected value in {label}.")

        keyvalue["SerialNumList"] = serial_number_list
        for label in ("IssuePriceList", "InterestList", "YTDInterestList", "InterestRateList", "ValueList"):
            values = [value.replace("$", "").replace("%", "").replace(",", "")
                      for value in keyvalue[label]]
            try:
                amounts = [float(value) for value in values]
            except ValueError as exc:
                raise ValueError("TreasuryDirect returned an invalid amount or rate.") from exc
            if not all(map(math.isfinite, amounts)):
                raise ValueError("TreasuryDirect returned a non-finite amount or rate.")
            keyvalue[label] = values

        ytd_interest_sum = 0.0
        rownew = []
        for i in range(0, num_bonds):
            rownew.append([])
            for j in label_list:
                if j == "YTDInterestList" :
                    ytd_interest_sum += float(keyvalue[j][i])
                elif j == "InterestRateList" and float(keyvalue[j][i]) < 0: # see negative rates on matured bonds
                    rownew[i].append('0')
                elif j == "IssueDateList" or j == "NextAccrualDateList" or j == "MaturityDateList":
                    # these lists contain dates that are the number of months since 4/1941 and need to be converted to MM/YYYY
                    months_from_4_1941 = int(keyvalue[j][i])
                    if j == "NextAccrualDateList":
                        if months_from_4_1941 == -1:
                            months_from_4_1941 = int(keyvalue["MaturityDateList"][i])
                    #epoch for US Savings bonds is May 1 1941 (e.g. Dec 2022 is 980 months)
                    end_date = datetime.date(1941, 4, 30) + relativedelta(months=months_from_4_1941)
                    # could also do this:
                    # years_from_4_1941 = int (months_from_4_1941/12)
                    # months = months_from_4_1941 - years_from_4_1941*12
                    # month = (4 + months -1) % 12 + 1
                    # year = 1941 + years_from_4_1941
                    #mmyyyy = '{:02d}/{:04d}'.format(month, year)
                    mmyyyy = '{:02d}/{:04d}'.format(end_date.month, end_date.year)
                    rownew[i].append(mmyyyy)
                else:
                    rownew[i].append(keyvalue[j][i])

        SavingsBondCalculator.ytd_interest_sum = ytd_interest_sum
        return rownew

    @staticmethod
    def read_input_csv_file_and_get_bond_info_totals(input_filepath, current_date):
        with open(input_filepath, newline="", encoding="utf-8-sig") as fp:
            csv_reader = csv.reader(fp)
            row_count = sum(1 for _ in csv_reader)
            fp.seek(0)
            print("Number of records in file: {}".format(row_count))
            next(csv_reader, None)  # skip header
            lines = SavingsBondCalculator.get_bond_information_totals(csv_reader, current_date)
        return lines

    @staticmethod
    def get_bond_information_totals(csv_reader, current_date):
        serial_number_list = []
        issue_date_list = []
        series_list = []
        denomination_list = []
        blank_list = []

        # Serial  # ,Series,Denom,IssueDate,NextAccrual,FinalMaturity,IssuePrice,Interest,InterestRate,Value,Note

        for row_number, row in enumerate(csv_reader, start=2):
            if len(row) < 4:
                raise ValueError(f"Inventory row {row_number} needs at least four fields.")
            serial_number, series, denom, issue_date = row[:4]
            if serial_number.strip() and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]*", serial_number):
                raise ValueError(f"Inventory row {row_number} has an invalid serial number.")
            if not re.fullmatch(r"[A-Za-z]+", series) or not re.fullmatch(r"[0-9]+", denom):
                raise ValueError(f"Inventory row {row_number} needs a series code and a whole-dollar denomination.")
            if not MONTH_PATTERN.fullmatch(issue_date):
                raise ValueError(f"Inventory row {row_number} needs an issue date in MM/YYYY format.")
            serial_number_list.append(serial_number if serial_number.strip() else " ")
            issue_date_list.append(issue_date + ";")
            series_list.append(series + ";")
            denomination_list.append(denom + ";")
            blank_list.append(" ;")

        table_contents = SavingsBondCalculator.submit_bond_totals(current_date, serial_number_list, issue_date_list,
                                                                  series_list, denomination_list, blank_list,
                                                                  blank_list, blank_list, blank_list, blank_list,
                                                                  blank_list, blank_list, blank_list)
        return table_contents

    @staticmethod
    def write_output_csv_file(output_filename, lines):
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", newline="", encoding="utf-8",
                dir=os.path.dirname(output_filename) or ".", delete=False,
            ) as fp:
                temporary_path = fp.name
                csv_writer = csv.writer(fp)
                csv_writer.writerow(["Serial #", "Series", "Denom", "IssueDate", "NextAccrual",
                                     "FinalMaturity", "IssuePrice", "Interest", "InterestRate", "Value", "Note"])
                csv_writer.writerows(lines)
            os.replace(temporary_path, output_filename)
            temporary_path = None
        finally:
            if temporary_path is not None:
                os.unlink(temporary_path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_file", help="A csv file")
    parser.add_argument("maturity_date", nargs='?', help="A maturity date as MM/YYYY", type=str,
                        default=str(date.today().strftime('%m/%Y')))
    args = parser.parse_args()
    input_filepath = args.csv_file
    if not input_filepath:
        sys.exit(1)
    current_date = args.maturity_date
    if not MONTH_PATTERN.fullmatch(current_date):
        parser.error("valuation month must use MM/YYYY format")
    print("Computing savings bonds values through {}".format(current_date))

    # Notelist
    # NI Not Issued
    # NE Not eligible for payment
    # P5 Includes 3 month interest penalty
    # MA Matured and not earning interest
    try:
        lines = SavingsBondCalculator.read_input_csv_file_and_get_bond_info_totals(input_filepath, current_date)
    except requests.RequestException as exc:
        parser.exit(1, f"TreasuryDirect request failed: {exc}\n")
    except (ValueError, OverflowError, OSError, csv.Error) as exc:
        parser.exit(1, f"Could not calculate bond values: {exc}\n")

    output_filename = os.path.splitext(input_filepath)[0] + current_date.replace('/', '') + ".csv"

    issue_price_sum = 0
    interest_sum = 0
    value_sum = 0
    for (
            serial_number, series, denom, issue_date, next_accrual, final_maturity, issue_price, interest,
            interest_rate, value,
            note, *others) in lines:
        issue_price_sum += float(issue_price)
        interest_sum += float(interest)
        value_sum += float(value)

    try:
        SavingsBondCalculator.write_output_csv_file(output_filename, lines)
    except OSError as exc:
        parser.exit(1, f"Could not write the output CSV: {exc}\n")

    print("Redemption values for date: {}".format(current_date))
    print("Issue Price Total: ${:.2f}".format(issue_price_sum))
    print("Interest Total: ${:.2f}".format(interest_sum))
    print("Value Total: ${:.2f}".format(value_sum))
    print("YTD Interest: ${:.2f}".format(SavingsBondCalculator.ytd_interest_sum))

    print("Wrote csv file {} with data".format(output_filename))


if __name__ == "__main__":
    main()
