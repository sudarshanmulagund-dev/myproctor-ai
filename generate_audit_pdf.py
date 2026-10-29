import re
import os
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether, HRFlowable
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT, TA_JUSTIFY
from reportlab.pdfgen import canvas

class NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_header_footer(num_pages)
            super().showPage()
        super().save()

    def draw_header_footer(self, page_count):
        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#64748B"))
        
        # Header (pages > 1)
        if self._pageNumber > 1:
            self.drawString(15 * mm, 285 * mm, "AI Proctoring System — Full Technical Project Audit & Architecture Report")
            self.setStrokeColor(colors.HexColor("#E2E8F0"))
            self.setLineWidth(0.5)
            self.line(15 * mm, 283 * mm, 195 * mm, 283 * mm)
            
        # Footer
        self.setStrokeColor(colors.HexColor("#E2E8F0"))
        self.setLineWidth(0.5)
        self.line(15 * mm, 14 * mm, 195 * mm, 14 * mm)
        self.drawString(15 * mm, 10 * mm, "Confidential — Internal Team Review & Group Sharing Document")
        page_text = f"Page {self._pageNumber} of {page_count}"
        self.drawRightString(195 * mm, 10 * mm, page_text)
        self.restoreState()


def build_pdf(md_filepath, pdf_filepath):
    with open(md_filepath, "r", encoding="utf-8") as f:
        text = f.read()

    doc = SimpleDocTemplate(
        pdf_filepath,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm
    )

    styles = getSampleStyleSheet()
    
    # Custom styles
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=20,
        leading=24,
        textColor=colors.HexColor("#0F172A"),
        alignment=TA_LEFT,
        spaceAfter=6
    )
    
    subtitle_style = ParagraphStyle(
        'DocSubTitle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#475569"),
        spaceAfter=12
    )

    h1_style = ParagraphStyle(
        'H1',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=13,
        leading=17,
        textColor=colors.HexColor("#1E3A8A"),
        spaceBefore=14,
        spaceAfter=6,
        keepWithNext=True
    )

    h2_style = ParagraphStyle(
        'H2',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=10.5,
        leading=14,
        textColor=colors.HexColor("#0369A1"),
        spaceBefore=10,
        spaceAfter=4,
        keepWithNext=True
    )

    body_style = ParagraphStyle(
        'Body',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#1E293B"),
        spaceAfter=4
    )

    bullet_style = ParagraphStyle(
        'Bullet',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#1E293B"),
        leftIndent=14,
        firstLineIndent=-10,
        spaceAfter=3
    )

    code_block_style = ParagraphStyle(
        'CodeBlock',
        parent=styles['Normal'],
        fontName='Courier',
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor("#0F172A")
    )

    table_cell_style = ParagraphStyle(
        'TableCell',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor("#1E293B")
    )

    table_cell_bold = ParagraphStyle(
        'TableCellBold',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor("#0F172A")
    )

    table_cell_header = ParagraphStyle(
        'TableCellHeader',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=11,
        textColor=colors.white
    )

    crit_badge = ParagraphStyle(
        'CritBadge',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor("#DC2626")
    )

    high_badge = ParagraphStyle(
        'HighBadge',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor("#EA580C")
    )

    med_badge = ParagraphStyle(
        'MedBadge',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor("#D97706")
    )

    low_badge = ParagraphStyle(
        'LowBadge',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor("#475569")
    )

    story = []

    def format_inline(txt):
        txt = txt.replace("&", "&amp;")
        txt = txt.replace("<", "&lt;").replace(">", "&gt;")
        # restore supported tags if any were created
        # markdown bold
        txt = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', txt)
        # markdown italic
        txt = re.sub(r'\*(.+?)\*', r'<i>\1</i>', txt)
        # markdown code
        txt = re.sub(r'`(.+?)`', r'<font name="Courier" color="#1E3A8A">\1</font>', txt)
        # markdown link [text](url) -> text
        txt = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'<b>\1</b>', txt)
        # priority tags colorize
        txt = txt.replace("<b>Priority:</b> <b>Critical</b>", '<b>Priority:</b> <font color="#DC2626"><b>Critical</b></font>')
        txt = txt.replace("<b>Priority:</b> <b>High</b>", '<b>Priority:</b> <font color="#EA580C"><b>High</b></font>')
        txt = txt.replace("<b>Priority:</b> <b>Medium</b>", '<b>Priority:</b> <font color="#D97706"><b>Medium</b></font>')
        txt = txt.replace("<b>Priority:</b> <b>Low</b>", '<b>Priority:</b> <font color="#475569"><b>Low</b></font>')
        return txt

    lines = text.split("\n")
    i = 0
    in_code_block = False
    code_lines = []

    while i < len(lines):
        line = lines[i].rstrip()

        # Handle code blocks
        if line.startswith("```"):
            if in_code_block:
                in_code_block = False
                code_text = "<br/>".join([format_inline(cl) for cl in code_lines])
                code_p = Paragraph(code_text, code_block_style)
                code_table = Table([[code_p]], colWidths=[180 * mm])
                code_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor("#F1F5F9")),
                    ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ('TOPPADDING', (0, 0), (-1, -1), 5),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
                    ('LEFTPADDING', (0, 0), (-1, -1), 8),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 8),
                ]))
                story.append(code_table)
                story.append(Spacer(1, 4))
                code_lines = []
            else:
                in_code_block = True
                code_lines = []
            i += 1
            continue

        if in_code_block:
            code_lines.append(line)
            i += 1
            continue

        # Blank line
        if not line.strip():
            story.append(Spacer(1, 3))
            i += 1
            continue

        # Horizontal separator
        if line.strip() in ("---", "***", "___"):
            story.append(Spacer(1, 2))
            story.append(HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#CBD5E1"), spaceBefore=2, spaceAfter=4))
            story.append(Spacer(1, 2))
            i += 1
            continue

        # Markdown Table detection
        if line.startswith("|") and line.endswith("|"):
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith("|") and lines[i].strip().endswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            
            # parse table
            raw_rows = []
            for tl in table_lines:
                # split by |
                cells = [c.strip() for c in tl.split("|")[1:-1]]
                raw_rows.append(cells)
            
            # remove separator row (e.g. :--- | :---)
            processed_rows = []
            for r in raw_rows:
                if all(re.match(r'^:?-+:?$', c) for c in r if c):
                    continue
                processed_rows.append(r)
            
            if processed_rows:
                num_cols = max(len(r) for r in processed_rows)
                # normalize rows length
                for r in processed_rows:
                    while len(r) < num_cols:
                        r.append("")
                
                # compute col widths to fit ~180mm
                if num_cols == 2:
                    col_widths = [45 * mm, 135 * mm]
                elif num_cols == 3:
                    col_widths = [45 * mm, 95 * mm, 40 * mm]
                elif num_cols == 4:
                    col_widths = [40 * mm, 75 * mm, 45 * mm, 20 * mm]
                else:
                    col_widths = [180 * mm / num_cols] * num_cols

                table_data = []
                for row_idx, r in enumerate(processed_rows):
                    row_data = []
                    for col_idx, cell_text in enumerate(r):
                        fmt_text = format_inline(cell_text)
                        if row_idx == 0:
                            p = Paragraph(fmt_text, table_cell_header)
                        else:
                            if "Critical" in cell_text:
                                p = Paragraph(fmt_text, crit_badge)
                            elif "High" in cell_text:
                                p = Paragraph(fmt_text, high_badge)
                            elif "Medium" in cell_text:
                                p = Paragraph(fmt_text, med_badge)
                            elif "Low" in cell_text:
                                p = Paragraph(fmt_text, low_badge)
                            elif col_idx == 0:
                                p = Paragraph(fmt_text, table_cell_bold)
                            else:
                                p = Paragraph(fmt_text, table_cell_style)
                        row_data.append(p)
                    table_data.append(row_data)

                t = Table(table_data, colWidths=col_widths, repeatRows=1)
                t_style = [
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
                    ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                    ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ('TOPPADDING', (0, 0), (-1, -1), 3),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
                    ('LEFTPADDING', (0, 0), (-1, -1), 4),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 4),
                ]
                for r_idx in range(1, len(table_data)):
                    bg = colors.HexColor("#F8FAFC") if r_idx % 2 == 1 else colors.white
                    t_style.append(('BACKGROUND', (0, r_idx), (-1, r_idx), bg))
                t.setStyle(TableStyle(t_style))
                story.append(t)
                story.append(Spacer(1, 6))
            continue

        # Headings
        if line.startswith("# "):
            h_text = format_inline(line[2:].strip())
            story.append(Paragraph(h_text, title_style))
            story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1E3A8A"), spaceBefore=2, spaceAfter=8))
            i += 1
            continue
        elif line.startswith("## "):
            h_text = format_inline(line[3:].strip())
            banner = Table(
                [[Paragraph(f"<b>{h_text.upper()}</b>", ParagraphStyle('H2Banner', fontName='Helvetica-Bold', fontSize=10, textColor=colors.white))]],
                colWidths=[180 * mm]
            )
            banner.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor("#1E3A8A")),
                ('TOPPADDING', (0, 0), (-1, -1), 4),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
                ('LEFTPADDING', (0, 0), (-1, -1), 6),
                ('RIGHTPADDING', (0, 0), (-1, -1), 6),
            ]))
            story.append(Spacer(1, 8))
            story.append(banner)
            story.append(Spacer(1, 4))
            i += 1
            continue
        elif line.startswith("### "):
            h_text = format_inline(line[4:].strip())
            story.append(Paragraph(h_text, h2_style))
            story.append(Spacer(1, 2))
            i += 1
            continue
        elif line.startswith("#### "):
            h_text = format_inline(line[5:].strip())
            story.append(Paragraph(f"<b>{h_text}</b>", h2_style))
            i += 1
            continue

        # Bullet points
        if line.lstrip().startswith(("* ", "- ")):
            b_text = format_inline(line.lstrip()[2:].strip())
            bullet_char = "&bull;&nbsp;&nbsp;"
            p = Paragraph(f"{bullet_char}{b_text}", bullet_style)
            story.append(p)
            i += 1
            continue

        # Regular paragraph
        p_text = format_inline(line.strip())
        story.append(Paragraph(p_text, body_style))
        i += 1

    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"Successfully generated PDF: {pdf_filepath}")

if __name__ == "__main__":
    src_md = r"c:\Users\Sudarshan\OneDrive\Desktop\ONLINE AI PROCTORING SYSTEM - 11111\PROJECT_AUDIT_REPORT.md"
    dst_pdf = r"c:\Users\Sudarshan\OneDrive\Desktop\ONLINE AI PROCTORING SYSTEM - 11111\PROJECT_AUDIT_REPORT.pdf"
    build_pdf(src_md, dst_pdf)
