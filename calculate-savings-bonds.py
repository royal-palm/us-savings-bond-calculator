import csv
import os
import sys
from datetime import date

import requests
from bs4 import BeautifulSoup

TREASURY_DIRECT_URL = "https://www.treasurydirect.gov/BC/SBCPrice"


def submit_bond(printheader, redemption_date, serial_number, series, denom, issue_date):
    payload = {"RedemptionDate": redemption_date, "IssueDate": issue_date, "Denomination": denom, "Series": series,
               "SerialNumber": serial_number,
               "btnAdd.x": "CALCULATE", "SerialNumList": "", "IssueDateList": "", "SeriesList": "",
               "DenominationList": "", "IssuePriceList": "",
               "InterestList": "", "YTDInterestList": "", "ValueList": "", "InterestRateList": "",
               "NextAccruralDateList": "", "MaturityDateList": "",
               "NoteList": "", "OldRedemptionDate": "782", "ViewPos": "0", "ViewType": "Partial", "Version": "6"}
    headers = {}
    res = requests.post(TREASURY_DIRECT_URL, data=payload, headers=headers)

    parsed_html = BeautifulSoup(str(res.text), 'html.parser')
    table = parsed_html.find("table", {"class": "bnddata"})
    rows = table.find_all('tr')
    table_contents = []

    if (printheader):
        for i in rows:
            table_data = i.find_all('th')
            data = [j.text for j in table_data]
            if (len(data) != 0):
                table_contents.append(data)
    for i in rows:
        table_data = i.find_all('td')
        data = [j.text for j in table_data]
        if (len(data) != 0):
            table_contents.append(data)

    return table_contents

if not sys.argv[1]:
    print(
        "Error: Provide a CSV containing tuples of (series, denomination, bond issue date) where issue date is in 'MMYYYY' format")
    sys.exit(1)

input_filepath = sys.argv[1]

with open(input_filepath) as fp:
    current_date = str(date.today().strftime('%m/%Y'))
    print(current_date)
    csv_reader = csv.reader(fp)
    row_count = sum(1 for _ in csv_reader)
    fp.seek(0)
    print("Number of records in file: {}".format(row_count))
    next(csv_reader) #skip header
    printheader = True
    lines = []
    line_number = 1
    for (serial_number, series, denom, issue_date, *others) in csv_reader:
        table_contents = submit_bond(printheader, current_date, serial_number, series, denom, issue_date)
        for line in table_contents:
            lines.append(line)
        printheader = False
        if (line_number %10 == 0):
            print("line_number: {}, percent complete: {}%".format(line_number, line_number/row_count*100))
        line_number +=1

current_date = str(date.today().strftime('%m%Y'))
output_filename = os.path.splitext(input_filepath)[0] + current_date + ".csv"
print(lines)
all_rows = []
with open(output_filename, "w") as fp:
    csv_writer = csv.writer(fp)
    row_number = 0
    for row in lines:
        stripped_row = []
        for s in row:
            stripped_row.append(s.replace('$','').replace('%','').replace(',', ''))
        csv_writer.writerow(stripped_row)
        if (row_number != 0):
            all_rows.append(stripped_row)
        row_number += 1

issue_price_sum = 0
interest_sum = 0
value_sum = 0
for (serial_number, series, denom, issue_date, next_accrual, final_maturity, issue_price, interest, interest_rate, value, note, *others) in all_rows:
    issue_price_sum += float(issue_price)
    interest_sum += float(interest)
    value_sum += float(value)

print("Issue Price Total: ${:.2f}".format(issue_price_sum))
print("Interest Total: ${:.2f}".format(interest_sum))
print("Value Total: ${:.2f}".format(value_sum))

print("Wrote csv file {} with data".format(output_filename))