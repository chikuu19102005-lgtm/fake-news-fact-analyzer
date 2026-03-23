"""
pdf_report.py
Generates a professional PDF fact-check report using reportlab.
Install: pip install reportlab
"""
import io
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table,
    TableStyle, HRFlowable, PageBreak
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY

# ── Color palette ─────────────────────────────────────────────────────────────
PURPLE      = colors.HexColor("#5b21b6")
PURPLE_LIGHT= colors.HexColor("#ede9fe")
GREEN       = colors.HexColor("#15803d")
GREEN_LIGHT = colors.HexColor("#dcfce7")
RED         = colors.HexColor("#dc2626")
RED_LIGHT   = colors.HexColor("#fee2e2")
AMBER       = colors.HexColor("#d97706")
AMBER_LIGHT = colors.HexColor("#fef9c3")
GRAY        = colors.HexColor("#6b7280")
GRAY_LIGHT  = colors.HexColor("#f3f4f6")
DARK        = colors.HexColor("#111827")
BLUE        = colors.HexColor("#1e40af")
BLUE_LIGHT  = colors.HexColor("#dbeafe")
BORDER      = colors.HexColor("#e5e7eb")

VERDICT_COLORS = {
    "true":           (GREEN,       GREEN_LIGHT,  "TRUE"),
    "false":          (RED,         RED_LIGHT,    "FALSE"),
    "partially_true": (AMBER,       AMBER_LIGHT,  "PARTIAL"),
    "unverifiable":   (GRAY,        GRAY_LIGHT,   "UNVERIFIABLE"),
}


def generate_pdf_report(report: dict, input_text: str = "",
                         input_type: str = "text",
                         content_about: str = "") -> bytes:
    """
    Build a full PDF report and return it as bytes for Streamlit download.
    """
    buf    = io.BytesIO()
    W, H   = A4
    margin = 18 * mm

    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=margin, rightMargin=margin,
        topMargin=margin,  bottomMargin=margin,
        title="FactCheck AI Report",
        author="FactCheck AI",
    )

    styles = getSampleStyleSheet()
    story  = []

    # ── Custom styles ──────────────────────────────────────────────────────────
    def S(name, **kw):
        return ParagraphStyle(name, **kw)

    H1 = S("H1", fontSize=22, fontName="Helvetica-Bold",
            textColor=DARK, spaceAfter=4, leading=28)
    H2 = S("H2", fontSize=13, fontName="Helvetica-Bold",
            textColor=DARK, spaceAfter=3, spaceBefore=10, leading=18)
    H3 = S("H3", fontSize=11, fontName="Helvetica-Bold",
            textColor=DARK, spaceAfter=2, leading=15)
    BODY = S("BODY", fontSize=9, fontName="Helvetica",
             textColor=DARK, leading=14, spaceAfter=4, alignment=TA_JUSTIFY)
    SMALL = S("SMALL", fontSize=8, fontName="Helvetica",
              textColor=GRAY, leading=12)
    MONO  = S("MONO", fontSize=8, fontName="Courier",
              textColor=DARK, leading=12, backColor=GRAY_LIGHT)
    CENTER= S("CENTER", fontSize=9, fontName="Helvetica",
              textColor=GRAY, alignment=TA_CENTER, leading=12)

    score  = report.get("overall_score", 0.0)
    claims = report.get("claims", [])
    summ   = report.get("summary", "")
    bd     = {"true":0,"false":0,"partially_true":0,"unverifiable":0}
    for c in claims:
        bd[c.get("verdict","unverifiable")] += 1

    # ── Header ─────────────────────────────────────────────────────────────────
    story.append(Table(
        [[Paragraph("FactCheck AI", S("logo", fontSize=18,
                    fontName="Helvetica-Bold", textColor=PURPLE)),
          Paragraph(
              f"Generated: {datetime.now().strftime('%d %b %Y, %H:%M')}<br/>"
              f"Input type: {input_type.upper()}",
              S("meta", fontSize=8, fontName="Helvetica",
                textColor=GRAY, alignment=TA_LEFT, leading=13)
          )]],
        colWidths=[W*0.5 - margin, W*0.5 - margin],
        style=TableStyle([
            ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
            ("LINEBELOW", (0,0), (-1,0), 0.5, BORDER),
            ("BOTTOMPADDING", (0,0), (-1,0), 8),
        ])
    ))
    story.append(Spacer(1, 8))
    story.append(Paragraph("Fact-Check Report", H1))
    story.append(HRFlowable(width="100%", thickness=1,
                             color=PURPLE_LIGHT, spaceAfter=10))

    # ── Input preview ──────────────────────────────────────────────────────────
    if input_text:
        story.append(Paragraph("Input", H2))
        preview = input_text[:400] + ("…" if len(input_text) > 400 else "")
        story.append(Table(
            [[Paragraph(preview, BODY)]],
            colWidths=[W - 2*margin],
            style=TableStyle([
                ("BACKGROUND", (0,0), (-1,-1), GRAY_LIGHT),
                ("BOX",        (0,0), (-1,-1), 0.5, BORDER),
                ("PADDING",    (0,0), (-1,-1), 8),
                ("ROUNDEDCORNERS", [6]),
            ])
        ))
        story.append(Spacer(1, 6))

    # ── Article summary ────────────────────────────────────────────────────────
    if content_about:
        story.append(Paragraph("About this content", H2))
        story.append(Table(
            [[Paragraph(content_about, BODY)]],
            colWidths=[W - 2*margin],
            style=TableStyle([
                ("BACKGROUND", (0,0), (-1,-1), PURPLE_LIGHT),
                ("BOX",        (0,0), (-1,-1), 0.5, PURPLE),
                ("PADDING",    (0,0), (-1,-1), 8),
            ])
        ))
        story.append(Spacer(1, 6))

    # ── Score overview ─────────────────────────────────────────────────────────
    story.append(Paragraph("Overall Score", H2))
    score_pct = f"{int(score*100)}%"
    score_col = GREEN if score >= 0.75 else (AMBER if score >= 0.4 else RED)

    score_data = [
        [
            Paragraph(score_pct, S("sc", fontSize=28, fontName="Helvetica-Bold",
                                   textColor=score_col, alignment=TA_CENTER)),
            Paragraph("True",     S("sv", fontSize=11, fontName="Helvetica-Bold",
                                    textColor=GREEN, alignment=TA_CENTER)),
            Paragraph("False",    S("sv", fontSize=11, fontName="Helvetica-Bold",
                                    textColor=RED, alignment=TA_CENTER)),
            Paragraph("Partial",  S("sv", fontSize=11, fontName="Helvetica-Bold",
                                    textColor=AMBER, alignment=TA_CENTER)),
            Paragraph("Unknown",  S("sv", fontSize=11, fontName="Helvetica-Bold",
                                    textColor=GRAY, alignment=TA_CENTER)),
        ],
        [
            Paragraph("Accuracy", S("sl", fontSize=8, fontName="Helvetica",
                                    textColor=GRAY, alignment=TA_CENTER)),
            Paragraph(str(bd["true"]),          S("sn", fontSize=20, fontName="Helvetica-Bold", textColor=GREEN, alignment=TA_CENTER)),
            Paragraph(str(bd["false"]),         S("sn", fontSize=20, fontName="Helvetica-Bold", textColor=RED, alignment=TA_CENTER)),
            Paragraph(str(bd["partially_true"]),S("sn", fontSize=20, fontName="Helvetica-Bold", textColor=AMBER, alignment=TA_CENTER)),
            Paragraph(str(bd["unverifiable"]),  S("sn", fontSize=20, fontName="Helvetica-Bold", textColor=GRAY, alignment=TA_CENTER)),
        ],
    ]
    cw = (W - 2*margin) / 5
    story.append(Table(
        score_data,
        colWidths=[cw]*5,
        style=TableStyle([
            ("BACKGROUND", (0,0), (-1,-1), colors.white),
            ("BOX",        (0,0), (-1,-1), 0.5, BORDER),
            ("INNERGRID",  (0,0), (-1,-1), 0.3, BORDER),
            ("VALIGN",     (0,0), (-1,-1), "MIDDLE"),
            ("PADDING",    (0,0), (-1,-1), 6),
            ("ROWBACKGROUNDS", (0,0), (-1,-1), [GRAY_LIGHT, colors.white]),
        ])
    ))
    story.append(Spacer(1, 6))

    # ── Summary ────────────────────────────────────────────────────────────────
    if summ:
        story.append(Paragraph("Summary", H2))
        story.append(Table(
            [[Paragraph(summ, BODY)]],
            colWidths=[W - 2*margin],
            style=TableStyle([
                ("BACKGROUND",   (0,0), (-1,-1), PURPLE_LIGHT),
                ("LEFTPADDING",  (0,0), (-1,-1), 10),
                ("RIGHTPADDING", (0,0), (-1,-1), 10),
                ("TOPPADDING",   (0,0), (-1,-1), 8),
                ("BOTTOMPADDING",(0,0), (-1,-1), 8),
                ("BOX",          (0,0), (-1,-1), 1, PURPLE),
            ])
        ))
        story.append(Spacer(1, 8))

    # ── Claims ─────────────────────────────────────────────────────────────────
    story.append(HRFlowable(width="100%", thickness=0.5, color=BORDER, spaceAfter=6))
    story.append(Paragraph(f"Claims ({len(claims)})", H2))

    for i, cl in enumerate(claims):
        v       = cl.get("verdict","unverifiable")
        c       = float(cl.get("confidence", 0.0))
        reason  = cl.get("reasoning","")
        ev      = cl.get("evidence",[])
        txt     = cl.get("claim_text","")

        vc, vbg, vlabel = VERDICT_COLORS.get(v, (GRAY, GRAY_LIGHT, "UNKNOWN"))

        # Claim header row
        claim_rows = [
            [
                Paragraph(f"Claim #{i+1}", S("cn", fontSize=8, fontName="Helvetica",
                                              textColor=GRAY)),
                Paragraph(vlabel, S("vl", fontSize=8, fontName="Helvetica-Bold",
                                    textColor=vc, alignment=TA_CENTER)),
                Paragraph(f"{int(c*100)}% confidence",
                          S("cf", fontSize=8, fontName="Helvetica",
                            textColor=GRAY, alignment=TA_CENTER)),
            ],
            [
                Paragraph(txt, S("ct", fontSize=10, fontName="Helvetica-Bold",
                                 textColor=DARK, leading=14, colSpan=3)),
                "", ""
            ],
        ]

        if reason:
            claim_rows.append([
                Paragraph(reason, S("cr", fontSize=8, fontName="Helvetica",
                                    textColor=colors.HexColor("#374151"),
                                    leading=12, colSpan=3)),
                "", ""
            ])

        cw1 = (W - 2*margin)
        story.append(Table(
            claim_rows,
            colWidths=[cw1*0.5, cw1*0.25, cw1*0.25],
            style=TableStyle([
                ("BACKGROUND",    (0,0), (-1,-1), colors.white),
                ("BACKGROUND",    (1,0), (1,0),   vbg),
                ("BOX",           (0,0), (-1,-1), 0.5, BORDER),
                ("LINEBELOW",     (0,0), (-1,0),  0.3, BORDER),
                ("SPAN",          (0,1), (2,1)),
                ("SPAN",          (0,2), (2,2)),
                ("VALIGN",        (0,0), (-1,-1), "MIDDLE"),
                ("PADDING",       (0,0), (-1,-1), 6),
                ("LEFTPADDING",   (0,1), (-1,1),  8),
                ("LEFTPADDING",   (0,2), (-1,2),  10),
                ("RIGHTPADDING",  (1,0), (1,0),   6),
                ("ROUNDEDCORNERS",[4]),
            ])
        ))

        # Evidence sources — full links per claim
        if ev:
            # Header row
            story.append(Table(
                [[Paragraph("Evidence Sources", S("sh", fontSize=8,
                    fontName="Helvetica-Bold", textColor=GRAY))]],
                colWidths=[W - 2*margin],
                style=TableStyle([
                    ("BACKGROUND",    (0,0), (-1,-1), GRAY_LIGHT),
                    ("LEFTPADDING",   (0,0), (-1,-1), 8),
                    ("TOPPADDING",    (0,0), (-1,-1), 4),
                    ("BOTTOMPADDING", (0,0), (-1,-1), 4),
                    ("LINEABOVE",     (0,0), (-1,0),  0.3, BORDER),
                ])
            ))

            # One row per source with: icon | title | full URL | snippet
            for e_idx, e in enumerate(ev):
                tier    = e.get("tier","unknown")
                tier_lv = e.get("tier_level",0)
                url     = e.get("url","")
                title   = e.get("title","") or url
                snippet = e.get("snippet","")
                domain  = e.get("domain","") or ""

                # Tier icon + color
                if tier == "trusted" and tier_lv == 1:
                    icon = "✓"; icon_col = GREEN
                elif tier == "trusted" and tier_lv == 2:
                    icon = "~"; icon_col = BLUE
                elif tier == "untrusted":
                    icon = "!"; icon_col = RED
                elif tier == "partial":
                    icon = "±"; icon_col = AMBER
                else:
                    icon = "?"; icon_col = GRAY

                # Tier label
                tier_label = (
                    "Authoritative" if tier=="trusted" and tier_lv==1 else
                    "Reference"     if tier=="trusted" and tier_lv==2 else
                    "Untrusted"     if tier=="untrusted" else
                    "Local/Partial" if tier=="partial" else
                    "Unknown"
                )

                # Build source row
                row_bg = (GREEN_LIGHT  if tier=="trusted" and tier_lv==1 else
                          BLUE_LIGHT   if tier=="trusted" and tier_lv==2 else
                          AMBER_LIGHT  if tier=="partial" else
                          RED_LIGHT    if tier=="untrusted" else
                          GRAY_LIGHT)

                src_rows = [
                    # Row 1: icon + title + tier badge
                    [
                        Paragraph(icon, S("si", fontSize=10,
                            fontName="Helvetica-Bold", textColor=icon_col,
                            alignment=TA_CENTER)),
                        Paragraph(
                            f"<b>{title[:90]}</b>"
                            f'  <font color="#{("14532d" if tier=="trusted" and tier_lv==1 else "1e40af" if tier=="trusted" and tier_lv==2 else "dc2626" if tier=="untrusted" else "d97706" if tier=="partial" else "6b7280")}" size="7">[{tier_label}]</font>',
                            S("st", fontSize=9, fontName="Helvetica",
                              textColor=DARK, leading=13)
                        ),
                    ],
                    # Row 2: full URL (clickable-looking)
                    [
                        Paragraph("", SMALL),
                        Paragraph(
                            f'<font color="#4f46e5">{url}</font>',
                            S("su", fontSize=7, fontName="Courier",
                              textColor=colors.HexColor("#4f46e5"),
                              leading=11)
                        ),
                    ],
                ]

                # Row 3: snippet (if available)
                if snippet:
                    src_rows.append([
                        Paragraph("", SMALL),
                        Paragraph(
                            snippet[:200] + ("…" if len(snippet)>200 else ""),
                            S("ss2", fontSize=7.5, fontName="Helvetica",
                              textColor=GRAY, leading=11,
                              alignment=TA_JUSTIFY)
                        ),
                    ])

                col_icon = 8*mm
                col_rest = W - 2*margin - col_icon

                ts = [
                    ("BACKGROUND",    (0,0), (-1,-1), row_bg),
                    ("VALIGN",        (0,0), (-1,-1), "TOP"),
                    ("LEFTPADDING",   (0,0), (-1,-1), 4),
                    ("RIGHTPADDING",  (0,0), (-1,-1), 6),
                    ("TOPPADDING",    (0,0), (0,0),   5),
                    ("BOTTOMPADDING", (0,-1),(-1,-1),  5),
                ]
                if e_idx < len(ev)-1:
                    ts.append(("LINEBELOW", (0,-1),(-1,-1), 0.3, BORDER))

                story.append(Table(
                    src_rows,
                    colWidths=[col_icon, col_rest],
                    style=TableStyle(ts)
                ))

            # Bottom border
            story.append(Table(
                [[Paragraph("", SMALL)]],
                colWidths=[W - 2*margin],
                style=TableStyle([
                    ("LINEBELOW",     (0,0),(-1,0), 0.5, BORDER),
                    ("TOPPADDING",    (0,0),(-1,0), 0),
                    ("BOTTOMPADDING", (0,0),(-1,0), 0),
                ])
            ))

        story.append(Spacer(1, 8))

    # ── Footer ─────────────────────────────────────────────────────────────────
    story.append(HRFlowable(width="100%", thickness=0.5, color=BORDER, spaceAfter=4))
    story.append(Paragraph(
        f"Generated by FactCheck AI  •  {datetime.now().strftime('%d %b %Y %H:%M')}  "
        f"•  Llama 3.2 (local)  •  SearXNG search",
        CENTER
    ))

    doc.build(story)
    return buf.getvalue()