"""Transaction types, monthly limits and local file storage."""
import csv
import json
from datetime import date
from pathlib import Path
from uuid import uuid4

import pandas as pd

ROOT = Path(__file__).resolve().parent
#path(__file__) is to get the current file path, resolve() to get the absolute path, and parent to get the directory containing the file
CSV = ROOT / "transactions.csv"
LIMITS = ROOT / "budgets.json"
RESULTS = ROOT / "results"
#12,13,14 all are joined with ROOT to create paths for storing transaction data, budget limits, and results
FIELDS = ("id", "date", "type", "category", "rupees", "note")
DEFAULTS = {"Essentials": {"Food": 4000, "Travel": 2000, "Bills": 3000},
            "Flexible": {"Shopping": 2500, "Leisure": 1500}} 

#17-18 nested library, for monthly spending limits

EXPENSE_CATEGORIES = tuple(cat for group in DEFAULTS.values() for cat in group)
#this visits each group in the DEFAULTS dictionary, retrieves the values (which are dictionaries of categories and their limits), and then iterates over the categories of those dictionaries. The result is a flat tuple containing all the expense categories across both groups.
INCOME_CATEGORIES = ("Salary", "Allowance", "Other")
#this creates a tuple for valid income categories.


class EntryError(ValueError):
    """An entry cannot be accepted."""
#for invalid entries, this class is used to raise an exception that inherits from ValueError, allowing the program to handle errors related to transaction entries in a specific way.

def rupees(value):
    text = str(value).strip()
    if not text.isascii() or not text.isdigit() or len(text) > 9 or int(text) == 0:
        raise EntryError("Enter a positive whole-rupee amount of up to nine digits.")
    return int(text)
#This function validates and converts a string representation of a rupee amount into an integer, raising an error if the input is invalid.


class Transaction:
    def __init__(self, row):
        self.id = row["id"].strip()
        if not self.id:
            raise EntryError("Missing transaction ID.")
        try:
            self.date = date.fromisoformat(row["date"].strip()).isoformat()
        except ValueError as error:
            raise EntryError("Enter a valid date in YYYY-MM-DD format.") from error
        self.category = row["category"].strip().title()
        if self.category not in self.categories:
            raise EntryError("Choose a category from the displayed list.")
        self._amount = rupees(row["rupees"])
        self.note = row["note"].strip()

    @property
    def amount(self):
        return self._amount

    def balance_change(self):
        raise NotImplementedError

    def row(self):
        return dict(zip(FIELDS, (self.id, self.date, self.kind, self.category,
                                self.amount, self.note)))
#The Transaction class serves as a base class for different types of financial transactions, such as expenses and income. It initializes the transaction's attributes from a dictionary (row) and provides methods to access the transaction's amount and to represent the transaction as a dictionary row. The balance_change method is intended to be overridden by subclasses to define how each transaction type affects the overall balance.

class Expense(Transaction):
    kind = "Expense"
    categories = EXPENSE_CATEGORIES

    def balance_change(self):
        return -self.amount
#this class inherits from Transaction and represents an expense transaction. It defines the kind of transaction as "Expense" and specifies the valid categories for expenses. The balance_change method returns a negative value of the amount, indicating that expenses decrease the overall balance.

class Income(Transaction):
    kind = "Income"
    categories = INCOME_CATEGORIES

    def balance_change(self):
        return self.amount
#this class also inherits from Transaction and represents an income transaction. It defines the kind of transaction as "Income" and specifies the valid categories for income. The balance_change method returns the amount as a positive value, indicating that income increases the overall balance.  

TYPES = {"Income": Income, "Expense": Expense}
#creates a dictionary that maps transaction types ("Income" and "Expense") to their corresponding classes (Income and Expense)

def make_entry(row):
    kind = row["type"].strip().title()
    if kind not in TYPES:
        raise EntryError("Choose Income or Expense.")
    return TYPES[kind](row)
#this function takes a dictionary (row) representing a transaction and determines the type of transaction based on the "type" field. It then creates an instance of the appropriate class (Income or Expense) using the provided row data. If the type is not recognized, it raises an EntryError.

def load_entries():
    if not CSV.exists():
        return [], 0
    frame = pd.read_csv(CSV, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    if tuple(frame.columns) != FIELDS:
        raise EntryError("Unexpected CSV columns. Expected " + ", ".join(FIELDS))
    entries, seen = [], set()
    skipped = 0
    for row in frame.to_dict("records"):
        try:
            item = make_entry(row)
        except EntryError:
            skipped += 1
            continue
        if item.id in seen:
            skipped += 1
            continue
        seen.add(item.id)
        entries.append(item)
    return entries, skipped
#this function reads transaction entries from a CSV file and returns a list of valid entries along with a count of skipped entries. It checks for the existence of the CSV file, reads its contents into a pandas DataFrame, and validates the columns against the expected FIELDS. It then iterates through each row, attempting to create a Transaction object using make_entry. If an entry is invalid or a duplicate (based on its ID), it increments the skipped counter. Finally, it returns the list of valid entries and the number of skipped entries.

def add_entry(day, kind, category, amount, note):
    entry = make_entry(dict(id=uuid4().hex, date=day, type=kind, category=category,
                            rupees=amount, note=note))
    load_entries()  # Check the header before appending to an existing file.
    new_file = not CSV.exists()
    with CSV.open("a", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerow(entry.row())
    return entry
#this function creates a new transaction entry and appends it to the CSV file. It first constructs a dictionary representing the entry, including a unique ID generated using uuid4. It then calls load_entries to ensure the CSV file has the correct header before appending. If the CSV file does not exist, it writes the header before adding the new entry. Finally, it returns the newly created entry object.

def budgets():
    if not LIMITS.exists():
        return {group: values.copy() for group, values in DEFAULTS.items()}
    plan = json.loads(LIMITS.read_text(encoding="utf-8-sig"))
    if not isinstance(plan, dict) or plan.keys() != DEFAULTS.keys():
        raise EntryError("Budget groups must match Essentials and Flexible.")
    for group, values in plan.items():
        if not isinstance(values, dict) or values.keys() != DEFAULTS[group].keys():
            raise EntryError(f"Unexpected categories in {group}.")
        plan[group] = {cat: rupees(value) for cat, value in values.items()}
    return plan
#this function loads the budget limits from a JSON file. If the file does not exist, it returns a copy of the default budget structure. It validates that the loaded plan matches the expected structure, ensuring that the groups and categories are consistent with the defaults. Each limit is converted to an integer using the rupees function. If any discrepancies are found, it raises an EntryError. The function returns the validated budget plan as a dictionary.

def save_limit(plan, category, amount):
    amount = rupees(amount)
    for values in plan.values():
        if category in values:
            values[category] = amount
            temporary = LIMITS.with_suffix(".tmp")
            temporary.write_text(json.dumps(plan, indent=2), encoding="utf-8")
            temporary.replace(LIMITS)
            return
    raise EntryError("Unknown expense category.")
#this function updates the spending limit for a specific category in the budget plan. It first validates and converts the provided amount to an integer using the rupees function. It then searches through the budget plan to find the specified category and updates its limit. The updated plan is written to a temporary file, which is then renamed to replace the original budgets.json file, ensuring atomicity of the write operation. If the category is not found in the plan, it raises an EntryError indicating that the category is unknown.

def plan_total(branch):
    """Add the limits at the leaves of a nested budget dictionary."""
    if isinstance(branch, int):
        return branch
    return sum(plan_total(child) for child in branch.values())
#this function calculates the total spending limit by recursively summing the limits in a nested budget dictionary. If the current branch is an integer (a limit), it returns that value. If the branch is a dictionary, it iterates through its values and sums the results of calling plan_total on each child, effectively aggregating all limits in the structure.