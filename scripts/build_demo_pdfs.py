"""Build the two PDF documents of the fictional Demo University corpus.

The PDFs are committed. Run this again only when the text below changes:
    .venv\\Scripts\\python scripts\\build_demo_pdfs.py
"""

from __future__ import annotations

from pathlib import Path

from fpdf import FPDF

OUT = Path(__file__).resolve().parent.parent / "corpus" / "demo" / "docs"

GRADING = {
    "title": "Demo University Grading Policy",
    "intro": (
        "This grading policy of Demo University, a fictional institution, is effective from "
        "1 June 2024 for all undergraduate courses."
    ),
    "pages": [
        [
            (
                "1. Letter Grades and Grade Points",
                [
                    "Each course is graded with a letter grade that carries grade points as follows.",
                    "A: 4.00 grade points, marks 90 to 100.",
                    "A-: 3.70 grade points, marks 85 to 89.",
                    "B+: 3.30 grade points, marks 80 to 84.",
                    "B: 3.00 grade points, marks 75 to 79.",
                    "B-: 2.70 grade points, marks 70 to 74.",
                    "C+: 2.30 grade points, marks 65 to 69.",
                    "C: 2.00 grade points, marks 60 to 64.",
                    "C-: 1.70 grade points, marks 57 to 59.",
                    "D+: 1.30 grade points, marks 55 to 56.",
                    "D: 1.00 grade points, marks 52 to 54.",
                    "D-: 0.70 grade points, marks 50 to 51.",
                    "F: 0.00 grade points, marks below 50.",
                ],
            ),
            (
                "2. Grades Without Grade Points",
                [
                    "The grades W (Withdrawn), I (Incomplete) and P (Pass) carry no grade points "
                    "and are not used in the GPA calculation.",
                    "The grade P is used only for non credit remedial courses.",
                ],
            ),
        ],
        [
            (
                "3. GPA and CGPA",
                [
                    "The semester GPA is the sum of grade points multiplied by course credits, "
                    "divided by the total credits attempted in the semester.",
                    "The CGPA is calculated the same way over all courses taken at Demo University.",
                    "Grade F is counted in the CGPA with 0.00 grade points until the course is "
                    "retaken and passed.",
                ],
            ),
            (
                "4. Grade Appeals",
                [
                    "A student may appeal a final grade within 7 days after the grade is published.",
                    "The appeal fee is 500 BDT per course. The fee is returned if the grade changes.",
                    "The department decides the appeal within 14 days.",
                ],
            ),
            (
                "5. Passing Grade",
                [
                    "The minimum passing grade for a course is D-.",
                    "A core course of the major must be passed with at least C.",
                ],
            ),
        ],
    ],
}

TRANSFER = {
    "title": "Demo University Credit Transfer Rules",
    "intro": (
        "These rules of Demo University, a fictional institution, govern the transfer of "
        "credits earned at other universities. Effective from 1 September 2023."
    ),
    "pages": [
        [
            (
                "1. Who May Transfer Credits",
                [
                    "A student admitted from another university approved by the University Grants "
                    "Commission may apply to transfer credits.",
                    "The application must be submitted within the first semester at Demo University.",
                ],
            ),
            (
                "2. Limits",
                [
                    "At most 40 credits may be transferred.",
                    "A course is transferable only if the grade earned in it was B or higher.",
                    "Courses older than 5 years at the time of application are not transferable.",
                ],
            ),
        ],
        [
            (
                "3. Evaluation",
                [
                    "The department evaluates each application within 4 weeks.",
                    "The processing fee is 2,000 BDT per application and is not refundable.",
                ],
            ),
            (
                "4. Effect on CGPA",
                [
                    "Transferred credits count toward the degree requirements but the grades of "
                    "transferred courses are not counted in the CGPA.",
                    "Transferred courses appear on the transcript with the grade T.",
                ],
            ),
        ],
    ],
}


def build(doc: dict[str, object], filename: str) -> None:
    pdf = FPDF(format="A4")
    pdf.set_margins(20, 20, 20)
    pages = doc["pages"]
    assert isinstance(pages, list)
    for index, page in enumerate(pages):
        pdf.add_page()
        if index == 0:
            pdf.set_font("Helvetica", "B", 16)
            pdf.multi_cell(0, 9, str(doc["title"]), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(2)
            pdf.set_font("Helvetica", "", 11)
            pdf.multi_cell(0, 6, str(doc["intro"]), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(4)
        for heading, paragraphs in page:
            pdf.set_font("Helvetica", "B", 13)
            pdf.multi_cell(0, 8, heading, new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 11)
            for paragraph in paragraphs:
                pdf.multi_cell(0, 6, paragraph, new_x="LMARGIN", new_y="NEXT")
                pdf.ln(1)
            pdf.ln(3)
    pdf.output(str(OUT / filename))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    build(GRADING, "grading-policy-2024.pdf")
    build(TRANSFER, "credit-transfer-rules-2023.pdf")
    print("wrote", OUT / "grading-policy-2024.pdf", OUT / "credit-transfer-rules-2023.pdf")
