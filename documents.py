"""Fictional correspondence and original binary exhibits. Parse the bytes we retain."""
from datetime import date, datetime
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from io import BytesIO
from textwrap import wrap

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from reportlab.pdfgen.canvas import Canvas
from pypdf import PdfReader


def schedule(rows, title="Milestones", formatted=False, columns=("Asset", "Facility", "Customer service")):
    book = Workbook()
    sheet = book.active
    sheet.title = title
    sheet.append(columns)
    for asset, name, day in rows:
        record = {"Asset": asset, "Facility": name, "Customer service": date.fromisoformat(day)}
        sheet.append([record[col] for col in columns])
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="047A70" if formatted else "233F57")
    for col in "ABC":
        sheet.column_dimensions[col].width = 28
    sheet.freeze_panes = "A2"
    buf = BytesIO()
    book.save(buf)
    return buf.getvalue()


def pages(heading, paragraphs,campus="North Quay"):
    buf = BytesIO()
    pdf = Canvas(buf, invariant=1, pagesize=(595, 842))
    pdf.setTitle(heading)
    for number, (section, body) in enumerate(paragraphs, 1):
        pdf.setFont("Helvetica-Bold", 12)
        pdf.drawString(54, 780, campus.upper()+"    /    FICTIONAL CASE FILE")
        pdf.setFont("Helvetica-Bold", 19)
        pdf.drawString(54, 715, section)
        pdf.setFont("Helvetica", 12)
        for i, line in enumerate(wrap(body, 74)):
            pdf.drawString(54, 675-i*19, line)
        pdf.drawString(54, 45, f"{heading}    |    Page {number}")
        pdf.showPage()
    pdf.save()
    return buf.getvalue()


def mail(subject, body, attachments=(), sender="Iris Lane <iris@broker.example>", mid="revision-4"):
    msg = EmailMessage(policy=policy.SMTP)
    msg["From"], msg["To"], msg["Subject"] = sender, "desk@quay.example", subject
    msg["Message-ID"] = f"<{mid}@northquay.example>"
    msg.set_content(body)
    for filename, data in attachments:
        msg.add_attachment(data, maintype="application", subtype="octet-stream", filename=filename)
    return msg.as_bytes()


def parse(name, data):
    if name.endswith(".xlsx"):
        book = load_workbook(BytesIO(data), data_only=True)
        result = []
        for sheet in book:
            header = {str(c.value).strip().lower(): c.column for c in sheet[1]}
            if not {"asset", "facility", "customer service"} <= header.keys():
                raise ValueError(f"Unknown schedule header in {sheet.title}")
            for i in range(2, sheet.max_row+1):
                cell = sheet.cell(i, header["customer service"])
                day = cell.value
                if isinstance(day, datetime):
                    day = day.date()
                result.append((f"{sheet.title}!{cell.coordinate}", date.fromisoformat(str(day)).isoformat(),
                               str(sheet.cell(i, header["asset"]).value), str(sheet.cell(i, header["facility"]).value)))
        return result
    if name.endswith(".pdf"):
        return [(f"Page {n}", page.extract_text().strip()) for n, page in enumerate(PdfReader(BytesIO(data)).pages, 1)]
    msg = BytesParser(policy=policy.default).parsebytes(data)
    return [("Email body", msg.get_body(preferencelist=("plain",)).get_content().strip())]


ROWS = [("NQ-01", "Hall A", "2028-06-01"), ("NQ-02", "Hall B", "2028-10-02")]
REVISED = [(ROWS[0][0], ROWS[0][1], "2028-07-13"), ROWS[1]]


def exhibits():
    from pathlib import Path
    directory = Path(__file__).parent / "fixtures" / "north-quay"
    if (directory / "revision.eml").exists():
        return {name: (directory / name).read_bytes() for name in ("original.eml", "revision.eml")}
    original, revised = schedule(ROWS), schedule(REVISED)
    engineer = pages("Engineering note EN-12", [
        ("Asset register and mechanical completion", "I inspected Phase 1 (asset NQ-01, broker Hall A) on 1 June 2028. Mechanical completion was recorded. This inspection did not witness integrated commissioning or certify readiness for customer service. Phase 2 is NQ-02, broker Hall B. - Mira Vale, risk engineer")])
    base = pages("Proposed operational policy OP-17", [
        ("OP 1 | Proposed inception", "Our proposed operational schedule lists Hall A from 1 June 2028 and Hall B from 2 October 2028. Written confirmation of construction-to-operation continuity is required."),
        ("DSU 4 | Delay in start-up", "We will consider a delay in scheduled customer service only if specified physical damage to the insured works caused the delay, subject to all terms and evidence of the causal link."),
        ("CN 2 | Shared campus condition", "Both buildings depend on acceptance of the common fire-water system before handover. Retain the joint test record.")])
    rider = pages("Endorsement E01", [("E01 | Replacement of DSU 4", "For both buildings replace DSU 4 only. Specified physical damage during construction must cause the delay in customer service. Supply the damage report and commissioning chronology. All other terms continue.")])
    lender = pages("Lender checklist L-7", [("L7 | Continuity at handover", "Before we release funds for each building, confirm in writing that its construction and operational covers meet at the revised handover. Identify the service date and attach the insurer's confirmation. - Harbour Credit")])
    initial = mail("North Quay | submission v3", "Please review Hall A and Hall B independently. Our reference NQ-CAMPUS ties these files to the main site. Attached are the schedule, engineering note, proposed wording, rider and lender check.", [("schedule-v3.xlsx",original),("engineer.pdf",engineer),("base.pdf",base),("e01.pdf",rider),("lender.pdf",lender)],mid="original-3")
    update = mail("North Quay | minor update", "A minor update to the programme is attached. Hall A now enters customer service on 13 July. Can you confirm whether the six-week delay is covered? Hall B is unchanged. - Iris", [("schedule-v4.xlsx",revised)])
    return {"original.eml": initial, "revision.eml": update}


def amendment():
    return pages("Endorsement E02", [("E02 | Hall A replacement of DSU 4", "For NQ-01 only replace DSU 4 as amended by E01. Specified physical damage must cause delayed customer service. In addition to the damage report and chronology, submit the signed integrated systems test. All other terms continue.")])

