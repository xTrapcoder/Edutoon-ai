"""Write fresh test PDFs with structures the pipeline was not tuned on (``var/fresh_inputs/``).

DEVELOPMENT ONLY. Ordinary files to upload like any other; nothing depends on them.

- ``budgeting_basics.pdf`` - two pages, four headed sections of plain paragraphs.
- ``mutual_funds_guide.pdf`` - six pages: numbered sections and subsections (1, 1.1 ...), bullet
  lists and a table - the structure of a training workbook.

    uv run python scripts/make_fresh_inputs.py
"""

from __future__ import annotations

from pathlib import Path

from fpdf import FPDF

OUT = Path(__file__).resolve().parents[1] / "var" / "fresh_inputs"

BUDGETING = [
    (
        "What a budget is",
        [
            "A budget is a plan for how you will use the money you expect to receive in a month. "
            "It lists your income and sets an amount for each kind of spending and saving.",
            "Writing a budget down makes it easier to see where money goes. Many people find that "
            "small regular purchases add up to more than they expected.",
        ],
    ),
    (
        "Fixed and variable expenses",
        [
            "Fixed expenses are costs that stay about the same each month, such as rent, a loan "
            "instalment or an insurance premium.",
            "Variable expenses change from month to month, such as groceries, electricity, "
            "fuel and eating out. Variable expenses are usually the easiest place to cut "
            "spending.",
        ],
    ),
    (
        "The 50/30/20 guideline",
        [
            "One common guideline divides take-home income into three parts: about 50 percent for "
            "needs, about 30 percent for wants and about 20 percent for savings and paying off "
            "debt.",
            "Needs are expenses you must pay, such as housing and food. Wants are things you "
            "choose to buy, such as entertainment. The guideline is a starting point, not a "
            "fixed rule.",
        ],
    ),
    (
        "Building an emergency fund",
        [
            "An emergency fund is money set aside for unexpected costs, such as a medical bill or "
            "a sudden loss of income.",
            "A common aim is to save enough to cover three to six months of essential expenses. "
            "The fund should be kept somewhere it can be reached quickly, such as a savings "
            "account.",
        ],
    ),
]

FUNDS_SECTIONS: list[tuple[str, list[str], list[str]]] = [
    (
        "1 What is a mutual fund",
        [
            "A mutual fund pools money from many investors and invests it in a portfolio of "
            "securities, such as shares and bonds. Each investor owns units of the fund.",
            "The fund is run by a professional fund manager, who decides what to buy and sell in "
            "line with the fund's stated objective.",
        ],
        [],
    ),
    (
        "1.1 Net asset value",
        [
            "The net asset value, or NAV, is the value of one unit of the fund. It is calculated "
            "by dividing the fund's total assets minus its liabilities by the number of units "
            "outstanding.",
            "The NAV of most mutual funds is calculated at the end of each business day.",
        ],
        [],
    ),
    (
        "2 Types of mutual funds",
        [
            "Mutual funds are grouped by what they invest in. Each type carries a different level "
            "of risk and expected return.",
        ],
        [
            "Equity funds invest mainly in company shares and aim for long-term growth.",
            "Debt funds invest mainly in bonds and other fixed-income securities and aim for "
            "steadier income.",
            "Hybrid funds invest in a mix of shares and bonds.",
            "Index funds try to match the performance of a market index rather than beat it.",
        ],
    ),
    (
        "2.1 Risk and return",
        [
            "In general, a fund that can earn a higher return also carries a higher risk of loss. "
            "Equity funds usually carry more risk than debt funds.",
        ],
        [],
    ),
    (
        "3 Costs of investing",
        [
            "The expense ratio is the annual fee a fund charges to cover its running costs, shown "
            "as a percentage of the fund's assets. A higher expense ratio reduces the return an "
            "investor receives.",
            "Some funds charge an exit load, a fee taken when units are sold within a set period "
            "after they were bought.",
        ],
        [],
    ),
    (
        "4 Ways to invest",
        [
            "An investor can put in a single amount at once, called a lump sum investment.",
            "A systematic investment plan, or SIP, invests a fixed amount at regular intervals, "
            "such as every month. Because the same amount buys more units when prices are low and "
            "fewer when prices are high, a SIP spreads the purchase price over time.",
        ],
        [],
    ),
    (
        "5 Diversification",
        [
            "Diversification means spreading money across many different investments, so that a "
            "loss in one has a smaller effect on the whole portfolio.",
            "Because a mutual fund holds many securities, even a small investment in one fund is "
            "spread across many companies or bonds.",
        ],
        [],
    ),
]

FUNDS_TABLE = [
    ("Fund type", "Main holdings", "Typical risk"),
    ("Equity fund", "Company shares", "High"),
    ("Hybrid fund", "Shares and bonds", "Medium"),
    ("Debt fund", "Bonds", "Low to medium"),
]


def _pdf() -> FPDF:
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.set_margins(20, 20, 20)
    return pdf


def _heading(pdf: FPDF, text: str, size: int = 15) -> None:
    pdf.set_font("Helvetica", "B", size)
    pdf.multi_cell(0, 8, text)
    pdf.ln(2)


def _para(pdf: FPDF, text: str) -> None:
    pdf.set_font("Helvetica", "", 11)
    pdf.multi_cell(0, 6, text)
    pdf.ln(3)


def budgeting() -> bytes:
    pdf = _pdf()
    pdf.add_page()
    _heading(pdf, "Budgeting Basics", 20)
    for index, (title, paragraphs) in enumerate(BUDGETING):
        if index == 2:
            pdf.add_page()
        _heading(pdf, title)
        for paragraph in paragraphs:
            _para(pdf, paragraph)
    return bytes(pdf.output())


def mutual_funds() -> bytes:
    pdf = _pdf()
    pdf.add_page()
    _heading(pdf, "A Beginner's Guide to Mutual Funds", 20)
    _para(pdf, "Training notes for new advisers. Sections are numbered for reference.")
    for title, paragraphs, bullets in FUNDS_SECTIONS:
        if not title.split()[0].count("."):
            pdf.add_page()
        _heading(pdf, title, 15 if "." not in title.split()[0] else 13)
        for paragraph in paragraphs:
            _para(pdf, paragraph)
        for bullet in bullets:
            pdf.set_font("Helvetica", "", 11)
            pdf.multi_cell(0, 6, f"-  {bullet}")
            pdf.ln(1)
        if title.startswith("2.1"):
            pdf.ln(2)
            for row_index, row in enumerate(FUNDS_TABLE):
                pdf.set_font("Helvetica", "B" if row_index == 0 else "", 11)
                for cell in row:
                    pdf.cell(55, 8, cell, border=1)
                pdf.ln(8)
            pdf.ln(3)
    return bytes(pdf.output())


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in (
        ("budgeting_basics.pdf", budgeting()),
        ("mutual_funds_guide.pdf", mutual_funds()),
    ):
        (OUT / name).write_bytes(data)
        print(f"{OUT / name} ({len(data)} bytes)")


if __name__ == "__main__":
    main()
