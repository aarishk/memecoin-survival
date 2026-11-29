"""Build a clean, widescreen 11-slide PowerPoint deck for the CMPT 983 meme-coin presentation.

Embeds the 5 verified high-DPI charts from outputs/presentation/charts/ and places
plain-English speaker notes into every slide. Writes only to outputs/presentation/.
"""
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path("/Users/aarish/Documents/MSCompSci/CMPT983/memecoin-results/outputs/presentation")
CHARTS = ROOT / "charts"
OUT_PPTX = ROOT / "CMPT983_Memecoin_Presentation.pptx"

# Cohesive palette matching the charts
NAVY = RGBColor(0x0F, 0x17, 0x2A)
SLATE = RGBColor(0x47, 0x55, 0x69)
MUTED = RGBColor(0x64, 0x74, 0x8B)
LIGHT_BG = RGBColor(0xF8, 0xFA, 0xFC)
BORDER = RGBColor(0xE2, 0xE8, 0xF0)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BLUE = RGBColor(0x25, 0x63, 0xEB)
BLUE_BG = RGBColor(0xEF, 0xF6, 0xFF)
TEAL = RGBColor(0x0D, 0x94, 0x88)
TEAL_BG = RGBColor(0xF0, 0xFD, 0xFA)
AMBER = RGBColor(0xD9, 0x77, 0x06)
AMBER_BG = RGBColor(0xFF, 0xFB, 0xEB)
RED = RGBColor(0xDC, 0x26, 0x26)
RED_BG = RGBColor(0xFE, 0xF2, 0xF2)
GREEN = RGBColor(0x05, 0x96, 0x69)

FONT = "Calibri"
TOTAL_SLIDES = 11


def new_slide(prs):
    return prs.slides.add_slide(prs.slide_layouts[6])  # blank


def set_notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text.strip()


def add_rect(slide, left, top, width, height, fill, border=None, radius=0.04):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius > 0 else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(left), Inches(top), Inches(width), Inches(height))
    if radius > 0:
        shp.adjustments[0] = radius
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if border is not None:
        shp.line.color.rgb = border
        shp.line.width = Pt(1.0)
    else:
        shp.line.fill.background()
    return shp


def add_textbox(slide, left, top, width, height, text="", size=14, bold=False, color=NAVY,
                align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = Inches(0.03)
    if text:
        p = tf.paragraphs[0]
        p.alignment = align
        r = p.add_run()
        r.text = text
        r.font.name = FONT
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = color
    return tb


def add_bullets(slide, left, top, width, height, items, size=14, color=NAVY, space_after=8):
    """items: list of (bold_prefix, regular_text) tuples or plain strings."""
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.06)
    tf.margin_top = tf.margin_bottom = Inches(0.04)
    for idx, item in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.18
        if isinstance(item, tuple):
            prefix, body = item
            r0 = p.add_run()
            r0.text = "•  " + prefix
            r0.font.name = FONT
            r0.font.size = Pt(size)
            r0.font.bold = True
            r0.font.color.rgb = NAVY
            r1 = p.add_run()
            r1.text = body
            r1.font.name = FONT
            r1.font.size = Pt(size)
            r1.font.color.rgb = color
        else:
            r = p.add_run()
            r.text = "•  " + item
            r.font.name = FONT
            r.font.size = Pt(size)
            r.font.color.rgb = color
    return tb


def add_chrome(slide, slide_num, title, subtitle, pill_text, pill_color):
    # Top navy stripe
    add_rect(slide, 0, 0, 13.333, 0.08, NAVY, radius=0)
    # Section pill top-right
    pill = add_rect(slide, 10.65, 0.25, 2.25, 0.36, pill_color, radius=0.4)
    tf = pill.text_frame
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = pill_text
    r.font.name = FONT
    r.font.size = Pt(11)
    r.font.bold = True
    r.font.color.rgb = WHITE

    add_textbox(slide, 0.55, 0.20, 9.9, 0.52, title, size=25, bold=True, color=NAVY)
    if subtitle:
        add_textbox(slide, 0.55, 0.72, 12.2, 0.34, subtitle, size=13, color=SLATE)
    # Subtle divider
    add_rect(slide, 0.55, 1.09, 12.23, 0.015, BORDER, radius=0)
    # Footer
    add_textbox(slide, 0.55, 7.12, 9.5, 0.28,
                "CMPT 983 · October-2024 Meme Coins Followed Through November 2026",
                size=10, color=MUTED)
    add_textbox(slide, 11.5, 7.12, 1.28, 0.28, f"{slide_num} / {TOTAL_SLIDES}",
                size=10, bold=True, color=MUTED, align=PP_ALIGN.RIGHT)


def add_banner(slide, top, text, fill=BLUE_BG, accent=BLUE):
    add_rect(slide, 0.55, top, 12.23, 0.64, fill, border=BORDER, radius=0.08)
    add_rect(slide, 0.55, top, 0.09, 0.64, accent, radius=0)
    add_textbox(slide, 0.76, top + 0.06, 11.9, 0.52, text, size=13.5, bold=True, color=NAVY,
                valign=MSO_ANCHOR.MIDDLE)


def add_chart_fit(slide, img_path, box_left, box_top, box_w, box_h):
    """Add PNG preserving exact aspect ratio, centered inside the target box."""
    from PIL import Image
    with Image.open(img_path) as im:
        iw, ih = im.size
    scale = min(box_w / iw, box_h / ih)
    w, h = iw * scale, ih * scale
    x = box_left + (box_w - w) / 2
    y = box_top + (box_h - h) / 2
    slide.shapes.add_picture(str(img_path), Inches(x), Inches(y), width=Inches(w), height=Inches(h))


def add_stat_card(slide, left, top, width, height, big_num, label, sub, accent=BLUE, bg=LIGHT_BG):
    add_rect(slide, left, top, width, height, bg, border=BORDER, radius=0.06)
    add_rect(slide, left, top, width, 0.07, accent, radius=0)
    add_textbox(slide, left + 0.14, top + 0.16, width - 0.28, 0.52, big_num,
                size=26, bold=True, color=accent)
    add_textbox(slide, left + 0.14, top + 0.68, width - 0.28, 0.34, label,
                size=13, bold=True, color=NAVY)
    add_textbox(slide, left + 0.14, top + 1.00, width - 0.28, height - 1.08, sub,
                size=11.5, color=SLATE)


def build():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # ------------------------------------------------------------------
    # SLIDE 1: Title & Two Separate Questions
    # ------------------------------------------------------------------
    s1 = new_slide(prs)
    add_rect(s1, 0, 0, 13.333, 2.95, NAVY, radius=0)
    add_textbox(s1, 0.70, 0.45, 11.9, 0.42, "CMPT 983 COURSE PROJECT",
                size=13, bold=True, color=RGBColor(0x93, 0xC5, 0xFD))
    add_textbox(s1, 0.70, 0.90, 11.9, 1.05,
                "Tracking October-2024 Meme Coins Over Two Years",
                size=34, bold=True, color=WHITE)
    add_textbox(s1, 0.70, 1.92, 11.9, 0.50,
                "Two separate studies: Two-Year Status Prediction (4 chains) & On-Chain Trading Duration (Ethereum)",
                size=16, color=RGBColor(0xCB, 0xD5, 0xE1))
    add_textbox(s1, 0.70, 2.45, 11.9, 0.35,
                "Aarish Kapila · Dhwani · Arora   |   November 2026",
                size=13, color=RGBColor(0x94, 0xA3, 0xB8))

    # Two separate study cards
    add_rect(s1, 0.70, 3.35, 5.75, 3.25, BLUE_BG, border=BORDER, radius=0.05)
    add_rect(s1, 0.70, 3.35, 5.75, 0.10, BLUE, radius=0)
    add_textbox(s1, 0.95, 3.60, 5.25, 0.40, "STUDY A · Two-Year Status Prediction",
                size=17, bold=True, color=BLUE)
    add_bullets(s1, 0.95, 4.10, 5.25, 2.35, [
        ("Question: ", "Can Oct 2024 market stats + verified Oct 2024 websites (scored by LLMs) predict which coins still pass two Nov 2026 trading checks?"),
        ("Scope: ", "20,692 coins across Solana, BSC, Ethereum & Base; 896-coin verified website holdout (448 test, exploratory)."),
    ], size=13.5, space_after=10)

    add_rect(s1, 6.88, 3.35, 5.75, 3.25, TEAL_BG, border=BORDER, radius=0.05)
    add_rect(s1, 6.88, 3.35, 5.75, 0.10, TEAL, radius=0)
    add_textbox(s1, 7.13, 3.60, 5.25, 0.40, "STUDY B · Ethereum Duration & Comebacks",
                size=17, bold=True, color=TEAL)
    add_bullets(s1, 7.13, 4.10, 5.25, 2.35, [
        ("Question: ", "Among active Ethereum coins, how long until a first 30-day quiet spell (<$100/day), and are comebacks real revivals or single-trade blips?"),
        ("Scope: ", "500 random Ethereum tokens (498 complete), 762 days of exact on-chain Uniswap V2+V3 WETH swaps."),
    ], size=13.5, space_after=10)

    add_textbox(s1, 0.70, 6.82, 11.9, 0.35,
                "Design principle: Study A and Study B answer different questions with different data—their claims are kept strictly separate.",
                size=12, bold=True, color=SLATE, align=PP_ALIGN.CENTER)
    set_notes(s1, """[0:45] Welcome everyone. Today we present our two-year study of October-2024 meme coins followed through November 2026. Rather than mix incompatible datasets, we ran two separate studies on the same starting cohort: Study A tests whether October market data and archived websites read by LLMs predict two-year trading status across 4 blockchains; Study B uses two years of exact raw Ethereum trade logs to measure how long active coins trade before going quiet for 30 days, and whether their comebacks are sustained trading or single-trade blips.""")

    # ------------------------------------------------------------------
    # SLIDE 2: Crypto & Metrics in 60 Seconds
    # ------------------------------------------------------------------
    s2 = new_slide(prs)
    add_chrome(s2, 2, "Crypto & Metrics in 60 Seconds",
               "Plain-English definitions of every term used in this presentation", "BASICS", SLATE)

    cards = [
        (0.55, 1.32, BLUE, BLUE_BG, "1. Blockchain & Meme Coins",
         "A blockchain (Ethereum, Solana, BSC, Base) is a public digital ledger recording every trade permanently. Meme coins are internet-culture tokens anyone can launch in minutes."),
        (6.80, 1.32, TEAL, TEAL_BG, "2. DEX, Uniswap Pools & WETH",
         "Instead of a broker, decentralized exchanges (DEXes) like Uniswap use automated vending-machine pools holding a meme coin and WETH (Wrapped Ether, worth 1-for-1 the same as ETH)."),
        (0.55, 3.60, AMBER, AMBER_BG, "3. Swaps, Daily Volume & Liquidity",
         "One trade is a swap. Daily volume is total USD traded in a day (active = ≥$100/day). Liquidity is money sitting in the pool; low liquidity causes steep price impact (slippage)."),
        (6.80, 3.60, RED, RED_BG, "4. Quiet Spell ≠ 'Death' & Our Metrics",
         "30 straight days below $100/day on Uniswap V2+V3 WETH is a quiet spell—never 'death' or a coin lifetime. Study A uses AP/AUROC; Study B uses Kaplan–Meier survival curves (handles coins still active at cutoff)."),
    ]
    for x, y, acc, bg, heading, body in cards:
        add_rect(s2, x, y, 5.98, 2.02, bg, border=BORDER, radius=0.05)
        add_rect(s2, x, y, 0.10, 2.02, acc, radius=0)
        add_textbox(s2, x + 0.26, y + 0.18, 5.55, 0.42, heading, size=16.5, bold=True, color=acc)
        add_textbox(s2, x + 0.26, y + 0.66, 5.55, 1.25, body, size=13.5, color=NAVY)

    add_banner(s2, 5.95,
               "Why define this up front? Going quiet on Uniswap does not mean a coin died—152 of 155 quiet Ethereum coins traded ≥$100 again later.",
               fill=LIGHT_BG, accent=NAVY)
    set_notes(s2, """[1:15] Before showing results, here is all the crypto and stats vocabulary in 60 seconds. A blockchain is a public ledger of every trade. Meme coins trade on decentralized exchanges like Uniswap, where automated pools swap the meme coin against WETH (Ethereum's main currency). One trade is a swap; we mark a day active at >= $100/day. Crucially, 30 days below $100 is a quiet spell, never 'death' or a coin lifetime. Study A scores predictions with AP and AUROC; Study B uses Kaplan-Meier curves to handle coins still active at our cutoff.""")

    # ------------------------------------------------------------------
    # SLIDE 3: Starting Dataset & Project Design
    # ------------------------------------------------------------------
    s3 = new_slide(prs)
    add_chrome(s3, 3, "Starting Dataset & Two-Year Study Design",
               "Both studies begin from the published October 2024 MemeChain cohort (Mongardini & Mei, 2026)",
               "DATA & DESIGN", SLATE)

    # Top stat strip
    add_stat_card(s3, 0.55, 1.32, 2.85, 1.55, "20,692", "MemeChain Cohort", "Active coins in Oct 2024 snapshot across 4 blockchains", BLUE, LIGHT_BG)
    add_stat_card(s3, 3.68, 1.32, 2.85, 1.55, "25 months", "Follow-Up Window", "Oct 2024 → Nov 2026 (762 follow-up days in Study B)", TEAL, LIGHT_BG)
    add_stat_card(s3, 6.81, 1.32, 2.85, 1.55, "$0 budget", "Fully Free & Reproducible", "Zero paid APIs, zero trial credits, all rules locked upfront", GREEN, LIGHT_BG)
    add_stat_card(s3, 9.94, 1.32, 2.84, 1.55, "4 chains", "Chain Breakdown", "Solana 10,468 · BSC 7,497\nEthereum 2,107 · Base 620", SLATE, LIGHT_BG)

    # Two flow boxes below
    add_rect(s3, 0.55, 3.15, 5.95, 3.65, LIGHT_BG, border=BORDER, radius=0.05)
    add_rect(s3, 0.55, 3.15, 5.95, 0.08, BLUE, radius=0)
    add_textbox(s3, 0.80, 3.35, 5.45, 0.40, "Study A Pipeline · 4-Chain Status Prediction", size=16, bold=True, color=BLUE)
    add_bullets(s3, 0.80, 3.82, 5.45, 2.80, [
        ("Inputs (Oct 2024): ", "6 market/deployment features + independently verified Oct 2024 archived websites (896 coins)."),
        ("Outcome (Nov 2026): ", "Two DEX Screener checks ~8 days apart (≥$100 24h vol & ≥$1,000 liquidity on both)."),
        ("Models: ", "Logistic regression baseline vs. pre-Oct-2024 LLMs (Qwen2.5-7B, FinGPT, FinBERT, TF-IDF)."),
        ("Leakage guards: ", "Strict website-grouped splits, pinned model dates, name-masking & body-withheld controls."),
    ], size=13, space_after=7)

    add_rect(s3, 6.83, 3.15, 5.95, 3.65, LIGHT_BG, border=BORDER, radius=0.05)
    add_rect(s3, 6.83, 3.15, 5.95, 0.08, TEAL, radius=0)
    add_textbox(s3, 7.08, 3.35, 5.45, 0.40, "Study B Pipeline · Ethereum On-Chain Duration", size=16, bold=True, color=TEAL)
    add_bullets(s3, 7.08, 3.82, 5.45, 2.80, [
        ("Sample: ", "500 random tokens from 2,107 Ethereum cohort (independent of Nov 2026 listings; 498 complete)."),
        ("Raw Data: ", "Every Uniswap V2+V3 WETH Swap log (Oct 8, 2024 – Nov 15, 2026) via free Etherscan V2 + DefiLlama ETH prices."),
        ("Endpoint: ", "Kaplan–Meier time to first confirmed 30-day spell <$100/day (198 entry-active tokens)."),
        ("Discipline: ", "Every phase pre-registered (SHA-256 + UTC locked read-only) before running."),
    ], size=13, space_after=7)
    set_notes(s3, """[1:00] Both studies begin from MemeChain, a published October 2024 snapshot of 20,692 meme coins across Solana, BSC, Ethereum, and Base, giving us a 25-month window through November 2026 on a $0 budget. Study A predicts two-year DEX Screener status across all four chains using October market data and verified October websites. Study B draws 500 random Ethereum tokens independently of November listings and downloads every raw on-chain swap log for 762 days across Uniswap V2 and V3 WETH pools.""")

    # ------------------------------------------------------------------
    # SLIDE 4: Data Challenges & How We Overcame Them
    # ------------------------------------------------------------------
    s4 = new_slide(prs)
    add_chrome(s4, 4, "Data Challenges & How We Overcame Them",
               "Validating real-world crypto data caught leakage, broken shortcuts, and selection bias",
               "CHALLENGES", AMBER)

    # Compact 3-pill strip at top summarizing the 3 challenges
    chal = [
        (0.55, RED_BG, RED, "1. Website Timestamp Leakage (Study A)",
         "Released 6,776 HTML files had Nov 2024 dates → withheld them; rebuilt 896 verified Oct 2024 pages via Common Crawl + Wayback."),
        (4.71, AMBER_BG, AMBER, "2. Candle Shortcut Failed Gate (Study B)",
         "Trading Strategy free candles failed 4/5 accuracy gates (NO-GO) → rejected shortcut; went deep on raw Ethereum logs."),
        (8.87, BLUE_BG, BLUE, "3. Incomplete-Pool Bias (Study B)",
         "Excluding busy capped pools biased median down (183 → 259 days) → completed 498/500 tokens + locked pre-registrations."),
    ]
    for x, bg, acc, h, b in chal:
        add_rect(s4, x, 1.24, 3.91, 1.48, bg, border=BORDER, radius=0.05)
        add_rect(s4, x, 1.24, 3.91, 0.07, acc, radius=0)
        add_textbox(s4, x + 0.14, 1.36, 3.63, 0.36, h, size=12.5, bold=True, color=acc)
        add_textbox(s4, x + 0.14, 1.72, 3.63, 0.94, b, size=11.5, color=NAVY)

    # Chart 2 underneath
    add_chart_fit(s4, CHARTS / "02_study_b_cohort_and_ts_gate.png", 0.55, 2.82, 12.23, 4.18)
    set_notes(s4, """[2:00] Getting clean, leakage-free data on a $0 budget was half the work. Three big challenges: First, all 6,776 HTML files bundled with MemeChain had November 2024 timestamps, so we withheld them and independently rebuilt 896 verified October pages from Common Crawl and Wayback with zero site overlap across splits. Second, to expand to BSC cheaply we ran a locked accuracy test on Trading Strategy's free daily candles (bottom right)—it failed 4 of 5 gates, dropping 9.1% of trade days and 127 $100+ days with errors up to $854 vs $9, even though the 30-day median happened to match (a classic endpoint trap!). We did not establish a reproducible $0 four-chain route, so we went deep on Ethereum raw logs. Third, early exclusions of busy pools biased our median downward from 183 to 259 days; completing 498 of 500 random tokens (bottom left) removed that bias.""")

    # ------------------------------------------------------------------
    # SLIDE 5: Study A — Two-Year Status & Market Baseline
    # ------------------------------------------------------------------
    s5 = new_slide(prs)
    add_chrome(s5, 5, "Study A: Two-Year Status & Market Baseline",
               "Only 1.6% of all 20,692 coins passed both November 2026 checks; basic October indicators already rank them well",
               "STUDY A", BLUE)

    add_stat_card(s5, 0.55, 1.32, 2.85, 1.68, "333 / 20,692", "Passed Both Checks (1.61%)",
                  "≥$100 24h volume & ≥$1,000 liquidity on Nov 15/16 AND Nov 23", BLUE, BLUE_BG)
    add_stat_card(s5, 3.68, 1.32, 2.85, 1.68, "18,840", "No Pool Returned",
                  "Not proof of permanent cessation; 255 passed one check only", SLATE, LIGHT_BG)
    add_stat_card(s5, 6.81, 1.32, 2.85, 1.68, "0.811", "Full-Cohort AUROC",
                  "6 October market features alone (5 site-grouped folds; AP 0.319)", GREEN, LIGHT_BG)
    add_stat_card(s5, 9.94, 1.32, 2.84, 1.68, "896 → 448", "Verified Oct Websites",
                  "148 train · 300 val · 448 test (20 positive sites = 4.46%)", AMBER, AMBER_BG)

    # Clean table / summary of splits & sensitivity
    add_rect(s5, 0.55, 3.28, 5.95, 2.45, LIGHT_BG, border=BORDER, radius=0.05)
    add_textbox(s5, 0.80, 3.44, 5.45, 0.38, "Frozen Website Holdout (Zero Site/Text Leakage)", size=15, bold=True, color=NAVY)
    add_bullets(s5, 0.80, 3.88, 5.45, 1.75, [
        ("Sources: ", "567 Wayback Machine + 329 Common Crawl captures verified in Oct 2024 UTC."),
        ("Splits: ", "Train 148 (20 pos) · Val 300 (18 pos) · Test 448 (20 positive sites)."),
        ("Exploratory label: ", "20 positive test sites meets our floor (20) but is below target (30)."),
    ], size=13, space_after=8)

    add_rect(s5, 6.83, 3.28, 5.95, 2.45, LIGHT_BG, border=BORDER, radius=0.05)
    add_textbox(s5, 7.08, 3.44, 5.45, 0.38, "Threshold Sensitivity & Generalization Caveat", size=15, bold=True, color=NAVY)
    add_bullets(s5, 7.08, 3.88, 5.45, 1.75, [
        ("Sensitivity (all 20,692 coins): ", "405 pass at $50/$500; 333 at $100/$1,000; 259 at $250/$2,500."),
        ("Archive recovery: ", "55.8% for positives vs. 29.4% for others—results apply to the verified website holdout only."),
        ("Separate baseline: ", "Full-cohort AP (0.319) is not directly comparable to the 4.5%-prevalence holdout."),
    ], size=13, space_after=8)

    add_banner(s5, 6.02,
               "Setup for next slide: Before touching the 448 test coins, validation AP chose Qwen2.5-7B zero-shot (0.100) as the best LLM text model.",
               fill=BLUE_BG, accent=BLUE)
    set_notes(s5, """[1:00] In Study A, only 333 of 20,692 coins (1.61%) passed both November 2026 DEX Screener checks requiring at least $100 24h volume and $1,000 liquidity. Six basic October market indicators alone already reach AUROC 0.811 and AP 0.319 across the full cohort. For the LLM website test, we froze our 896 verified October websites into 148 train, 300 validation, and 448 test coins with zero website overlap. Because test has 20 positive sites—above our floor of 20, below target 30—we mark Q1-Q3 exploratory.""")

    # ------------------------------------------------------------------
    # SLIDE 6: Study A — Did LLM Website Reading Help?
    # ------------------------------------------------------------------
    s6 = new_slide(prs)
    add_chrome(s6, 6, "Study A: Did LLM Website Reading Help?",
               "Adding the validation-selected LLM score lowered both AP (−0.199) and AUROC (−0.101) on the 448-coin holdout",
               "STUDY A", BLUE)

    add_chart_fit(s6, CHARTS / "01_study_a_models.png", 0.55, 1.22, 12.23, 4.95)
    add_banner(s6, 6.26,
               "Why did performance drop? Qwen2.5 alone was near chance (AP 0.041), so equal-weight rank averaging diluted the strong market indicators. All controls (FinGPT, ICL, RAG, name-masking, body-withheld) spanned zero.",
               fill=RED_BG, accent=RED)
    set_notes(s6, """[1:45] Here is the Study A headline on the 448 test coins, using only pre-Oct-2024 model checkpoints. The top blue bar shows the 6 October indicators alone: AP 0.278 (about 6x chance) and AUROC 0.735. Adding the validation-selected LLM (Qwen2.5-7B zero-shot, red bar) dropped AP by 0.199 to 0.080 and AUROC by 0.101 to 0.634. The reason is clear in the bottom bar: Qwen2.5 on websites alone scored AP 0.041—near random chance—so equal-weight rank averaging diluted the indicators. FinGPT, ICL, RAG, name-masking, and body-withheld controls all spanned zero. Every number was independently reproduced to machine precision.""")

    # ------------------------------------------------------------------
    # SLIDE 7: Study B — How Long Before Going Quiet?
    # ------------------------------------------------------------------
    s7 = new_slide(prs)
    add_chrome(s7, 7, "Study B: How Long Before Going Quiet?",
               "Pooled Kaplan–Meier curve across 198 entry-active Ethereum tokens (Uniswap V2+V3 WETH venues)",
               "STUDY B", TEAL)

    add_chart_fit(s7, CHARTS / "03_study_b_km_pooled.png", 0.55, 1.18, 12.23, 5.05)
    add_banner(s7, 6.30,
               "Robust across specs: $95 / $105 thresholds give 270 / 262 days; V2-only gives 259 days (n=193; V3 carried 0 volume for 327/397 active tokens); ≥2 swaps/day gives 244 days.",
               fill=TEAL_BG, accent=TEAL)
    set_notes(s7, """[1:45] Now Study B: across 498 complete random Ethereum tokens, 198 traded >= $100 during the Oct 8-14 entry week. Following all 198 across Uniswap V2+V3 WETH pools for 762 days, the median time to a first confirmed 30-day quiet spell is 259 days (~8.5 months, 95% CI 193-392). Because the curve is flat near 50%, the milestone shares are even more stable: 63% had no 30-day quiet spell at 6 months, 45% at 1 year, and 22% (43 of 198) never had one by day 762. Thresholds ($95/$105), V2-only (259 days), and >=2 swaps/day (244 days) all tell the same story.""")

    # ------------------------------------------------------------------
    # SLIDE 8: Study B — Quiet Is Not Permanent (Comebacks)
    # ------------------------------------------------------------------
    s8 = new_slide(prs)
    add_chrome(s8, 8, "Study B: Quiet Is Not Permanent — Almost Every Coin Came Back",
               "152 of 155 tokens that went quiet traded ≥$100 again—and 143 went quiet for another 30 days",
               "STUDY B", TEAL)

    add_stat_card(s8, 0.55, 1.24, 3.85, 1.32, "152 / 155 (98%)", "Traded ≥$100 Again",
                  "Median 16.5 days after confirmation (IQR 6–44)", BLUE, BLUE_BG)
    add_stat_card(s8, 4.74, 1.24, 3.85, 1.32, "143 / 152 (94%)", "Confirmed a 2nd Quiet Spell",
                  "Median 49–50 days after returning (95% CI ~40–59)", AMBER, AMBER_BG)
    add_stat_card(s8, 8.93, 1.24, 3.85, 1.32, "46 / 48 (96%)", "1-Month Flag Misclassified",
                  "Previously active tokens flagged Dec '24–Jan '25 traded again", RED, RED_BG)

    add_chart_fit(s8, CHARTS / "04_study_b_daily_active.png", 0.55, 2.66, 12.23, 4.35)
    set_notes(s8, """[1:15] Here is the big surprise: going quiet for 30 days almost never meant trading stopped forever. 152 of 155 quiet tokens traded >= $100 again within a median of 16.5 days, and 143 of those then went quiet for another 30 days within ~7 weeks. The chart shows why rolling activity hides intermittency: at day 762, 45% traded in the final month (blue), but only 14% reached $100 on day 762 itself (orange). Likewise, a MemeChain-style 1-month inactivity check flagged 48 previously active tokens—and 46 of 48 traded again.""")

    # ------------------------------------------------------------------
    # SLIDE 9: Study B — Real Revivals or Single-Trade Blips?
    # ------------------------------------------------------------------
    s9 = new_slide(prs)
    add_chrome(s9, 9, "Study B: Sustained Revivals or Single-Trade Blips?",
               "Pre-registered Phase 4 check: comebacks recur, but are far sparser and more single-trade-dominated",
               "STUDY B", TEAL)

    add_chart_fit(s9, CHARTS / "05_study_b_returns_blips.png", 0.55, 1.22, 12.23, 4.95)
    add_banner(s9, 6.26,
               "Takeaway: Comebacks are recurring (median 16 active days, 4 episodes), yet 38% of first return days are just 1 swap vs. 13% pre-spell and 3% in steady tokens. (Single swap ≠ trader identity or wash trading.)",
               fill=AMBER_BG, accent=AMBER)
    set_notes(s9, """[1:30] Are those 152 comebacks real revivals or one-swap blips? Our pre-registered Phase 4 analysis shows it's both. Right panel: they are NOT one-off stray trades—returning tokens logged a median of 16 more $100+ days across 4 return episodes (only 10 had just 1 day). Left panel: however, post-spell days are much thinner—38.2% of first return days and 30.8% of all post-spell active days came from literally 1 swap, with over half of first return days having a single swap >= 80% of daily WETH—vs. only 13.4% pre-spell and 2.8% in the 43 steady tokens. Note: 1 swap measures trade concentration, not trader identity or wash trading.""")

    # ------------------------------------------------------------------
    # SLIDE 10: Limitations, Trading Risks & Future Work
    # ------------------------------------------------------------------
    s10 = new_slide(prs)
    add_chrome(s10, 10, "Limitations, Trading Risks & Future Work",
               "Honest boundaries of what our verified data supports—and why naive extensions fail",
               "DISCUSSION", SLATE)

    # Left card: Scope Boundaries
    add_rect(s10, 0.55, 1.32, 5.95, 5.45, LIGHT_BG, border=BORDER, radius=0.05)
    add_rect(s10, 0.55, 1.32, 5.95, 0.08, NAVY, radius=0)
    add_textbox(s10, 0.80, 1.52, 5.45, 0.40, "Scope Boundaries (What We Do Not Claim)", size=16.5, bold=True, color=NAVY)
    add_bullets(s10, 0.80, 2.02, 5.45, 4.60, [
        ("Study A is exploratory: ", "20 positive test sites on the verified website holdout; text did not help here, not proof text can never help."),
        ("Venue & horizon scope (Study B): ", "Uniswap V2+V3 WETH pools only through Nov 15, 2026—not Uniswap V4, stablecoin pairs, CEXes, or other chains."),
        ("Not coin lifetimes or 'death': ", "Quiet spells are venue-level slowdowns; 42% (125–126/300) of entry-week quiet tokens still had later ≥$100 days."),
        ("No wallet/intent claims: ", "Saved swap rows store (block, timestamp, tx, logIndex, WETH)—single-swap days ≠ proven wash trading or unique humans."),
    ], size=13, space_after=11)

    # Right card: Professor follow-ups / Future Work
    add_rect(s10, 6.83, 1.32, 5.95, 5.45, BLUE_BG, border=BORDER, radius=0.05)
    add_rect(s10, 6.83, 1.32, 5.95, 0.08, BLUE, radius=0)
    add_textbox(s10, 7.08, 1.52, 5.45, 0.40, "Next Directions & Real-World Bottlenecks", size=16.5, bold=True, color=BLUE)
    add_bullets(s10, 7.08, 2.02, 5.45, 4.60, [
        ("Why no profit backtest yet: ", "Our swap logs track daily WETH volume—not token execution prices, buy/sell direction, pool slippage, or gas fees."),
        ("Trading-risk insight from our data: ", "With 38% of first comebacks coming from a single swap (and earlier spot checks showing sells as well as buys), slippage and fees would heavily impact naive strategies."),
        ("Reddit / Twitter sentiment: ", "Our verified text source was Oct 2024 websites. A check of 13,039 Arctic Shift r/memecoins posts (Oct–Nov 2024) found 70% removed spam, mostly Solana (17 'uniswap' mentions), and only 1/500 Study B tokens matched by address."),
        ("High-value future work: ", "On-chain liquidity pulls (V2 Mint/Burn/Sync) to separate 'quiet but liquid' from 'drained pools', plus execution-aware backtesting."),
    ], size=13, space_after=11)
    set_notes(s10, """[1:00] To be upfront about limits: Study A is exploratory with 20 positive test sites, and Study B covers Ethereum Uniswap V2+V3 WETH pools through Nov 2026—not full coin lifetimes or other exchanges, and single-swap counts don't identify traders or wash trading. On two natural follow-up directions: we did not run a profit backtest because our logs capture WETH volume rather than execution prices, buy/sell direction, or slippage—and our 38% single-swap comeback finding highlights why naive meme-coin backtests are dangerous. On Reddit/Twitter sentiment, we used verified October project websites; we even checked 13,039 Arctic Shift posts from r/memecoins (Oct-Nov 2024) and found 70% were removed spam, overwhelmingly Solana (only 17 Uniswap mentions), and just 1 of our 500 Ethereum tokens matched by contract address. Combining pool liquidity events with execution-level data is strong future work.""")

    # ------------------------------------------------------------------
    # SLIDE 11: Key Takeaways & References
    # ------------------------------------------------------------------
    s11 = new_slide(prs)
    add_chrome(s11, 11, "Key Takeaways & References",
               "What our two verified studies establish", "WRAP-UP", NAVY)

    takeaways = [
        (1.36, BLUE, BLUE_BG, "1. Simple October market numbers beat LLM website scores (Study A)",
         "On the 448-coin verified October website holdout, 6 basic market indicators achieved AP 0.278 and AUROC 0.735; blending in near-chance Qwen2.5 scores diluted performance (−0.199 AP)."),
        (2.74, TEAL, TEAL_BG, "2. Active Ethereum meme coins persist ~8–9 months before a first quiet spell (Study B)",
         "Across 198 active Ethereum tokens on Uniswap V2+V3 WETH, median time to a first confirmed 30-day spell <$100/day was 259 days (63% clear at 6 mo, 45% at 1 yr, 22% at 2 yr)."),
        (4.12, AMBER, AMBER_BG, "3. Quiet is not gone—but comebacks are thin, and raw data validation is essential",
         "152/155 quiet tokens traded ≥$100 again, yet 31% of post-spell active days came from a single swap. Checking raw logs caught major gaps hidden by free daily candles (NO-GO)."),
    ]
    for y, acc, bg, h, b in takeaways:
        add_rect(s11, 0.55, y, 12.23, 1.18, bg, border=BORDER, radius=0.05)
        add_rect(s11, 0.55, y, 0.10, 1.18, acc, radius=0)
        add_textbox(s11, 0.80, y + 0.12, 11.8, 0.36, h, size=15.5, bold=True, color=acc)
        add_textbox(s11, 0.80, y + 0.50, 11.8, 0.60, b, size=13, color=NAVY)

    # References & AI disclosure footer box
    add_rect(s11, 0.55, 5.54, 12.23, 1.38, LIGHT_BG, border=BORDER, radius=0.05)
    add_textbox(s11, 0.78, 5.64, 11.8, 0.30, "References & Disclosure", size=12.5, bold=True, color=NAVY)
    add_textbox(s11, 0.78, 5.95, 11.8, 0.90,
                "• Mongardini & Mei (2026), MemeChain (arXiv:2601.22185)   • Kaplan & Meier (1958), JASA (doi:10.1080/01621459.1958.10501452)\n"
                "• Gatabazi & Kabera (2022), Economies (doi:10.3390/economies10030060)\n"
                "• AI-use note: [Confirm final 1-line team disclosure with Aarish, Dhwani & Arora before presenting.]",
                size=11.5, color=SLATE)
    set_notes(s11, """[0:45] To summarize: First, in Study A, simple October market numbers carried real predictive signal (AP 0.278, AUROC 0.735), whereas blending in near-chance LLM website scores diluted them. Second, in Study B, active Ethereum meme coins took a median of 259 days (~8-9 months) to hit a first 30-day quiet spell across Uniswap V2+V3 WETH pools, and 22% never did in two years. Third, quiet does not mean gone—152 of 155 came back, though nearly a third of post-spell active days were single-swap days—and checking raw blockchain logs caught huge accuracy gaps that free summary candles hid. Thank you, happy to take questions!""")

    prs.save(str(OUT_PPTX))
    print(f"Saved {len(prs.slides)}-slide presentation to {OUT_PPTX} ({OUT_PPTX.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build()
