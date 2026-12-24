"""Turns the sample texts into PDFs: uv run python samples/make_pdfs.py"""

from datetime import UTC, datetime
from pathlib import Path

from fpdf import FPDF

HERE = Path(__file__).parent
TARGET = HERE.parent / "app" / "static" / "samples"


def make_pdf(source: Path) -> None:
    pdf = FPDF(format="A4")
    pdf.set_margins(24, 26, 24)
    pdf.set_creation_date(datetime(2026, 1, 1, tzinfo=UTC))  # The same file every time
    for page in source.read_text().split("# ")[1:]:
        title, _, body = page.partition("\n")
        pdf.set_auto_page_break(True, margin=26)
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 20)
        pdf.multi_cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)
        pdf.set_font("Helvetica", size=12)
        for paragraph in body.strip().split("\n\n"):
            pdf.multi_cell(0, 7, paragraph, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(4)
        pdf.set_auto_page_break(False)  # The page number stands below the bottom margin.
        pdf.set_y(-20)
        pdf.set_font("Helvetica", size=10)
        pdf.cell(0, 8, str(pdf.page_no()), align="C")
    pdf.output(TARGET / f"{source.stem}.pdf")


if __name__ == "__main__":
    for source in sorted(HERE.glob("*.md")):
        make_pdf(source)
        print(source.stem)
