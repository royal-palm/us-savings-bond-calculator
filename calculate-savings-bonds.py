import argparse
import csv
import os
import sys
from datetime import date
from html.entities import name2codepoint
from html.parser import HTMLParser
import datetime
from dateutil.relativedelta import relativedelta

import requests

TREASURY_DIRECT_URL = "https://www.treasurydirect.gov/BC/SBCPrice"


# See https://docs.python.org/3/library/html.parser.html
class MyHTMLParser(HTMLParser):
    start_hdn = False
    error = False
    errormessage = ''
    errorendtag = False
    table = []
    num_rows = 0
    rownew = []

    def handle_starttag(self, tag, attrs):
        # print("Start tag:", tag)
        for attr in attrs:
            # print("     attr:", attr)
            if tag == "fieldset" and attr[0] == "class" and attr[1] == "hdn":
                self.start_hdn = True
            if self.start_hdn and tag == "input":
                if attr[0] == 'name':
                    self.rownew = []
                    self.rownew.append(attr[1])
                if attr[0] == 'value':
                    self.rownew.append(attr[1])
                    self.table.append(self.rownew)
                    self.num_rows += 1
            if tag == "div" and attr[0] == "class" and attr[1] == "errormessage":
                self.error = True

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
                   "SerialNumList": ''.join(serial_number_list),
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
        headers = {}
        res = requests.post(TREASURY_DIRECT_URL, data=payload, headers=headers)
        """
        print (res.text)
        print (res.request.url)
        print (res.request.body)
        print (res.request.headers)
        """

        parser = MyHTMLParser()
        parser.feed(str(res.text))

        if parser.error:
            # <div class="errormessage"><p>The following error(s) have occurred:</p><ul><li>Valid 'Value as of' dates are 01/1996 through 11/2023</li></ul></div>
            print(parser.errormessage)
            exit(1)

        # Need a list that looks like this in keyvalue
        # [['SerialNumList', ' ;C417029051EE;C416907268EE;'], ['IssueDateList', '985;627;626;'],
        # ['SeriesList', 'I;EE;EE;'], ['DenominationList', '100;100;100;'], ['IssuePriceList', '100.00;50.00;50.00;'],
        # ['InterestList', '0.00;113.56;114.12;'], ['YTDInterestList', '0.00;3.20;3.24;'],
        # ['ValueList', '100.00;163.56;164.12;'], ['InterestRateList', '4.30;4.00;-2.0;'],
        # ['NextAccrualDateList', '989;987;-1;'], ['MaturityDateList', '1345;987;986;'], ['NoteList', 'NE; ;MA;'],
        # ['OldRedemptionDate', '986'], ['ViewPos', '3'], ['ViewType', 'Partial'], ['Version', '6']]
        keyvalue = {}
        num_bonds = 0
        for input_name in parser.table:
            if input_name[0] == "SerialNumList":
                num_bonds = len(input_name[1].split(";")) - 1
            stringsplit = input_name[1].split(";")
            stringsplit.pop()  # remove '' at end
            keyvalue[input_name[0]] = stringsplit

        rownew = []
        for i in range(0, num_bonds):
            rownew.append([])
            for j in label_list:
                if j == "YTDInterestList" :
                    SavingsBondCalculator.ytd_interest_sum += float(keyvalue[j][i])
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

        return rownew

    @staticmethod
    def read_input_csv_file_and_get_bond_info_totals(input_filepath, current_date):
        with open(input_filepath) as fp:
            csv_reader = csv.reader(fp)
            row_count = sum(1 for _ in csv_reader)
            fp.seek(0)
            print("Number of records in file: {}".format(row_count))
            next(csv_reader)  # skip header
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

        for (serial_number, series, denom, issue_date, *others) in csv_reader:
            serial_number_list.append(serial_number + ";")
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
        all_rows = []

        with open(output_filename, "w") as fp:
            csv_writer = csv.writer(fp)
            row_number = 0
            header_row = ["Serial #","Series","Denom","IssueDate","NextAccrual","FinalMaturity","IssuePrice","Interest","InterestRate","Value","Note"]
            csv_writer.writerow(header_row)
            for row in lines:
                stripped_row = []
                for s in row:
                    stripped_row.append(s.replace('$', '').replace('%', '').replace(',', ''))
                csv_writer.writerow(stripped_row)
                all_rows.append(stripped_row)
                row_number += 1
        return all_rows  # don't put the header in


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_file", help="A csv file")
    parser.add_argument("maturity_date", nargs='?', help="A maturity date as MM/YYYY", type=str,
                        default=str(date.today().strftime('%m/%Y')))
    args = parser.parse_args()
    print(args)
    input_filepath = args.csv_file
    if not input_filepath:
        sys.exit(1)
    current_date = args.maturity_date
    print("Computing savings bonds values through {}".format(current_date))

    # Notelist
    # NI Not Issued
    # NE Not eligible for payment
    # P5 Includes 3 month interest penalty
    # MA Matured and not earning interest
    lines = SavingsBondCalculator.read_input_csv_file_and_get_bond_info_totals(input_filepath, current_date)

    output_filename = os.path.splitext(input_filepath)[0] + current_date.replace('/', '') + ".csv"
    all_rows = SavingsBondCalculator.write_output_csv_file(output_filename, lines)

    issue_price_sum = 0
    interest_sum = 0
    value_sum = 0
    for (
            serial_number, series, denom, issue_date, next_accrual, final_maturity, issue_price, interest,
            interest_rate, value,
            note, *others) in all_rows:
        issue_price_sum += float(issue_price)
        interest_sum += float(interest)
        value_sum += float(value)

    print("Redemption values for date: {}".format(current_date))
    print("Issue Price Total: ${:.2f}".format(issue_price_sum))
    print("Interest Total: ${:.2f}".format(interest_sum))
    print("Value Total: ${:.2f}".format(value_sum))
    print("YTD Interest: ${:.2f}".format(SavingsBondCalculator.ytd_interest_sum))

    print("Wrote csv file {} with data".format(output_filename))


if __name__ == "__main__":
    main()
