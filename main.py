"""Personal Expense Tracker and Budget Adviser. Run this file to start."""
from datetime import date
#imports date to use today's date and to validate and work with month and transaction dates

import matplotlib
matplotlib.use("Agg")
#selects a non-interactive Matplotlib backend so charts can be generated and saved without opening a window
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
#numpy provides numerical and chart calculations, pandas is used to organize transaction data for the trend chart

from ledger import (EXPENSE_CATEGORIES, RESULTS, TYPES, EntryError, add_entry,
                    budgets, load_entries, plan_total, save_limit)
#imports the transaction types, file locations, validation errors, and ledger operations used by this application


def budget_status(category, spent, limit):
    #calculates how much remains in a category budget or how much it has been exceeded
    gap = limit - spent
    if gap < 0:
        return f"{category}: Rs {-gap:,} over budget. Pause further spending here."
    if gap == 0:
        return f"{category}: limit reached. Rs 0 left."
    return f"{category}: Rs {gap:,} left."


def month_key(text):
    #adds a day to the month text and validates that it is in YYYY-MM format
    try:
        month = date.fromisoformat(text + "-01").strftime("%Y-%m")
    except ValueError as error:
        raise EntryError("Enter the month as YYYY-MM.") from error
    if month != text:
        raise EntryError("Enter the month as YYYY-MM.")
    return month


def add():
    #collects new transaction details from the user and saves the entry
    kind = input("Type (Income / Expense): ").strip().title()
    if kind not in TYPES:
        raise EntryError("Choose Income or Expense.")
    day = input("Date YYYY-MM-DD [today]: ").strip() or date.today().isoformat()
    print("Categories:", ", ".join(TYPES[kind].categories))
    category = input("Category: ").strip().title()
    amount = input("Amount in whole rupees: ")
    note = input("Note (optional): ")
    plan = budgets()
    entry = add_entry(day, kind, category, amount, note)
    print(f"Saved {kind.lower()} of Rs {entry.amount:,} for {entry.date}.")
    if kind == "Expense":
        #for an expense, reload the entries and calculate the month's spending in this category
        entries, _ = load_entries()
        spent = sum(e.amount for e in entries if e.kind == "Expense"
                    and e.category == category and e.date[:7] == entry.date[:7])
        limit = next(group[category] for group in plan.values() if category in group)
        print(budget_status(category, spent, limit))


def review(month):
    #creates a summary of one month and saves text and chart output files
    month = month_key(month)
    entries, skipped = load_entries()
    plan = budgets()
    selected = [e for e in entries if e.date[:7] == month]
    expenses = [e for e in selected if e.kind == "Expense"]
    income = sum(e.amount for e in selected if e.kind == "Income")
    spending = sum(e.amount for e in expenses)
    net = sum(e.balance_change() for e in selected)
    lines = [f"Budget review for {month} | {len(selected)} transactions",
             f"Income Rs {income:,} | Expenses Rs {spending:,} | Net Rs {net:,}",
             f"Combined monthly limit: Rs {plan_total(plan):,}"]
    if expenses:
        #median shows the typical expense amount for this month
        median = np.median([e.amount for e in expenses])
        lines.append(f"Median expense: Rs {median:,.2f}")
    else:
        lines.append("No expenses recorded for this month.")
    amounts = {cat: 0 for cat in EXPENSE_CATEGORIES}
    #starts every expense category at zero, then totals transactions in each category
    for entry in expenses:
        amounts[entry.category] += entry.amount
    for group in plan.values():
        for cat, limit in group.items():
            lines.append(budget_status(cat, amounts[cat], limit))
    lines.append(f"Invalid or duplicate CSV rows skipped across all months: {skipped}")
    summary = "\n".join(lines)
    RESULTS.mkdir(exist_ok=True)
    #creates the results directory if it does not already exist
    draw_charts(entries, expenses, amounts, plan, month)
    (RESULTS / "insights.txt").write_text(summary + "\n", encoding="utf-8")
    return summary


def draw_charts(entries, expenses, amounts, plan, month):
    #builds three charts: category budgets, monthly totals, and expense-size distribution
    fig, (bars, trend, hist) = plt.subplots(3, 1, figsize=(8, 9), layout="constrained")
    positions = np.arange(len(amounts))
    limits = {cat: limit for group in plan.values() for cat, limit in group.items()}
    #the limits dictionary makes each category limit easy to find during chart creation
    bars.bar(positions - .2, amounts.values(), width=.4, label="Spent")
    bars.bar(positions + .2, [limits[c] for c in amounts], width=.4, label="Limit")
    bars.set_xticks(positions, list(amounts))
    bars.set(title=f"Category budgets | {month}", ylabel="Rupees")
    bars.legend()

    if entries:
        #converts saved entries into a pandas table and totals income and expenses by month
        frame = pd.DataFrame([e.row() for e in entries])
        frame["month"] = pd.to_datetime(frame["date"]).dt.to_period("M")
        totals = frame.groupby(["month", "type"])["rupees"].sum().unstack(fill_value=0)
        months = pd.period_range(totals.index.min(), totals.index.max(), freq="M")
        totals = totals.reindex(index=months, columns=["Income", "Expense"], fill_value=0)
        for kind in totals.columns:
            trend.plot(months.to_timestamp(), totals[kind], marker="o", label=kind)
        #formats the month labels on the trend chart into short, readable dates
        from matplotlib.dates import AutoDateLocator, ConciseDateFormatter
        locator = AutoDateLocator(minticks=2, maxticks=6)
        trend.xaxis.set_major_locator(locator)
        trend.xaxis.set_major_formatter(ConciseDateFormatter(locator))
        trend.legend()
    trend.set(title="Monthly income and spending | all saved months", ylabel="Rupees")
    if expenses:
        #auto chooses histogram bins based on the expense amounts
        hist.hist([e.amount for e in expenses], bins="auto", edgecolor="white")
    hist.set(title=f"Expense sizes | {month}", xlabel="Rupees per expense", ylabel="Count")
    fig.savefig(RESULTS / "charts.png", dpi=140)
    plt.close(fig)


def main():
    #shows the menu repeatedly until the user chooses to exit
    while True:
        print("\n1 Add transaction\n2 List transactions\n3 Review a month\n4 Change a monthly limit\n0 Exit")
        try:
            choice = input("Choice: ").strip()
            if choice == "0":
                #break ends the menu loop and closes the program
                break
            if choice == "1":
                add()
            elif choice == "2":
                #loads and displays all transactions from newest to oldest
                entries, skipped = load_entries()
                for e in sorted(entries, key=lambda item: item.date, reverse=True):
                    print(f"{e.date}  {e.kind:7}  {e.category:10}  Rs {e.amount:>8,}  {e.note}")
                print(f"{len(entries)} transactions; {skipped} rows skipped.")
            elif choice == "3":
                #uses the latest saved month as a default when the user leaves the month blank
                entries, _ = load_entries()
                latest = max((e.date[:7] for e in entries), default=date.today().strftime("%Y-%m"))
                month = input(f"Month YYYY-MM [{latest}]: ").strip() or latest
                print(review(month))
                print("Charts and summary saved in", RESULTS)
            elif choice == "4":
                #updates one expense category limit in budgets.json
                print("Categories:", ", ".join(EXPENSE_CATEGORIES))
                cat = input("Category: ").strip().title()
                save_limit(budgets(), cat, input("New monthly limit (whole rupees): "))
                print("Limit saved. The current limits apply to every month reviewed.")
            else:
                print("Choose 0 to 4.")
                continue
        except (ValueError, OSError) as error:
            #keeps the menu open and explains invalid input or file problems
            print("Could not complete that action:", error)
        except (KeyboardInterrupt, EOFError):
            #allows Ctrl+C or end-of-input to exit the menu gracefully
            break


if __name__ == "__main__":
    main()
